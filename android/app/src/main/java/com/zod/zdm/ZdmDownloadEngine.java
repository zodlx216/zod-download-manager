package com.zod.zdm;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.content.ContentResolver;
import android.content.ContentValues;
import android.content.Context;
import android.net.Uri;
import android.os.Build;
import android.os.Environment;
import android.provider.MediaStore;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.BufferedInputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.io.RandomAccessFile;
import java.net.HttpURLConnection;
import java.net.URL;
import java.net.URLDecoder;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicLong;

/**
 * ZOD Download Manager Android Engine — multi-segment HTTP/HTTPS downloader
 * with per-ID temp files (race-free), synchronized publishing, MediaStore public
 * Downloads export on Android 10+, SHA-256 verification, and persistent history.
 */
public class ZdmDownloadEngine {
    private static final String CHANNEL_ID = "zdm_downloads";

    public static class DownloadItem {
        public final int id;
        public final String url;
        public volatile String name;
        public final String folder;
        public final int connections;
        public volatile String status; // queued, downloading, paused, completed, failed
        public volatile long size;
        public final AtomicLong done = new AtomicLong(0);
        public volatile long speed;
        public volatile String error = "";
        public volatile String sha256 = "";
        public volatile String publicLocation = "";
        public final long createdAt;
        public final AtomicBoolean cancelFlag = new AtomicBoolean(false);

        public DownloadItem(int id, String url, String name, String folder, int connections, long createdAt) {
            this.id = id;
            this.url = url;
            this.name = name;
            this.folder = folder;
            this.connections = Math.max(1, Math.min(16, connections));
            this.status = "queued";
            this.createdAt = createdAt;
        }

        public JSONObject toJson() {
            JSONObject o = new JSONObject();
            try {
                o.put("id", id);
                o.put("url", url);
                o.put("name", name);
                o.put("folder", folder);
                o.put("connections", connections);
                o.put("status", status);
                o.put("size", size);
                o.put("done", done.get());
                o.put("speed", speed);
                o.put("error", error);
                o.put("sha256", sha256);
                o.put("publicLocation", publicLocation);
                o.put("createdAt", createdAt);
            } catch (Exception ignored) {}
            return o;
        }
    }

    private final Context ctx;
    private final File downloadDir;
    private final File stateFile;
    private final Object publishLock = new Object();
    private final AtomicInteger nextId = new AtomicInteger(1);
    private final Map<Integer, DownloadItem> items = new ConcurrentHashMap<>();
    private final ExecutorService executor = Executors.newCachedThreadPool();

    public ZdmDownloadEngine(Context ctx) {
        this.ctx = ctx.getApplicationContext();
        File ext = this.ctx.getExternalFilesDir(Environment.DIRECTORY_DOWNLOADS);
        this.downloadDir = (ext != null) ? new File(ext, "ZDM") : new File(this.ctx.getFilesDir(), "downloads");
        this.downloadDir.mkdirs();
        this.stateFile = new File(this.ctx.getFilesDir(), "zdm_history.json");
        createNotificationChannel();
        loadHistory();
    }

    private void createNotificationChannel() {
        if (Build.VERSION.SDK_INT >= 26) {
            NotificationManager nm = (NotificationManager) ctx.getSystemService(Context.NOTIFICATION_SERVICE);
            if (nm != null) {
                NotificationChannel ch = new NotificationChannel(
                        CHANNEL_ID, "ZDM Downloads", NotificationManager.IMPORTANCE_DEFAULT);
                nm.createNotificationChannel(ch);
            }
        }
    }

    private void notifyComplete(DownloadItem item) {
        try {
            NotificationManager nm = (NotificationManager) ctx.getSystemService(Context.NOTIFICATION_SERVICE);
            if (nm == null) return;
            Notification.Builder b = (Build.VERSION.SDK_INT >= 26)
                    ? new Notification.Builder(ctx, CHANNEL_ID)
                    : new Notification.Builder(ctx);
            b.setSmallIcon(android.R.drawable.stat_sys_download_done)
                    .setContentTitle("ZOD Download Manager")
                    .setContentText("Completed: " + item.name)
                    .setAutoCancel(true);
            nm.notify(item.id, b.build());
        } catch (Exception ignored) {}
    }

    public String getDownloadFolder() {
        return Build.VERSION.SDK_INT >= 29 ? "Downloads/ZDM" : downloadDir.getAbsolutePath();
    }

