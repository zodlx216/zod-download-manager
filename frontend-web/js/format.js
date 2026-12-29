// Pure formatting and file classification utilities (shared with Node unit tests).

export const RISKY_EXTENSIONS = new Set(
  "exe msi bat cmd ps1 scr vbs vbe js jse jar com lnk reg hta wsf wsh pif cpl msc inf chm iso img vhd vhdx sh command pkg dmg appimage".split(" ")
);

export const CATEGORIES = {
  Programs: new Set("exe msi apk dmg deb appimage".split(" ")),
  Documents: new Set("pdf doc docx xls xlsx ppt pptx txt epub".split(" ")),
  Music: new Set("mp3 wav flac aac m4a ogg".split(" ")),
  Videos: new Set("mp4 mkv webm mov avi".split(" ")),
  Compressed: new Set("zip rar 7z tar gz xz iso".split(" ")),
};

export const FILTERS = [
  "All",
  "Downloading",
  "Queued",
  "Paused",
  "Completed",
  "Failed",
  ...Object.keys(CATEGORIES),
  "Other",
];

export function extractExt(name) {
  const s = name || "";
  const dot = s.lastIndexOf(".");
  return dot > 0 ? s.slice(dot + 1).toLowerCase() : "";
}

export function isRiskyFile(name) {
  return RISKY_EXTENSIONS.has(extractExt(name));
}

export function categoryOf(item) {
  const e = extractExt(item.Name);
  for (const [cat, exts] of Object.entries(CATEGORIES)) {
    if (exts.has(e)) return cat;
  }
  return "Other";
}

export function matchesFilter(item, filter) {
  return filter === "All" || item.Status === filter.toLowerCase() || categoryOf(item) === filter;
}

export function formatSize(bytes) {
  if (bytes < 0 || !Number.isFinite(bytes)) return "?";
  const units = ["B", "KB", "MB", "GB", "TB"];
  let idx = 0;
  let n = bytes;
  while (n >= 1024 && idx < units.length - 1) {
    n /= 1024;
    idx++;
  }
  return `${n.toFixed(idx ? 1 : 0)} ${units[idx]}`;
}

export function formatEta(seconds) {
  if (seconds < 60) return `${Math.max(1, Math.ceil(seconds))} s`;
  if (seconds < 3600) return `${Math.ceil(seconds / 60)} min`;
  return `${(seconds / 3600).toFixed(1)} h`;
}
