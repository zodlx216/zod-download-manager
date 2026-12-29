// ZDM Browser Extension 2.0 — Auto-Capture & Native Messaging Service Worker (Manifest V3)

const NATIVE_HOST = "com.zod.zdm";
const ICON_1PX =
  "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=";

chrome.runtime.onInstalled.addListener(() => {
  chrome.contextMenus.create({
    id: "zdm-download-link",
    title: "Download with ZOD Download Manager",
    contexts: ["link"],
  });
});

function sendNative(action, body = {}) {
  return new Promise((resolve, reject) => {
    chrome.runtime.sendNativeMessage(NATIVE_HOST, { action, body }, (reply) => {
      if (chrome.runtime.lastError) {
        reject(new Error(chrome.runtime.lastError.message));
        return;
      }
      if (!reply || !reply.ok) {
        reject(new Error(reply?.error || "ZDM native host error"));
        return;
      }
      resolve(reply.data);
    });
  });
}

async function sendToZdm(url, referer = "") {
  const payload = { urls: url, headers: referer ? { Referer: referer } : {} };
  // Prefer zero-config Native Messaging first; fall back to manual host/token.
  try {
    await sendNative("add", payload);
    return;
  } catch {
    const { zdmHost, zdmToken } = await chrome.storage.local.get(["zdmHost", "zdmToken"]);
    if (!zdmHost || !zdmToken) {
      throw new Error("ZDM Native Host unavailable and no manual host/token configured.");
    }
    const res = await fetch(`http://${zdmHost}/api/add`, {
      method: "POST",
      headers: { "X-Token": zdmToken, "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!res.ok) {
      const text = await res.text();
      throw new Error(text || `HTTP ${res.status}`);
    }
  }
}

function showNote(title, message) {
  chrome.notifications.create({ type: "basic", iconUrl: ICON_1PX, title, message });
}

chrome.contextMenus.onClicked.addListener(async (info) => {
  if (info.menuItemId !== "zdm-download-link" || !info.linkUrl) return;
  try {
    await sendToZdm(info.linkUrl, info.pageUrl || "");
    showNote("ZOD Download Manager", "Link queued in ZDM.");
  } catch (err) {
    showNote("ZOD Download Manager Error", err.message);
  }
});

// Auto-capture browser downloads when enabled by user.
chrome.downloads.onCreated.addListener(async (item) => {
  if (!item || !item.url || !/^https?:\/\//i.test(item.url)) return;
  const cfg = await chrome.storage.local.get(["autoCapture", "minSizeMB", "excludedDomains"]);
  if (!cfg.autoCapture) return;

  const minBytes = Math.max(0, Number(cfg.minSizeMB || 0)) * 1024 * 1024;
  if (item.fileSize > 0 && item.fileSize < minBytes) return;

  const excluded = String(cfg.excludedDomains || "")
    .split(/[\s,]+/)
    .map((d) => d.trim().toLowerCase())
    .filter(Boolean);
  try {
    const host = new URL(item.url).hostname.toLowerCase();
    if (excluded.some((d) => host === d || host.endsWith("." + d))) return;
  } catch {
    return;
  }

  try {
    await sendToZdm(item.finalUrl || item.url, item.referrer || "");
    chrome.downloads.cancel(item.id, () => chrome.downloads.erase({ id: item.id }));
    showNote("ZOD Download Manager", `Captured download: ${item.filename || item.url}`);
  } catch {
    // Keep normal browser download if ZDM is offline.
  }
});