    private static String sanitizeName(String rawUrl, String customName) {
        String candidate = (customName != null && !customName.trim().isEmpty()) ? customName.trim() : "";
        if (candidate.isEmpty()) {
            try {
                String path = new URL(rawUrl).getPath();
                int idx = path.lastIndexOf('/');
                candidate = (idx >= 0) ? path.substring(idx + 1) : path;
                candidate = URLDecoder.decode(candidate, "UTF-8");
            } catch (Exception ignored) {}
        }
        candidate = candidate.replaceAll("[\\\\/:*?\"<>|]", "_").trim();
        if (candidate.isEmpty() || candidate.equals(".") || candidate.equals("..")) {
            candidate = "download_" + System.currentTimeMillis() + ".bin";
        }
        return candidate;
    }

    private File tempPartFile(DownloadItem item) {
        return new File(item.folder, ".zdm_" + item.id + "_" + item.name + ".part");
    }

    public synchronized int addDownload(String rawUrl, String customName, int connections) {
        if (rawUrl == null) return -1;
        String url = rawUrl.trim();
        if (!url.startsWith("http://") && !url.startsWith("https://")) {
            return -1;
        }
        int id = nextId.getAndIncrement();
        String name = sanitizeName(url, customName);
        DownloadItem item = new DownloadItem(id, url, name, downloadDir.getAbsolutePath(), connections, System.currentTimeMillis());
        items.put(id, item);
        saveHistory();
        startDownload(item);
        return id;
    }

    public void pauseDownload(int id) {
        DownloadItem item = items.get(id);
        if (item == null) return;
        item.cancelFlag.set(true);
        if ("downloading".equals(item.status) || "queued".equals(item.status)) {
            item.status = "paused";
            item.speed = 0;
            saveHistory();
        }
    }

    public void resumeDownload(int id) {
        DownloadItem item = items.get(id);
        if (item == null) return;
        if ("paused".equals(item.status) || "failed".equals(item.status)) {
            item.cancelFlag.set(false);
            item.error = "";
            item.status = "queued";
            startDownload(item);
        }
    }

    public void removeDownload(int id, boolean deleteFile) {
        DownloadItem item = items.remove(id);
        if (item != null) {
            item.cancelFlag.set(true);
            tempPartFile(item).delete();
            if (deleteFile) {
                new File(item.folder, item.name).delete();
            }
            saveHistory();
        }
    }

    public void clearCompleted() {
        List<Integer> toRemove = new ArrayList<>();
        for (DownloadItem item : items.values()) {
            if ("completed".equals(item.status)) {
                toRemove.add(item.id);
            }
        }
        for (int id : toRemove) items.remove(id);
        saveHistory();
    }

    public String getStateJson() {
        JSONObject root = new JSONObject();
        JSONArray arr = new JSONArray();
        List<DownloadItem> list = new ArrayList<>(items.values());
        Collections.sort(list, (a, b) -> Integer.compare(b.id, a.id));
        long totalSpeed = 0;
        int active = 0;
        for (DownloadItem it : list) {
            arr.put(it.toJson());
            if ("downloading".equals(it.status)) {
                totalSpeed += it.speed;
                active++;
            }
        }
        try {
            root.put("items", arr);
            root.put("totalSpeed", totalSpeed);
            root.put("activeCount", active);
            root.put("folder", getDownloadFolder());
        } catch (Exception ignored) {}
        return root.toString();
    }

    private void startDownload(final DownloadItem item) {
        executor.submit(() -> runDownload(item));
    }

    private void runDownload(DownloadItem item) {
        item.status = "downloading";
        item.error = "";
        item.speed = 0;
        File partFile = tempPartFile(item);

        try {
            long totalLen = -1;
            boolean acceptRanges = false;
            HttpURLConnection head = (HttpURLConnection) new URL(item.url).openConnection();
            head.setRequestMethod("HEAD");
            head.setConnectTimeout(15000);
            head.setReadTimeout(15000);
            head.setInstanceFollowRedirects(true);
            head.setRequestProperty("User-Agent", "ZDM-Android/3.0");
            int headCode = head.getResponseCode();
            if (headCode >= 200 && headCode < 400) {
                totalLen = head.getContentLengthLong();
                String ar = head.getHeaderField("Accept-Ranges");
                acceptRanges = (ar != null && ar.toLowerCase(Locale.US).contains("bytes"));
            }
            head.disconnect();

            item.size = totalLen;

            if (acceptRanges && totalLen > 256 * 1024 && item.connections > 1) {
                downloadMultiSegment(item, partFile, totalLen);
            } else {
                downloadSingleStream(item, partFile);
            }

            if (item.cancelFlag.get()) {
                item.status = "paused";
                item.speed = 0;
                saveHistory();
                return;
            }

            File target;
            synchronized (publishLock) {
                target = new File(item.folder, item.name);
                int suffix = 1;
                while (target.exists()) {
                    int dot = item.name.lastIndexOf('.');
                    String candidate = (dot > 0)
                            ? item.name.substring(0, dot) + " (" + suffix + ")" + item.name.substring(dot)
                            : item.name + " (" + suffix + ")";
                    target = new File(item.folder, candidate);
                    suffix++;
                }
                if (!partFile.renameTo(target)) {
                    throw new RuntimeException("Could not finalize file");
                }
            }

            item.name = target.getName();
            item.size = target.length();
            item.done.set(item.size);
            item.speed = 0;
            item.sha256 = computeSha256(target);
            if (exportToPublicDownloads(target)) {
                item.publicLocation = "Downloads/ZDM/" + item.name;
            }
            item.status = "completed";
            saveHistory();
            notifyComplete(item);
        } catch (Exception exc) {
            if (item.cancelFlag.get()) {
                item.status = "paused";
            } else {
                item.status = "failed";
                item.error = exc.getMessage() != null ? exc.getMessage() : exc.getClass().getSimpleName();
            }
            item.speed = 0;
            saveHistory();
        }
    }

