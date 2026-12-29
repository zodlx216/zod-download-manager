// ZOD Download Manager Extension — Shared pure helpers (Chrome, Firefox & Node compatible)

(function (root) {
  const DOWNLOADABLE_EXTS = new Set(
    "zip rar 7z tar gz bz2 xz zst iso img dmg pkg exe msi deb rpm appimage apk pdf epub doc docx xls xlsx ppt pptx mp3 flac wav aac ogg m4a mp4 mkv webm mov avi ts m3u8 mpd bin torrent".split(" ")
  );

  function extractExtFromUrl(url, filename) {
    const candidate = (filename || "").trim() || (() => {
      try {
        return new URL(url).pathname.split("/").pop() || "";
      } catch {
        return "";
      }
    })();
    const dot = candidate.lastIndexOf(".");
    return dot > 0 ? candidate.slice(dot + 1).toLowerCase() : "";
  }

  function isExcludedDomain(url, excludedCsv) {
    const list = String(excludedCsv || "")
      .split(/[\s,]+/)
      .map((d) => d.trim().toLowerCase())
      .filter(Boolean);
    if (!list.length) return false;
    try {
      const host = new URL(url).hostname.toLowerCase();
      return list.some((d) => host === d || host.endsWith("." + d));
    } catch {
      return false;
    }
  }

  function matchesExtensionFilter(url, filename, allowedExtCsv) {
    const allowed = String(allowedExtCsv || "")
      .split(/[\s,]+/)
      .map((e) => e.trim().toLowerCase().replace(/^\./, ""))
      .filter(Boolean);
    if (!allowed.length) return true;
    const ext = extractExtFromUrl(url, filename);
    return ext !== "" && allowed.includes(ext);
  }

  function formatCookieHeader(cookies) {
    if (!Array.isArray(cookies) || !cookies.length) return "";
    return cookies
      .filter((c) => c && c.name)
      .map((c) => `${c.name}=${c.value || ""}`)
      .join("; ");
  }

  function formatBytes(n) {
    if (n < 0 || !Number.isFinite(n)) return "?";
    const units = ["B", "KB", "MB", "GB", "TB"];
    let i = 0;
    let v = n;
    while (v >= 1024 && i < units.length - 1) {
      v /= 1024;
      i++;
    }
    return `${v.toFixed(i ? 1 : 0)} ${units[i]}`;
  }

  function filterDownloadableLinks(rawUrls) {
    const seen = new Set();
    const out = [];
    for (const u of rawUrls || []) {
      const s = String(u || "").trim();
      if (!s || seen.has(s)) continue;
      if (/^magnet:\?/i.test(s)) {
        seen.add(s);
        out.push(s);
        continue;
      }
      if (!/^(https?|ftps?):\/\//i.test(s)) continue;
      const ext = extractExtFromUrl(s, "");
      if (DOWNLOADABLE_EXTS.has(ext)) {
        seen.add(s);
        out.push(s);
      }
    }
    return out;
  }

  const ZdmHelpers = {
    DOWNLOADABLE_EXTS,
    extractExtFromUrl,
    isExcludedDomain,
    matchesExtensionFilter,
    formatCookieHeader,
    formatBytes,
    filterDownloadableLinks,
  };

  root.ZdmHelpers = ZdmHelpers;
  if (typeof module !== "undefined" && module.exports) {
    module.exports = ZdmHelpers;
  }
})(typeof globalThis !== "undefined" ? globalThis : self);
