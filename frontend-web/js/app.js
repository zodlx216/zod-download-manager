import { api } from "./api.js";
import { FILTERS, formatEta, formatSize, isRiskyFile, matchesFilter } from "./format.js";
import { TRANSLATIONS, t } from "./i18n.js";

const $ = (s) => document.querySelector(s);
const el = (tag, cls, text) => {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
};

let items = [];
let settings = null;
let speedHistory = [];
let lanInfo = { enabled: false, url: "", pin: "" };
let plugins = [];
let activeWatchedApp = "";
let engineName = "rust+python";
let caps = { ytdlp: false, ffmpeg: false, aria2c: false };
let lang = localStorage.zdmLang || "en";
let theme = localStorage.zdmTheme || (window.matchMedia && window.matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark");
let filter = "All";
let selected = new Set();
let knownCompleted = new Set();
let initialLoaded = false;
let stopped = false;
let toastTimer = null;
let refreshTargetId = null;

function applyTheme(nextTheme) {
  theme = nextTheme === "light" ? "light" : "dark";
  localStorage.zdmTheme = theme;
  document.documentElement.setAttribute("data-theme", theme);
  const dict = TRANSLATIONS[lang] || TRANSLATIONS.en;
  const sideBtn = $("#themeBtn");
  const topBtn = $("#topThemeBtn");
  if (sideBtn) sideBtn.textContent = theme === "dark" ? dict.themeToLight : dict.themeToDark;
  if (topBtn) topBtn.textContent = theme === "dark" ? "☀️" : "🌙";
}

function dismissSplash() {
  const sp = $("#splashScreen");
  if (sp) sp.classList.add("hide");
}
const splashEl = $("#splashScreen");
if (splashEl) {
  splashEl.onclick = dismissSplash;
  setTimeout(dismissSplash, 1100);
}

function syncAppTabs() {
  document.querySelectorAll("#appTabs .tab-btn").forEach((btn) => {
    const active = btn.dataset.tab === filter;
    btn.classList.toggle("active", active);
    btn.setAttribute("aria-selected", active ? "true" : "false");
  });
}

function notify(msg, isError = false) {
  const box = $("#toast");
  box.textContent = msg;
  box.className = isError ? "show error" : "show";
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => {
    box.className = "";
  }, 3600);
}

function playCompletionChime() {
  try {
    const AudioCtx = window.AudioContext || window.webkitAudioContext;
    if (!AudioCtx) return;
    const ctx = new AudioCtx();
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.type = "sine";
    osc.frequency.setValueAtTime(587.33, ctx.currentTime);
    osc.frequency.setValueAtTime(880, ctx.currentTime + 0.11);
    gain.gain.setValueAtTime(0.08, ctx.currentTime);
    gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.35);
    osc.connect(gain);
    gain.connect(ctx.destination);
    osc.start();
    osc.stop(ctx.currentTime + 0.36);
  } catch {}
}

function sendDesktopNotification(itemName) {
  if ("Notification" in window && Notification.permission === "granted") {
    new Notification(t(lang, "completedNotif"), { body: itemName, icon: "/logo.png" });
  }
}

function applyLanguage(newLang) {
  lang = TRANSLATIONS[newLang] ? newLang : "en";
  localStorage.zdmLang = lang;
  const dict = TRANSLATIONS[lang];
  document.documentElement.lang = lang;
  document.documentElement.dir = dict.dir;
  $("#langBtn").textContent = dict.langToggle;
  const topLangBtn = $("#topLangBtn");
  if (topLangBtn) topLangBtn.textContent = lang === "en" ? "AR" : "EN";
  $("#search").placeholder = dict.search;
  emptyNode.textContent = dict.empty;
  document.querySelectorAll("[data-i18n]").forEach((node) => {
    const k = node.getAttribute("data-i18n");
    if (dict[k]) node.textContent = dict[k];
  });
  for (const [f, rec] of filterButtons) {
    rec.label.textContent = dict.filters[f] || f;
  }
  applyTheme(theme);
}

const act = (path, body) =>
  api(path, body)
    .then(refresh)
    .catch((e) => notify(e.message, true));

