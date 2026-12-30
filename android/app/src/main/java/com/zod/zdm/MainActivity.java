package com.zod.zdm;

import android.annotation.SuppressLint;
import android.app.Activity;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.graphics.Insets;
import android.os.Build;
import android.os.Bundle;
import android.view.View;
import android.view.Window;
import android.view.WindowInsets;
import android.view.WindowInsetsController;
import android.webkit.JavascriptInterface;
import android.webkit.WebChromeClient;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.FrameLayout;

import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;

public class MainActivity extends Activity {
    private FrameLayout rootContainer;
    private WebView webView;
    private ZdmDownloadEngine engine;
    private String pendingSharedUrl = "";

    @SuppressLint("SetJavaScriptEnabled")
    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        engine = new ZdmDownloadEngine(this);
        captureShareIntent(getIntent());

        rootContainer = new FrameLayout(this);
        rootContainer.setBackgroundColor(Color.parseColor("#0B0618"));

        // Handle Android 15 (API 35) edge-to-edge WindowInsets cleanly so status bar & nav bar never overlap UI
        rootContainer.setOnApplyWindowInsetsListener((v, insets) -> {
            if (Build.VERSION.SDK_INT >= 30) {
                Insets bars = insets.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout());
                v.setPadding(bars.left, bars.top, bars.right, bars.bottom);
            } else {
                @SuppressWarnings("deprecation")
                int l = insets.getSystemWindowInsetLeft();
                @SuppressWarnings("deprecation")
                int t = insets.getSystemWindowInsetTop();
                @SuppressWarnings("deprecation")
                int r = insets.getSystemWindowInsetRight();
                @SuppressWarnings("deprecation")
                int b = insets.getSystemWindowInsetBottom();
                v.setPadding(l, t, r, b);
            }
            return insets;
        });

        webView = new WebView(this);
        webView.setBackgroundColor(Color.parseColor("#0B0618"));
        WebSettings ws = webView.getSettings();
        ws.setJavaScriptEnabled(true);
        ws.setDomStorageEnabled(true);
        ws.setAllowFileAccess(true);
        ws.setAllowFileAccessFromFileURLs(true);
        ws.setAllowUniversalAccessFromFileURLs(true);
        ws.setMixedContentMode(WebSettings.MIXED_CONTENT_ALWAYS_ALLOW);

        webView.setWebChromeClient(new WebChromeClient());
        webView.setWebViewClient(new WebViewClient() {
            @Override
            public void onPageFinished(WebView view, String url) {
                super.onPageFinished(view, url);
                if (!pendingSharedUrl.isEmpty()) {
                    dispatchSharedUrl(pendingSharedUrl);
                    pendingSharedUrl = "";
                }
            }
        });
        webView.addJavascriptInterface(new ZdmBridge(), "ZdmAndroid");

        rootContainer.addView(webView, new FrameLayout.LayoutParams(
                FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT));
        setContentView(rootContainer);

        applySystemBars(true);
        requestNotificationPermissionIfNeeded();
        webView.loadUrl("file:///android_asset/www/index.html");
    }

    private void requestNotificationPermissionIfNeeded() {
        if (Build.VERSION.SDK_INT >= 33) {
            if (checkSelfPermission("android.permission.POST_NOTIFICATIONS") != PackageManager.PERMISSION_GRANTED) {
                requestPermissions(new String[]{"android.permission.POST_NOTIFICATIONS"}, 1001);
            }
        }
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        captureShareIntent(intent);
        if (!pendingSharedUrl.isEmpty() && webView != null) {
            dispatchSharedUrl(pendingSharedUrl);
            pendingSharedUrl = "";
        }
    }

    private void captureShareIntent(Intent intent) {
        if (intent != null && Intent.ACTION_SEND.equals(intent.getAction()) && "text/plain".equals(intent.getType())) {
            String text = intent.getStringExtra(Intent.EXTRA_TEXT);
            if (text != null && !text.trim().isEmpty()) {
                pendingSharedUrl = text.trim();
            }
        }
    }

    private void dispatchSharedUrl(String shared) {
        final String js = "window.__zdmSharedUrl && window.__zdmSharedUrl(" + JSONObject.quote(shared) + ");";
        webView.post(() -> webView.evaluateJavascript(js, null));
    }

    @SuppressWarnings("deprecation")
    private void applySystemBars(boolean dark) {
        runOnUiThread(() -> {
            Window w = getWindow();
            int barColor = Color.parseColor(dark ? "#0B0618" : "#EEF2FC");
            w.setStatusBarColor(barColor);
            w.setNavigationBarColor(barColor);
            if (Build.VERSION.SDK_INT >= 30) {
                WindowInsetsController ctrl = w.getInsetsController();
                if (ctrl != null) {
                    int mask = WindowInsetsController.APPEARANCE_LIGHT_STATUS_BARS
                            | WindowInsetsController.APPEARANCE_LIGHT_NAVIGATION_BARS;
                    ctrl.setSystemBarsAppearance(dark ? 0 : mask, mask);
                }
            } else if (Build.VERSION.SDK_INT >= 26) {
                int flags = w.getDecorView().getSystemUiVisibility();
                if (dark) {
                    flags &= ~View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR;
                    flags &= ~View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR;
                } else {
                    flags |= View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR;
                    flags |= View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR;
                }
                w.getDecorView().setSystemUiVisibility(flags);
            }
            if (rootContainer != null) rootContainer.setBackgroundColor(barColor);
            if (webView != null) webView.setBackgroundColor(barColor);
        });
    }

    @Override
    @SuppressWarnings("deprecation")
    public void onBackPressed() {
        if (webView != null) {
            webView.evaluateJavascript("(function(){ return window.__zdmHandleBack ? window.__zdmHandleBack() : false; })()", val -> {
                if ("true".equals(val)) return;
                if (webView.canGoBack()) {
                    webView.goBack();
                } else {
                    finish();
                }
            });
            return;
        }
        super.onBackPressed();
    }

    public class ZdmBridge {
        @JavascriptInterface
        public String getState() {
            return engine.getStateJson();
        }

        @JavascriptInterface
        public int addDownload(String url, String name, int connections) {
            return engine.addDownload(url, name, connections);
        }

        @JavascriptInterface
        public void pause(int id) {
            engine.pauseDownload(id);
        }

        @JavascriptInterface
        public void resume(int id) {
            engine.resumeDownload(id);
        }

        @JavascriptInterface
        public void remove(int id, boolean deleteFile) {
            engine.removeDownload(id, deleteFile);
        }

        @JavascriptInterface
        public void clearCompleted() {
            engine.clearCompleted();
        }

        @JavascriptInterface
        public String getDownloadFolder() {
            return engine.getDownloadFolder();
        }

        @JavascriptInterface
        public String getClipboardText() {
            try {
                ClipboardManager cm = (ClipboardManager) getSystemService(Context.CLIPBOARD_SERVICE);
                if (cm != null && cm.hasPrimaryClip()) {
                    ClipData cd = cm.getPrimaryClip();
                    if (cd != null && cd.getItemCount() > 0 && cd.getItemAt(0).getText() != null) {
                        return cd.getItemAt(0).getText().toString();
                    }
                }
            } catch (Exception ignored) {}
            return "";
        }

        @JavascriptInterface
        public void setTheme(boolean dark) {
            applySystemBars(dark);
        }

        @JavascriptInterface
        public String remoteRequest(String baseUrl, String pin, String endpoint, String jsonBody) {
            HttpURLConnection conn = null;
            try {
                String cleanBase = baseUrl.replaceAll("/+$", "");
                conn = (HttpURLConnection) new URL(cleanBase + "/remote/" + endpoint).openConnection();
                conn.setRequestMethod("POST");
                conn.setConnectTimeout(6000);
                conn.setReadTimeout(8000);
                conn.setDoOutput(true);
                conn.setRequestProperty("X-Pin", pin);
                conn.setRequestProperty("Content-Type", "application/json");
                byte[] bytes = (jsonBody != null ? jsonBody : "{}").getBytes(StandardCharsets.UTF_8);
                try (OutputStream os = conn.getOutputStream()) {
                    os.write(bytes);
                }
                int code = conn.getResponseCode();
                InputStream stream = (code >= 400) ? conn.getErrorStream() : conn.getInputStream();
                StringBuilder sb = new StringBuilder();
                if (stream != null) {
                    try (BufferedReader br = new BufferedReader(new InputStreamReader(stream, StandardCharsets.UTF_8))) {
                        String line;
                        while ((line = br.readLine()) != null) sb.append(line);
                    }
                }
                JSONObject res = new JSONObject();
                res.put("ok", code >= 200 && code < 300);
                res.put("status", code);
                res.put("body", sb.toString());
                return res.toString();
            } catch (Exception e) {
                JSONObject err = new JSONObject();
                try {
                    err.put("ok", false);
                    err.put("error", e.getMessage() != null ? e.getMessage() : e.toString());
                } catch (Exception ignored) {}
                return err.toString();
            } finally {
                if (conn != null) conn.disconnect();
            }
        }
    }
}
