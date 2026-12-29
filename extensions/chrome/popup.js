// ZOD Download Manager Extension 3.0 — Popup Controller (Chrome & Firefox)

const ext = typeof browser !== "undefined" ? browser : chrome;
const isPromiseApi = typeof browser !== "undefined";
const $ = (s) => document.querySelector(s);

const I18N = {
  en: {
    dir: "ltr",
    toggle: "العربية",
    openZdm: "Open ZDM",
    grabPage: "Grab Page Links",
    urlPh: "Paste link (HTTP / FTP / Magnet)…",
    settings: "Auto-Capture & Connection Settings",
    auto: "Auto-capture browser downloads",
    cookies: "Forward site cookies & referer",
    minSize: "Min file size to capture (MB)",
    excl: "Excluded domains (comma separated)",
    exts: "Only capture extensions (blank = all)",
    host: "Fallback Host (optional, without Native Host)",
    token: "Fallback Session Token (optional)",
    save: "Save Settings",
    connectedNative: "Connected (Native Host ✓)",
    connectedToken: "Connected (Token Mode ✓)",
    offline: "ZDM Offline — Start ZDM",
    noItems: "No downloads yet.",
    saved: "Extension settings saved.",
    queued: "Queued in ZDM!",
  },
  ar: {
    dir: "rtl",
    toggle: "English",
    openZdm: "فتح ZDM",
    grabPage: "سحب روابط الصفحة",
    urlPh: "الصق رابطاً (HTTP / FTP / Magnet)…",
    settings: "إعدادات الالتقاط التلقائي والاتصال",
    auto: "التقاط تحميلات المتصفح تلقائياً",
    cookies: "تمرير ملفات الارتباط (Cookies) والـ Referer",
    minSize: "أقل حجم للالتقاط (MB)",
    excl: "المواقع المستثناة (مفصولة بفاصلة)",
    exts: "امتدادات محددة فقط (فارغ = الكل)",
    host: "عنوان بديل (اختياري بدون Native Host)",
    token: "رمز الجلسة البديل (اختياري)",
    save: "حفظ الإعدادات",
    connectedNative: "متصل (Native Host ✓)",
    connectedToken: "متصل (وضع الرمز ✓)",
    offline: "ZDM غير مشغّل — شغّل البرنامج",
    noItems: "لا توجد تحميلات بعد.",
    saved: "تم حفظ إعدادات الإضافة.",
    queued: "تمت الإضافة إلى ZDM!",
  },
};

let lang = "en";

function storageGet(keys) {
  if (isPromiseApi) return ext.storage.local.get(keys);
  return new Promise((resolve) => ext.storage.local.get(keys, resolve));
}

function storageSet(obj) {
  if (isPromiseApi) return ext.storage.local.set(obj);
  return new Promise((resolve) => ext.storage.local.set(obj, resolve));
}

function sendBg(msg) {
  if (isPromiseApi) return ext.runtime.sendMessage(msg);
  return new Promise((resolve) => ext.runtime.sendMessage(msg, resolve));
}

function setMsg(text, isErr = false) {
  $("#msg").style.color = isErr ? "#ff8fb8" : "#7ef2c0";
  $("#msg").textContent = text;
}

function applyLang(l) {
  lang = I18N[l] ? l : "en";
  const d = I18N[lang];
  document.documentElement.lang = lang;
  document.documentElement.dir = d.dir;
  $("#langBtn").textContent = d.toggle;
  $("#openZdmBtn").textContent = d.openZdm;
  $("#grabPageBtn").textContent = d.grabPage;
  $("#quickUrl").placeholder = d.urlPh;
  $("#settingsSummary").textContent = d.settings;
  $("#lblAuto").textContent = d.auto;
  $("#lblCookies").textContent = d.cookies;
  $("#lblMinSize").textContent = d.minSize;
  $("#lblExcl").textContent = d.excl;
  $("#lblExts").textContent = d.exts;
  $("#lblHost").textContent = d.host;
  $("#lblToken").textContent = d.token;
  $("#saveBtn").textContent = d.save;
}