const filterButtons = new Map();
for (const f of FILTERS) {
  const b = el("button", f === filter ? "on" : "");
  const label = el("span", "", f);
  const count = el("span", "", "");
  b.append(label, count);
  b.onclick = () => {
    filter = f;
    selected.clear();
    syncAppTabs();
    render();
  };
  $("#filters").append(b);
  filterButtons.set(f, { btn: b, label, count });
}

document.querySelectorAll("#appTabs .tab-btn").forEach((btn) => {
  btn.onclick = () => {
    filter = btn.dataset.tab || "All";
    selected.clear();
    syncAppTabs();
    render();
  };
});

const toggleTheme = () => applyTheme(theme === "dark" ? "light" : "dark");
if ($("#themeBtn")) $("#themeBtn").onclick = toggleTheme;
if ($("#topThemeBtn")) $("#topThemeBtn").onclick = toggleTheme;
if ($("#topLangBtn")) $("#topLangBtn").onclick = () => $("#langBtn").click();

const itemNodes = new Map();
const emptyNode = el("div", "empty", "");

function openItem(item) {
  if (!item || item.Status !== "completed") return;
  if (item.ScanStatus === "flagged" && !confirm(`WARNING: Safety Shield flagged ${item.Name}!\n${item.ScanDetail}\nOpen anyway?`)) {
    return;
  }
  if (
    isRiskyFile(item.Name) &&
    !confirm(`${item.Name} can run code on your computer.\nOpen it only if you trust where it came from. Open?`)
  ) {
    return;
  }
  act("open", { ids: [item.ID] });
}

function getOrCreateItemNode(id) {
  let rec = itemNodes.get(id);
  if (rec) return rec;
  const box = el("div", "item");
  const top = el("div", "row");
  const name = el("span", "name");
  const badges = el("span", "badges");
  const prio = el("span", "prio");
  const shield = el("span", "shield");
  const badge = el("span", "badge");
  badges.append(prio, shield, badge);
  top.append(name, badges);

  const bar = el("div", "bar");
  const fill = el("i");
  bar.append(fill);

  const segBar = el("div", "seg-bar");
  const info = el("div", "dim");
  const err = el("div", "err");
  const details = el("div", "details");
  const url = el("div", "dim");
  const meta = el("div", "dim");
  details.append(url, meta);
  box.append(top, bar, segBar, info, err, details);

  box.onclick = (e) => {
    if (window.getSelection && window.getSelection().toString()) return;
    if (e.ctrlKey || e.metaKey) selected.has(id) ? selected.delete(id) : selected.add(id);
    else selected = new Set([id]);
    render();
  };
  box.ondblclick = () => {
    const it = items.find((x) => x.ID === id);
    if (it && it.Status === "completed") openItem(it);
  };

  rec = { box, name, prio, shield, badge, bar, fill, segBar, info, err, details, url, meta };
  itemNodes.set(id, rec);
  return rec;
}

