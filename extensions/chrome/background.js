// ZOD Download Manager Extension 3.0 — Cross-Browser Background Engine (Chrome MV3 & Firefox MV3)

if (typeof globalThis.ZdmHelpers === "undefined" && typeof importScripts === "function") {
  importScripts("helpers.js");
}

const ext = typeof browser !== "undefined" ? browser : chrome;
const isPromiseApi = typeof browser !== "undefined";
const NATIVE_HOST = "com.zod.zdm";
const BADGE_ALARM = "zdm-badge-poll";

function storageGet(keys) {
  if (isPromiseApi) return ext.storage.local.get(keys);
  return new Promise((resolve) => ext.storage.local.get(keys, resolve));
}

function sendNative(action, body = {}) {
  if (isPromiseApi) {
    return ext.runtime.sendNativeMessage(NATIVE_HOST, { action, body }).then((reply) => {
      if (!reply || !reply.ok) throw new Error(reply?.error || "ZDM native host error");
      return reply.data;
    });
  }
  return new Promise((resolve, reject) => {
    ext.runtime.sendNativeMessage(NATIVE_HOST, { action, body }, (reply) => {
      if (ext.runtime.lastError) {
        reject(new Error(ext.runtime.lastError.message));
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

async function callZdm(action, body = {}) {
  try {
    const data = await sendNative(action, body);
    return { mode: "native", data };
  } catch (nativeErr) {
    const { zdmHost, zdmToken } = await storageGet(["zdmHost", "zdmToken"]);
    if (!zdmHost || !zdmToken) {
      throw new Error(nativeErr.message || "ZDM is offline or Native Host not registered");
    }
    const res = await fetch(`http://${zdmHost}/api/${action}`, {
      method: "POST",
      headers: { "X-Token": zdmToken, "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    const text = await res.text();
    if (!res.ok) {
      let msg = text;
      try {
        msg = JSON.parse(text).error || text;
      } catch {}
      throw new Error(msg || `HTTP ${res.status}`);
    }
    return { mode: "token", data: text ? JSON.parse(text) : null };
  }
}

async function getCookiesForUrl(url) {
  if (!ext.cookies || !/^https?:\/\//i.test(url)) return "";
  try {
    const list = isPromiseApi
      ? await ext.cookies.getAll({ url })
      : await new Promise((resolve) => ext.cookies.getAll({ url }, resolve));
    return globalThis.ZdmHelpers.formatCookieHeader(list);
  } catch {
    return "";
  }
}

async function sendUrlToZdm(url, referer = "") {
  const cfg = await storageGet(["forwardCookies"]);
  const headers = {};
  if (referer && /^https?:\/\//i.test(referer)) headers.Referer = referer;
  if (cfg.forwardCookies !== false) {
    const cookieStr = await getCookiesForUrl(url);
    if (cookieStr) headers.Cookie = cookieStr;
  }
  return callZdm("add", { urls: url, headers });
}

function showNotification(title, message) {
  try {
    ext.notifications.create({
      type: "basic",
      iconUrl: ext.runtime.getURL("icons/icon128.png"),
      title,
      message,
    });
  } catch {}
}

async function refreshBadge() {
  const actionApi = ext.action || ext.browserAction;
  if (!actionApi) return;
  try {
    const { data } = await callZdm("state");
    const active = (data?.items || []).filter((i) => i.Status === "downloading").length;
    actionApi.setBadgeText({ text: active > 0 ? String(active) : "" });
    actionApi.setBadgeBackgroundColor({ color: "#803cff" });
  } catch {
    actionApi.setBadgeText({ text: "" });
  }
}

async function setupMenus() {
  const createAll = () => {
    ext.contextMenus.create({
      id: "zdm-download-link",
      title: "Download link with ZOD Download Manager",
      contexts: ["link"],
    });
    ext.contextMenus.create({
      id: "zdm-download-media",
      title: "Download media with ZOD Download Manager",
      contexts: ["image", "video", "audio"],
    });
    ext.contextMenus.create({
      id: "zdm-grab-page",
      title: "Grab all downloadable links on page with ZDM",
      contexts: ["page"],
    });
  };
  try {
    if (isPromiseApi) {
      await ext.contextMenus.removeAll();
      createAll();
    } else {
      ext.contextMenus.removeAll(createAll);
    }
  } catch {}
}

ext.runtime.onInstalled.addListener(() => {
  setupMenus();
  if (ext.alarms) ext.alarms.create(BADGE_ALARM, { periodInMinutes: 0.5 });
  refreshBadge();
});

if (ext.runtime.onStartup) {
  ext.runtime.onStartup.addListener(() => {
    setupMenus();
    refreshBadge();
  });
}

if (ext.alarms) {
  ext.alarms.onAlarm.addListener((alarm) => {
    if (alarm.name === BADGE_ALARM) refreshBadge();
  });
}

async function grabLinksFromTab(tabId) {
  if (!ext.scripting || !tabId) return [];
  const results = await ext.scripting.executeScript({
    target: { tabId },
    func: () => {
      const urls = [];
      document.querySelectorAll("a[href], video[src], source[src], audio[src]").forEach((el) => {
        const u = el.href || el.src;
        if (u) urls.push(u);
      });
      return urls;
    },
  });
  const raw = results?.[0]?.result || [];
  return globalThis.ZdmHelpers.filterDownloadableLinks(raw);
}

ext.contextMenus.onClicked.addListener(async (info, tab) => {
  try {
    if (info.menuItemId === "zdm-download-link" && info.linkUrl) {
      await sendUrlToZdm(info.linkUrl, info.pageUrl || "");
      showNotification("ZOD Download Manager", "Link queued in ZDM.");
      refreshBadge();
    } else if (info.menuItemId === "zdm-download-media" && info.srcUrl) {
      await sendUrlToZdm(info.srcUrl, info.pageUrl || "");
      showNotification("ZOD Download Manager", "Media queued in ZDM.");
      refreshBadge();
    } else if (info.menuItemId === "zdm-grab-page" && tab?.id) {
      const links = await grabLinksFromTab(tab.id);
      if (!links.length) {
        showNotification("ZOD Download Manager", "No direct downloadable links found on this page.");
        return;
      }
      await callZdm("add", { urls: links.join("\n"), headers: tab.url ? { Referer: tab.url } : {} });
      showNotification("ZOD Download Manager", `Queued ${links.length} downloadable link(s) from page.`);
      refreshBadge();
    }
  } catch (err) {
    showNotification("ZOD Download Manager Error", err.message);
  }
});

// Auto-capture browser downloads when enabled.
ext.downloads.onCreated.addListener(async (item) => {
  const url = item?.finalUrl || item?.url || "";
  if (!url || !/^(https?|ftps?):\/\//i.test(url)) return;

  const cfg = await storageGet(["autoCapture", "minSizeMB", "excludedDomains", "captureExts"]);
  if (!cfg.autoCapture) return;

  const minBytes = Math.max(0, Number(cfg.minSizeMB || 0)) * 1024 * 1024;
  if (item.fileSize > 0 && item.fileSize < minBytes) return;
  if (globalThis.ZdmHelpers.isExcludedDomain(url, cfg.excludedDomains)) return;
  if (!globalThis.ZdmHelpers.matchesExtensionFilter(url, item.filename, cfg.captureExts)) return;

  try {
    await sendUrlToZdm(url, item.referrer || "");
    if (isPromiseApi) {
      await ext.downloads.cancel(item.id).catch(() => {});
      await ext.downloads.erase({ id: item.id }).catch(() => {});
    } else {
      ext.downloads.cancel(item.id, () => ext.downloads.erase({ id: item.id }));
    }
    showNotification("ZOD Download Manager", `Captured: ${item.filename || url}`);
    refreshBadge();
  } catch {
    // ZDM offline — let the browser complete the download normally.
  }
});

// Unified message router for popup UI.
ext.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
  const work = (async () => {
    try {
      if (msg.type === "state") {
        const res = await callZdm("state");
        return { ok: true, mode: res.mode, data: res.data };
      }
      if (msg.type === "add") {
        await sendUrlToZdm(msg.url, msg.referer || "");
        refreshBadge();
        return { ok: true };
      }
      if (msg.type === "action") {
        const res = await callZdm(msg.action, msg.body || {});
        refreshBadge();
        return { ok: true, data: res.data };
      }
      if (msg.type === "grabTab") {
        const tabs = isPromiseApi
          ? await ext.tabs.query({ active: true, currentWindow: true })
          : await new Promise((resolve) => ext.tabs.query({ active: true, currentWindow: true }, resolve));
        const activeTab = tabs?.[0];
        if (!activeTab?.id) throw new Error("No active tab");
        const links = await grabLinksFromTab(activeTab.id);
        if (!links.length) return { ok: true, count: 0 };
        await callZdm("add", {
          urls: links.join("\n"),
          headers: activeTab.url ? { Referer: activeTab.url } : {},
        });
        refreshBadge();
        return { ok: true, count: links.length };
      }
      return { ok: false, error: "unknown message" };
    } catch (err) {
      return { ok: false, error: err.message };
    }
  })();

  if (isPromiseApi) return work;
  work.then(sendResponse);
  return true;
});