async function refresh() {
  const d = I18N[lang];
  const res = await sendBg({ type: "state" });
  const pill = $("#connPill");
  const list = $("#dlList");

  if (!res || !res.ok) {
    pill.className = "pill off";
    $("#connText").textContent = d.offline;
    $("#connSpeed").textContent = "0 B/s";
    list.replaceChildren();
    return;
  }

  pill.className = "pill ok";
  $("#connText").textContent = res.mode === "native" ? d.connectedNative : d.connectedToken;
  const items = res.data?.items || [];
  const totalSpeed = items.reduce((acc, it) => acc + (it.Speed || 0), 0);
  $("#connSpeed").textContent = `${globalThis.ZdmHelpers.formatBytes(totalSpeed)}/s`;

  list.replaceChildren();
  const recent = items.slice().reverse().slice(0, 5);
  if (!recent.length) {
    const empty = document.createElement("div");
    empty.className = "dim";
    empty.style.textAlign = "center";
    empty.style.padding = "8px 0";
    empty.textContent = d.noItems;
    list.append(empty);
    return;
  }

  for (const it of recent) {
    const pct = it.Status === "completed" ? 100 : it.Size > 0 ? Math.min(100, (it.Done / it.Size) * 100) : 0;
    const card = document.createElement("div");
    card.className = "card";

    const top = document.createElement("div");
    top.className = "row";
    const nm = document.createElement("span");
    nm.className = "name";
    nm.textContent = it.Name || it.URL;
    const st = document.createElement("span");
    st.className = "dim";
    st.textContent = it.Status;
    top.append(nm, st);

    const bar = document.createElement("div");
    bar.className = "bar";
    const fill = document.createElement("i");
    fill.style.width = `${pct.toFixed(1)}%`;
    bar.append(fill);

    const bot = document.createElement("div");
    bot.className = "row";
    const info = document.createElement("span");
    info.className = "dim";
    info.textContent = `${pct.toFixed(0)}% · ${globalThis.ZdmHelpers.formatBytes(it.Done)}`;
    const btns = document.createElement("div");
    if (it.Status === "downloading" || it.Status === "queued") {
      const pBtn = document.createElement("button");
      pBtn.className = "btn-sm";
      pBtn.textContent = "⏸";
      pBtn.onclick = () => sendBg({ type: "action", action: "pause", body: { ids: [it.ID] } }).then(refresh);
      btns.append(pBtn);
    } else if (it.Status === "paused" || it.Status === "failed") {
      const rBtn = document.createElement("button");
      rBtn.className = "btn-sm";
      rBtn.textContent = "▶";
      rBtn.onclick = () => sendBg({ type: "action", action: "resume", body: { ids: [it.ID] } }).then(refresh);
      btns.append(rBtn);
    }
    bot.append(info, btns);
    card.append(top, bar, bot);
    list.append(card);
  }
}

$("#langBtn").onclick = async () => {
  applyLang(lang === "en" ? "ar" : "en");
  await storageSet({ zdmLang: lang });
  refresh();
};

$("#openZdmBtn").onclick = async () => {
  const res = await sendBg({ type: "action", action: "show" });
  if (!res?.ok) setMsg(res?.error || "ZDM offline", true);
};

$("#grabPageBtn").onclick = async () => {
  const res = await sendBg({ type: "grabTab" });
  if (!res?.ok) {
    setMsg(res?.error || "Could not grab links", true);
    return;
  }
  setMsg(res.count > 0 ? `Queued ${res.count} link(s) from page!` : "No direct downloadable links found.");
  refresh();
};

$("#quickAddBtn").onclick = async () => {
  const url = $("#quickUrl").value.trim();
  if (!url) return;
  const res = await sendBg({ type: "add", url });
  if (!res?.ok) {
    setMsg(res?.error || "Failed to add link", true);
    return;
  }
  $("#quickUrl").value = "";
  setMsg(I18N[lang].queued);
  refresh();
};

$("#saveBtn").onclick = async () => {
  const zdmHost = $("#host").value.trim();
  if (zdmHost && !zdmHost.startsWith("127.0.0.1:")) {
    setMsg("Fallback host must start with 127.0.0.1:", true);
    return;
  }
  await storageSet({
    autoCapture: $("#autoCapture").checked,
    forwardCookies: $("#forwardCookies").checked,
    minSizeMB: Math.max(0, Number($("#minSizeMB").value || 0)),
    excludedDomains: $("#excludedDomains").value.trim(),
    captureExts: $("#captureExts").value.trim(),
    zdmHost,
    zdmToken: $("#token").value.trim(),
  });
  setMsg(I18N[lang].saved);
  refresh();
};

(async function init() {
  const cfg = await storageGet([
    "zdmLang",
    "autoCapture",
    "forwardCookies",
    "minSizeMB",
    "excludedDomains",
    "captureExts",
    "zdmHost",
    "zdmToken",
  ]);
  applyLang(cfg.zdmLang || "en");
  $("#autoCapture").checked = Boolean(cfg.autoCapture);
  $("#forwardCookies").checked = cfg.forwardCookies !== false;
  $("#minSizeMB").value = cfg.minSizeMB ?? 1;
  $("#excludedDomains").value = cfg.excludedDomains || "";
  $("#captureExts").value = cfg.captureExts || "";
  if (cfg.zdmHost) $("#host").value = cfg.zdmHost;
  if (cfg.zdmToken) $("#token").value = cfg.zdmToken;

  await refresh();
  setInterval(refresh, 1500);
})();