    private boolean exportToPublicDownloads(File sourceFile) {
        if (Build.VERSION.SDK_INT < 29) return false;
        try {
            ContentResolver resolver = ctx.getContentResolver();
            if (resolver == null) return false;
            ContentValues cv = new ContentValues();
            cv.put(MediaStore.MediaColumns.DISPLAY_NAME, sourceFile.getName());
            cv.put(MediaStore.MediaColumns.RELATIVE_PATH, Environment.DIRECTORY_DOWNLOADS + "/ZDM");
            cv.put(MediaStore.MediaColumns.IS_PENDING, 1);
            Uri uri = resolver.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, cv);
            if (uri == null) return false;
            try (InputStream in = new FileInputStream(sourceFile);
                 OutputStream out = resolver.openOutputStream(uri)) {
                if (out == null) return false;
                byte[] buf = new byte[65536];
                int n;
                while ((n = in.read(buf)) != -1) out.write(buf, 0, n);
            }
            cv.clear();
            cv.put(MediaStore.MediaColumns.IS_PENDING, 0);
            resolver.update(uri, cv, null, null);
            return true;
        } catch (Exception ignored) {
            return false;
        }
    }

    private void downloadMultiSegment(DownloadItem item, File partFile, long totalLen) throws Exception {
        int segs = Math.min(item.connections, 8);
        try (RandomAccessFile raf = new RandomAccessFile(partFile, "rw")) {
            raf.setLength(totalLen);
        }
        item.done.set(0);
        long chunkSize = totalLen / segs;
        List<Thread> workers = new ArrayList<>();
        final Exception[] firstErr = new Exception[1];
        final AtomicLong lastTickBytes = new AtomicLong(0);
        final long[] lastTickTime = new long[]{System.currentTimeMillis()};

        Thread speedMonitor = new Thread(() -> {
            while ("downloading".equals(item.status) && !item.cancelFlag.get()) {
                try { Thread.sleep(400); } catch (InterruptedException ignored) { break; }
                long now = System.currentTimeMillis();
                long cur = item.done.get();
                long dt = Math.max(1, now - lastTickTime[0]);
                item.speed = ((cur - lastTickBytes.get()) * 1000L) / dt;
                lastTickBytes.set(cur);
                lastTickTime[0] = now;
            }
        });
        speedMonitor.start();

        for (int i = 0; i < segs; i++) {
            final long start = i * chunkSize;
            final long end = (i == segs - 1) ? (totalLen - 1) : ((i + 1) * chunkSize - 1);
            Thread t = new Thread(() -> {
                HttpURLConnection conn = null;
                try {
                    conn = (HttpURLConnection) new URL(item.url).openConnection();
                    conn.setConnectTimeout(15000);
                    conn.setReadTimeout(20000);
                    conn.setInstanceFollowRedirects(true);
                    conn.setRequestProperty("User-Agent", "ZDM-Android/3.0");
                    conn.setRequestProperty("Range", "bytes=" + start + "-" + end);
                    int code = conn.getResponseCode();
                    if (code != 206 && code != 200) {
                        throw new RuntimeException("HTTP " + code);
                    }
                    try (InputStream in = new BufferedInputStream(conn.getInputStream());
                         RandomAccessFile raf = new RandomAccessFile(partFile, "rw")) {
                        raf.seek(start);
                        byte[] buf = new byte[32768];
                        long remaining = (end - start) + 1;
                        int n;
                        while (!item.cancelFlag.get() && remaining > 0 && (n = in.read(buf, 0, (int) Math.min(buf.length, remaining))) != -1) {
                            raf.write(buf, 0, n);
                            item.done.addAndGet(n);
                            remaining -= n;
                        }
                    }
                } catch (Exception e) {
                    synchronized (firstErr) {
                        if (firstErr[0] == null) firstErr[0] = e;
                    }
                    item.cancelFlag.set(true);
                } finally {
                    if (conn != null) conn.disconnect();
                }
            });
            workers.add(t);
            t.start();
        }
        for (Thread t : workers) t.join();
        speedMonitor.interrupt();
        if (firstErr[0] != null) throw firstErr[0];
    }

    private void downloadSingleStream(DownloadItem item, File partFile) throws Exception {
        long existing = partFile.exists() ? partFile.length() : 0;
        HttpURLConnection conn = (HttpURLConnection) new URL(item.url).openConnection();
        conn.setConnectTimeout(15000);
        conn.setReadTimeout(20000);
        conn.setInstanceFollowRedirects(true);
        conn.setRequestProperty("User-Agent", "ZDM-Android/3.0");
        if (existing > 0) {
            conn.setRequestProperty("Range", "bytes=" + existing + "-");
        }
        int code = conn.getResponseCode();
        boolean append = (code == 206 && existing > 0);
        if (code < 200 || code >= 300) {
            conn.disconnect();
            throw new RuntimeException("HTTP " + code);
        }
        long cl = conn.getContentLengthLong();
        if (cl > 0) {
            item.size = append ? (existing + cl) : cl;
        }
        item.done.set(append ? existing : 0);

        long lastBytes = item.done.get();
        long lastTime = System.currentTimeMillis();
        try (InputStream in = new BufferedInputStream(conn.getInputStream());
             FileOutputStream out = new FileOutputStream(partFile, append)) {
            byte[] buf = new byte[32768];
            int n;
            while (!item.cancelFlag.get() && (n = in.read(buf)) != -1) {
                out.write(buf, 0, n);
                long cur = item.done.addAndGet(n);
                long now = System.currentTimeMillis();
                if (now - lastTime >= 350) {
                    item.speed = ((cur - lastBytes) * 1000L) / Math.max(1, now - lastTime);
                    lastBytes = cur;
                    lastTime = now;
                }
            }
        } finally {
            conn.disconnect();
        }
    }

    private static String computeSha256(File file) {
        try (InputStream in = new FileInputStream(file)) {
            MessageDigest md = MessageDigest.getInstance("SHA-256");
            byte[] buf = new byte[65536];
            int n;
            while ((n = in.read(buf)) != -1) md.update(buf, 0, n);
            StringBuilder sb = new StringBuilder();
            for (byte b : md.digest()) sb.append(String.format(Locale.US, "%02x", b));
            return sb.toString();
        } catch (Exception e) {
            return "";
        }
    }

    private synchronized void saveHistory() {
        try {
            JSONArray arr = new JSONArray();
            for (DownloadItem it : items.values()) arr.put(it.toJson());
            try (FileOutputStream fos = new FileOutputStream(stateFile)) {
                fos.write(arr.toString().getBytes(StandardCharsets.UTF_8));
            }
        } catch (Exception ignored) {}
    }

    private void loadHistory() {
        if (!stateFile.isFile()) return;
        try (FileInputStream fis = new FileInputStream(stateFile)) {
            byte[] data = new byte[(int) stateFile.length()];
            int read = fis.read(data);
            if (read <= 0) return;
            JSONArray arr = new JSONArray(new String(data, 0, read, StandardCharsets.UTF_8));
            int maxId = 0;
            for (int i = 0; i < arr.length(); i++) {
                JSONObject o = arr.getJSONObject(i);
                int id = o.optInt("id", i + 1);
                if (id > maxId) maxId = id;
                DownloadItem it = new DownloadItem(
                        id,
                        o.optString("url"),
                        o.optString("name"),
                        o.optString("folder", downloadDir.getAbsolutePath()),
                        o.optInt("connections", 6),
                        o.optLong("createdAt", System.currentTimeMillis())
                );
                String st = o.optString("status", "paused");
                it.status = "downloading".equals(st) || "queued".equals(st) ? "paused" : st;
                it.size = o.optLong("size", 0);
                it.done.set(o.optLong("done", 0));
                it.sha256 = o.optString("sha256", "");
                it.publicLocation = o.optString("publicLocation", "");
                it.error = o.optString("error", "");
                items.put(id, it);
            }
            nextId.set(maxId + 1);
        } catch (Exception ignored) {}
    }
}