function renderSpeedGraph() {
  const line = $("#speedLine");
  if (!line || !speedHistory.length) return;
  const maxVal = Math.max(1024, ...speedHistory);
  const w = 180;
  const h = 26;
  const pts = speedHistory
    .map((v, idx) => {
      const x = (idx / Math.max(1, speedHistory.length - 1)) * w;
      const y = h - (v / maxVal) * (h - 2) + 1;
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(" ");
  line.setAttribute("points", pts);
}

function renderSegments(segBar, segs, status) {
  if (status !== "downloading" || !Array.isArray(segs) || segs.length <= 1) {
    segBar.style.display = "none";
    return;
  }
  segBar.style.display = "flex";
  while (segBar.children.length < segs.length) {
    const slot = el("div", "seg-slot");
    slot.append(el("span"));
    segBar.append(slot);
  }
  while (segBar.children.length > segs.length) {
    segBar.lastChild.remove();
  }
  segs.forEach((s, i) => {
    const total = Math.max(1, s.end - s.start + 1);
    const pct = Math.min(100, (s.done / total) * 100);
    segBar.children[i].firstChild.style.width = `${pct.toFixed(1)}%`;
  });
}

function visibleItems() {
  const q = $("#search").value.trim().toLowerCase();
  return items
    .filter((i) => matchesFilter(i, filter) && (!q || `${i.Name} ${i.URL}`.toLowerCase().includes(q)))
    .reverse();
}

function render() {
  const dict = TRANSLATIONS[lang] || TRANSLATIONS.en;

  for (const [f, rec] of filterButtons) {
    rec.btn.classList.toggle("on", f === filter);
    const n = items.filter((i) => matchesFilter(i, f)).length;
    rec.count.textContent = n ? String(n) : "";
  }

  const gamingActive = Boolean(settings?.GamingMode || (settings?.GamingAuto && activeWatchedApp));
  $("#gamingBtn").classList.toggle("active-pill", gamingActive);
  $("#gamingBtn").textContent = gamingActive
    ? `🎮 ${dict.gamingBtn}${activeWatchedApp ? ` (${activeWatchedApp})` : " ON"}`
    : `🎮 ${dict.gamingBtn}`;

  const shown = visibleItems();
  const visibleIDs = new Set(shown.map((i) => i.ID));
  for (const id of [...selected]) {
    if (!visibleIDs.has(id)) selected.delete(id);
  }

  const list = $("#list");
  for (const [id, rec] of itemNodes) {
    if (!visibleIDs.has(id)) {
      rec.box.remove();
      itemNodes.delete(id);
    }
  }

  if (!shown.length) {
    if (list.firstChild !== emptyNode) list.replaceChildren(emptyNode);
  } else {
    if (emptyNode.parentNode === list) emptyNode.remove();
    shown.forEach((i, idx) => {
      const rec = getOrCreateItemNode(i.ID);
      const isSel = selected.has(i.ID);
      rec.box.className = isSel ? "item sel" : "item";
      rec.name.textContent = i.Name || i.URL;
      rec.prio.textContent = i.Priority > 0 ? `P+${i.Priority}` : "";
      rec.prio.style.display = i.Priority > 0 ? "" : "none";

      if (i.Status === "completed" && i.ScanStatus && i.ScanStatus !== "unscanned") {
        rec.shield.style.display = "";
        rec.shield.className = i.ScanStatus === "flagged" ? "shield flagged" : "shield";
        rec.shield.textContent = i.ScanStatus === "flagged" ? "⚠ Flagged" : "🛡 Safe";
        rec.shield.title = i.ScanDetail || "";
      } else {
        rec.shield.style.display = "none";
      }

      rec.badge.textContent = dict.statuses[i.Status] || i.Status;
      rec.badge.className = `badge ${i.Status}`;

      const indeterminate = i.Status === "downloading" && i.Size < 0;
      const pct = i.Status === "completed" ? 100 : i.Size > 0 ? Math.min(100, (i.Done / i.Size) * 100) : 0;
      rec.bar.className = indeterminate ? "bar indeterminate" : "bar";
      rec.fill.style.width = `${pct}%`;
      renderSegments(rec.segBar, i.Segments, i.Status);

      let infoText =
        i.Size < 0
          ? `${formatSize(i.Done)} / ?`
          : `${pct.toFixed(1)}%  ·  ${formatSize(i.Done)} / ${formatSize(i.Size)}`;
      if (i.Mirrors > 0) infoText += `  ·  +${i.Mirrors} mirrors`;
      if (i.Status === "downloading") {
        infoText += `  ·  ${formatSize(i.Speed)}/s  ·  ${i.Connections} conn`;
        if (i.Size > 0) {
          if (i.Done >= i.Size) infoText += `  ·  ${dict.verifying}`;
          else if (i.Speed > 1) infoText += `  ·  ${formatEta((i.Size - i.Done) / i.Speed)} ${dict.left}`;
        }
      }
      rec.info.textContent = infoText;

      rec.err.textContent = i.Error || "";
      rec.err.style.display = i.Error ? "" : "none";

      rec.details.style.display = isSel ? "" : "none";
      if (isSel) {
        rec.url.textContent = i.URL;
        rec.meta.textContent = `${i.Folder}  ·  added ${i.Added}${i.ScanDetail ? `  ·  ${i.ScanDetail}` : ""}`;
      }

      const currentAtIdx = list.children[idx];
      if (currentAtIdx !== rec.box) {
        list.insertBefore(rec.box, currentAtIdx || null);
      }
    });
  }

  const chosen = shown.filter((i) => selected.has(i.ID));
  $("#resumeBtn").disabled = !chosen.some((i) => i.Status === "paused" || i.Status === "failed");
  $("#pauseBtn").disabled = !chosen.some((i) => i.Status === "downloading" || i.Status === "queued");
  $("#refreshBtn").disabled = !(chosen.length === 1 && (chosen[0].Status === "paused" || chosen[0].Status === "failed"));
  $("#prioUpBtn").disabled = chosen.length !== 1;
  $("#copyCurlBtn").disabled = chosen.length !== 1;
  $("#removeBtn").disabled = !chosen.length;
  $("#openBtn").disabled = !(chosen.length === 1 && chosen[0].Status === "completed");
  $("#folderBtn").disabled = chosen.length !== 1;
  $("#startAll").disabled = !items.some((i) => i.Status === "paused" || i.Status === "failed");
  $("#pauseAll").disabled = !items.some((i) => i.Status === "downloading" || i.Status === "queued");
  $("#clearDone").disabled = !items.some((i) => i.Status === "completed");

  const totalSpd = items.reduce((a, i) => a + i.Speed, 0);
  $("#basketSpeed").textContent = `${formatSize(totalSpd)}/s`;
  const limitStr = settings && settings.LimitKB ? `  ·  ${dict.limitTag} ${settings.LimitKB} KB/s` : "";
  const schedStr = settings && settings.SchedEnabled ? `  ·  ⏰ ${settings.SchedStart}–${settings.SchedEnd}` : "";
  const gameStr = gamingActive ? `  ·  🎮 ${settings.GamingLimitKB} KB/s` : "";
  $("#status").textContent = `${dict.totalSpeed} ${formatSize(totalSpd)}/s  ·  ${items.length} ${dict.downloadsCount}${limitStr}${schedStr}${gameStr}  ·  ${engineName}`;
  renderSpeedGraph();
}

async function refresh() {
  if (stopped) return;
  try {
    const s = await api("state");
    items = s.items || [];
    settings = s.settings || {};
    speedHistory = s.speedHistory || [];
    lanInfo = s.lan || { enabled: false, url: "", pin: "" };
    plugins = s.plugins || [];
    activeWatchedApp = s.activeWatchedApp || "";
    if (s.engine) engineName = s.engine;
    caps = { ytdlp: Boolean(s.ytdlp), ffmpeg: Boolean(s.ffmpeg), aria2c: Boolean(s.aria2c) };

    if (!initialLoaded) {
      initialLoaded = true;
      for (const it of items) {
        if (it.Status === "completed") knownCompleted.add(it.ID);
      }
      if (settings.Language && !localStorage.zdmLang) applyLanguage(settings.Language);
    } else {
      for (const it of items) {
        if (it.Status === "completed" && !knownCompleted.has(it.ID)) {
          knownCompleted.add(it.ID);
          playCompletionChime();
          sendDesktopNotification(it.Name || it.URL);
          notify(`${t(lang, "completedNotif")}: ${it.Name || it.URL}`);
        }
      }
    }
    render();
  } catch (e) {
    if (e && e.status === 403) $("#status").textContent = t(lang, "tokenError");
    else $("#status").textContent = t(lang, "disconnected");
  }
}

$("#gamingBtn").onclick = () => {
  if (!settings) return;
  act("gaming-mode", { enabled: !settings.GamingMode });
};

$("#langBtn").onclick = () => {
  const next = lang === "en" ? "ar" : "en";
  applyLanguage(next);
  render();
  if (settings) {
    api("settings", {
      settings: {
        folder: settings.Folder,
        connections: settings.Connections,
        simultaneous: settings.Simultaneous,
        limitKB: settings.LimitKB,
        language: next,
      },
    }).catch(() => {});
  }
};

async function pickFolder(targetInput) {
  try {
    const res = await api("browse-folder", { initial: targetInput.value });
    if (res && res.folder) targetInput.value = res.folder;
  } catch (err) {
    notify(err.message, true);
  }
}
$("#browseAddBtn").onclick = () => pickFolder($("#addDlg form").elements.folder);
$("#browseSetBtn").onclick = () => pickFolder($("#setDlg form").elements.folder);

const ids = () => [...selected];
$("#resumeBtn").onclick = () => act("resume", { ids: ids() });
$("#pauseBtn").onclick = () => act("pause", { ids: ids() });
$("#prioUpBtn").onclick = () => {
  const id = ids()[0];
  if (id !== undefined) act("priority", { id, move: "up" });
};
$("#copyCurlBtn").onclick = async () => {
  const it = items.find((i) => selected.has(i.ID));
  if (!it || !it.Curl) return;
  try {
    await navigator.clipboard.writeText(it.Curl);
    notify("Copied cURL command to clipboard.");
  } catch {
    notify(it.Curl);
  }
};

$("#curlBtn").onclick = () => {
  $("#curlDlg form").reset();
  $("#curlErr").textContent = "";
  $("#curlDlg").showModal();
};
$("#curlDlg form").onsubmit = async (e) => {
  e.preventDefault();
  try {
    await api("import-curl", { command: e.target.elements.command.value, queue: true });
    $("#curlDlg").close();
    notify("Imported cURL download.");
    refresh();
  } catch (err) {
    $("#curlErr").textContent = err.message;
  }
};

// Automation Rules Modal
async function loadRulesUI() {
  const res = await api("rules");
  const box = $("#rulesList");
  box.replaceChildren();
  const list = res.rules || [];
  if (!list.length) {
    box.append(el("div", "dim", "No automation rules yet."));
    return;
  }
  for (const r of list) {
    const row = el("div", "rule-row");
    const cond = [r.MatchExt && `ext:${r.MatchExt}`, r.MatchDomain && `domain:${r.MatchDomain}`, r.MinSizeMB && `>=${r.MinSizeMB}MB`]
      .filter(Boolean)
      .join(" & ") || "all files";
    row.append(el("span", "", `${r.Name} — IF (${cond}) → ${r.Action}${r.ActionValue ? `: ${r.ActionValue}` : ""}`));
    const del = el("button", "", "✕");
    del.onclick = async () => {
      await api("rules/delete", { id: r.ID });
      loadRulesUI();
    };
    row.append(del);
    box.append(row);
  }
}
$("#rulesBtn").onclick = async () => {
  $("#ruleErr").textContent = "";
  await loadRulesUI();
  $("#rulesDlg").showModal();
};
$("#ruleForm").onsubmit = async (e) => {
  e.preventDefault();
  const v = e.target.elements;
  try {
    await api("rules/add", {
      name: v.name.value,
      matchExt: v.matchExt.value,
      matchDomain: v.matchDomain.value,
      minSizeMB: +v.minSizeMB.value,
      action: v.action.value,
      actionValue: v.actionValue.value,
    });
    e.target.reset();
    loadRulesUI();
    notify("Automation rule added.");
  } catch (err) {
    $("#ruleErr").textContent = err.message;
  }
};

// Analytics & Export Modal
$("#statsBtn").onclick = async () => {
  const st = await api("analytics");
  const grid = $("#kpiGrid");
  grid.replaceChildren();
  for (const [val, label] of [
    [formatSize(st.totalBytes || 0), "Total Downloaded"],
    [String(st.totalFiles || 0), "Files Completed"],
    [`${formatSize(st.peakSpeed || 0)}/s`, "Peak Speed"],
  ]) {
    const card = el("div", "kpi");
    card.append(el("b", "", val), el("span", "dim", label));
    grid.append(card);
  }
  const bars = $("#dailyBars");
  bars.replaceChildren();
  const days = st.daily || [];
  const maxB = Math.max(1, ...days.map((d) => d.bytes));
  if (!days.length) {
    bars.append(el("div", "dim", "No daily history yet."));
  } else {
    for (const d of days) {
      const col = el("div", "d-col");
      col.style.height = `${Math.max(8, (d.bytes / maxB) * 100)}%`;
      col.title = `${d.day}: ${formatSize(d.bytes)} (${d.files} files)`;
      bars.append(col);
    }
  }
  $("#statsDlg").showModal();
};

async function triggerExport(fmt) {
  const res = await api("export", { format: fmt });
  const blob = new Blob([res.content], { type: res.mime });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = `zdm-history.${fmt}`;
  a.click();
  URL.revokeObjectURL(a.href);
}
$("#exportCsvBtn").onclick = () => triggerExport("csv");
$("#exportJsonBtn").onclick = () => triggerExport("json");

$("#refreshBtn").onclick = () => {
  const it = items.find((i) => selected.has(i.ID));
  if (!it) return;
  refreshTargetId = it.ID;
  const f = $("#refreshDlg form");
  f.reset();
  f.elements.url.value = it.URL;
  $("#refreshErr").textContent = "";
  $("#refreshDlg").showModal();
};
$("#refreshDlg form").onsubmit = async (e) => {
  e.preventDefault();
  try {
    await api("refresh-link", { id: refreshTargetId, url: e.target.elements.url.value.trim() });
    $("#refreshDlg").close();
    notify(t(lang, "linkRefreshedToast"));
    refresh();
  } catch (err) {
    $("#refreshErr").textContent = err.message;
  }
};

$("#startAll").onclick = () =>
  act("resume", { ids: items.filter((i) => i.Status === "paused" || i.Status === "failed").map((i) => i.ID) });
$("#pauseAll").onclick = () =>
  act("pause", { ids: items.filter((i) => i.Status === "downloading" || i.Status === "queued").map((i) => i.ID) });
$("#clearDone").onclick = () => {
  if (!confirm("Clear all completed downloads from the list?\nDownloaded files on disk are kept.")) return;
  act("clear");
};
$("#folderBtn").onclick = () => act("open", { ids: ids(), folder: "folder" });
$("#openBtn").onclick = () => openItem(items.find((i) => selected.has(i.ID)));
$("#removeBtn").onclick = () => {
  if (!selected.size || !confirm("Remove the selected downloads from the list?\nPartial data of unfinished downloads is deleted.")) return;
  const done = items.some((i) => selected.has(i.ID) && i.Status === "completed");
  const deleteFile = done && confirm("Also permanently delete the downloaded files from disk?\nCancel keeps the files.");
  const toRemove = ids();
  selected.clear();
  act("remove", { ids: toRemove, deleteFile });
};

let dupTimer = null;
function updateAddSingleFields() {
  const f = $("#addDlg form").elements;
  const lines = f.urls.value.split("\n").map((s) => s.trim()).filter(Boolean);
  const hasPattern = lines.some((l) => /\[[0-9a-zA-Z]+-[0-9a-zA-Z]+(?::[0-9]+)?\]/.test(l));
  const multi = lines.length > 1 || hasPattern;
  f.name.disabled = multi;
  f.sha256.disabled = multi;
  if (multi) {
    f.name.value = "";
    f.sha256.value = "";
  }
  clearTimeout(dupTimer);
  dupTimer = setTimeout(async () => {
    if (lines.length === 1 && hasPattern) {
      try {
        const res = await api("expand-pattern", { pattern: lines[0] });
        $("#patternPreview").textContent = `Batch pattern expands to ${res.count} URLs (${res.urls[0]} … ${res.urls[res.urls.length - 1]})`;
      } catch {
        $("#patternPreview").textContent = "";
      }
    } else {
      $("#patternPreview").textContent = "";
    }
    if (lines.length === 1 && !hasPattern) {
      try {
        const res = await api("check-duplicate", { url: lines[0] });
        $("#dupWarn").textContent = res.duplicate
          ? `⚠ Duplicate detected: already in list as "${res.duplicate.name}" (${res.duplicate.status}) in ${res.duplicate.folder}`
          : "";
      } catch {
        $("#dupWarn").textContent = "";
      }
    } else {
      $("#dupWarn").textContent = "";
    }
  }, 250);
}
$("#addDlg textarea[name=urls]").oninput = updateAddSingleFields;

$("#basket").onclick = () => $("#addBtn").click();
$("#addBtn").onclick = async () => {
  const f = $("#addDlg form");
  f.reset();
  f.elements.folder.value = settings?.Folder ?? "";
  f.elements.connections.value = settings?.Connections ?? 8;
  $("#patternPreview").textContent = "";
  $("#dupWarn").textContent = "";
  try {
    const clip = (await navigator.clipboard.readText()).trim();
    if (/^(https?|ftps?):\/\/\S+|^magnet:\?/i.test(clip)) f.elements.urls.value = clip;
  } catch {}
  updateAddSingleFields();
  $("#addErr").textContent = "";
  $("#addDlg").showModal();
  if ("Notification" in window && Notification.permission === "default") {
    Notification.requestPermission().catch(() => {});
  }
};

$("#addDlg form").onsubmit = async (e) => {
  e.preventDefault();
  const v = e.target.elements;
  const headers = {};
  if (v.cookie.value.trim()) headers.Cookie = v.cookie.value.trim();
  if (v.referer.value.trim()) headers.Referer = v.referer.value.trim();
  if (v.authorization.value.trim()) headers.Authorization = v.authorization.value.trim();
  try {
    await api("add", {
      urls: v.urls.value,
      folder: v.folder.value.trim(),
      name: v.name.value.trim(),
      sha256: v.sha256.value.trim(),
      connections: +v.connections.value,
      headers,
      mirrors: v.mirrors.value,
      autoExtract: v.autoExtract.checked,
    });
    $("#addDlg").close();
    filter = "All";
    refresh();
  } catch (err) {
    $("#addErr").textContent = err.message;
  }
};

$("#settingsBtn").onclick = () => {
  if (!settings) {
    notify("Waiting for ZDM connection…", true);
    return;
  }
  const v = $("#setDlg form").elements;
  v.folder.value = settings.Folder ?? "";
  v.connections.value = settings.Connections ?? 8;
  v.simultaneous.value = settings.Simultaneous ?? 3;
  v.limit.value = settings.LimitKB ?? 0;
  v.autoCategorize.checked = Boolean(settings.AutoCategorize);
  v.proxy.value = settings.Proxy ?? "";
  v.postAction.value = settings.PostAction ?? "none";
  v.gamingAuto.checked = Boolean(settings.GamingAuto);
  v.gamingLimit.value = settings.GamingLimitKB ?? 250;
  v.watchedApps.value = settings.WatchedApps ?? "";
  v.safetyScan.checked = Boolean(settings.SafetyScan);
  v.virusTotalKey.value = settings.VirusTotalKey ?? "";
  v.schedEnabled.checked = Boolean(settings.SchedEnabled);
  v.schedStart.value = settings.SchedStart ?? "00:00";
  v.schedEnd.value = settings.SchedEnd ?? "06:00";
  v.schedLimit.value = settings.SchedLimitKB ?? 0;
  v.lanEnabled.checked = Boolean(settings.LanEnabled);
  v.lanPin.value = settings.LanPin ?? "";
  $("#lanUrlDisplay").textContent = lanInfo.enabled ? `Phone PWA URL: ${lanInfo.url}` : "";
  $("#setErr").textContent = "";
  $("#setDlg").showModal();
};

$("#setDlg form").onsubmit = async (e) => {
  e.preventDefault();
  const v = e.target.elements;
  try {
    await api("settings", {
      settings: {
        folder: v.folder.value.trim(),
        connections: +v.connections.value,
        simultaneous: +v.simultaneous.value,
        limitKB: +v.limit.value,
        language: lang,
        autoCategorize: v.autoCategorize.checked,
        proxy: v.proxy.value.trim(),
        postAction: v.postAction.value,
        gamingAuto: v.gamingAuto.checked,
        gamingLimitKB: +v.gamingLimit.value,
        watchedApps: v.watchedApps.value.trim(),
        safetyScan: v.safetyScan.checked,
        virusTotalKey: v.virusTotalKey.value.trim(),
        schedEnabled: v.schedEnabled.checked,
        schedStart: v.schedStart.value,
        schedEnd: v.schedEnd.value,
        schedLimitKB: +v.schedLimit.value,
        lanEnabled: v.lanEnabled.checked,
        lanPin: v.lanPin.value.trim(),
      },
    });
    $("#setDlg").close();
    notify(t(lang, "savedToast"));
    refresh();
  } catch (err) {
    $("#setErr").textContent = err.message;
  }
};

document.querySelectorAll("[data-close]").forEach((b) => (b.onclick = () => b.closest("dialog").close()));
$("#exitBtn").onclick = async () => {
  if (!confirm("Exit ZDM? Active downloads stop and continue next time.")) return;
  stopped = true;
  try {
    await api("exit");
    document.body.replaceChildren(el("div", "empty", "ZDM has closed. You can close this window."));
    window.close();
  } catch (err) {
    stopped = false;
    notify(err.message || "Could not stop ZDM.", true);
  }
};
$("#aboutBtn").onclick = () => {
  $("#aboutCaps").textContent = `Engine: ${engineName} · ffmpeg: ${caps.ffmpeg ? "yes" : "optional"} · yt-dlp: ${caps.ytdlp ? "yes" : "optional"} · aria2c: ${caps.aria2c ? "yes" : "optional"}`;
  const pList = $("#pluginList");
  pList.replaceChildren(el("strong", "", `Loaded Plugins (${plugins.length}):`));
  for (const p of plugins) {
    pList.append(el("div", "", `• ${p.name} v${p.version} — ${p.description}`));
  }
  $("#aboutDlg").showModal();
};
$("#search").oninput = render;

let dragDepth = 0;
window.addEventListener("dragenter", (e) => {
  e.preventDefault();
  dragDepth++;
  $("#dropOverlay").classList.add("active");
});
window.addEventListener("dragover", (e) => e.preventDefault());
window.addEventListener("dragleave", () => {
  dragDepth = Math.max(0, dragDepth - 1);
  if (dragDepth === 0) $("#dropOverlay").classList.remove("active");
});
window.addEventListener("drop", async (e) => {
  e.preventDefault();
  dragDepth = 0;
  $("#dropOverlay").classList.remove("active");
  let droppedUrls = [];
  if (e.dataTransfer.files && e.dataTransfer.files.length) {
    for (const file of e.dataTransfer.files) {
      if (file.name.toLowerCase().endsWith(".txt")) {
        const text = await file.text();
        droppedUrls.push(...text.split(/\r?\n/).map((l) => l.trim()).filter((l) => /^(https?|ftps?):\/\/|^magnet:\?/i.test(l)));
      }
    }
  } else {
    const raw = (e.dataTransfer.getData("text/uri-list") || e.dataTransfer.getData("text/plain") || "").trim();
    droppedUrls = raw.split(/\r?\n/).map((l) => l.trim()).filter((l) => /^(https?|ftps?):\/\/|^magnet:\?/i.test(l));
  }
  if (droppedUrls.length) {
    act("add", { urls: droppedUrls.join("\n") });
    notify(`Queued ${droppedUrls.length} dropped link(s).`);
  }
});

document.addEventListener("keydown", (e) => {
  if (document.querySelector("dialog[open]")) return;
  const typing = e.target.tagName === "INPUT" || e.target.tagName === "TEXTAREA";
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "n") {
    e.preventDefault();
    $("#addBtn").click();
  }
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "a" && !typing) {
    e.preventDefault();
    selected = new Set(visibleItems().map((i) => i.ID));
    render();
  }
  if (e.key === "Escape" && !typing && selected.size) {
    selected.clear();
    render();
  }
  if (e.key === "Delete" && !typing) $("#removeBtn").click();
});

applyLanguage(lang);
(async function loop() {
  await refresh();
  if (!stopped) setTimeout(loop, 700);
})();
