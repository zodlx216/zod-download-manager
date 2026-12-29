"""HLS (.m3u8) & MPEG-DASH (.mpd) streaming playlist downloader + ffmpeg auto-muxer + optional yt-dlp integration."""

from __future__ import annotations

import shutil
import subprocess
import threading
import urllib.parse
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Callable, Optional

import rust_bridge


def is_hls_url(url: str) -> bool:
    return urllib.parse.urlsplit(url).path.lower().endswith(".m3u8")


def is_dash_url(url: str) -> bool:
    return urllib.parse.urlsplit(url).path.lower().endswith(".mpd")


def has_ytdlp() -> bool:
    return shutil.which("yt-dlp") is not None


def has_ffmpeg() -> bool:
    return shutil.which("ffmpeg") is not None


def _parse_m3u8(text: str, base_url: str) -> tuple[Optional[str], list[str]]:
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    best_bw = -1
    best_variant: Optional[str] = None
    segments: list[str] = []

    i = 0
    while i < len(lines):
        line = lines[i]
        if line.startswith("#EXT-X-STREAM-INF:"):
            bw = 0
            for part in line.split(":", 1)[1].split(","):
                if part.strip().startswith("BANDWIDTH="):
                    try:
                        bw = int(part.strip().split("=", 1)[1])
                    except ValueError:
                        bw = 0
            if i + 1 < len(lines) and not lines[i + 1].startswith("#"):
                candidate = urllib.parse.urljoin(base_url, lines[i + 1])
                if bw > best_bw:
                    best_bw = bw
                    best_variant = candidate
                i += 2
                continue
        elif not line.startswith("#"):
            segments.append(urllib.parse.urljoin(base_url, line))
        i += 1

    return best_variant, segments


def _remux_with_ffmpeg(src: Path, dst_mp4: Path) -> bool:
    if not has_ffmpeg():
        return False
    proc = subprocess.run(
        ["ffmpeg", "-y", "-i", str(src), "-c", "copy", str(dst_mp4)],
        capture_output=True,
        check=False,
    )
    return proc.returncode == 0 and dst_mp4.is_file()


def download_hls(
    url: str,
    part_path: Path,
    folder: Path,
    custom_name: str,
    open_http_fn: Callable,
    limiter: object,
    cancel: threading.Event,
    headers: Optional[dict[str, str]] = None,
    proxy: str = "",
    on_started: Callable[[str, int], None] = lambda _n, _s: None,
    on_progress: Callable[[int], None] = lambda _d: None,
    on_active: Callable[[int], None] = lambda _d: None,
) -> str:
    playlist_url = url
    for _ in range(3):
        conn, res, final_url = open_http_fn(playlist_url, headers=headers, proxy=proxy)
        try:
            body = res.read().decode("utf-8", errors="replace")
        finally:
            conn.close()
        variant, segments = _parse_m3u8(body, final_url)
        if variant and not segments:
            playlist_url = variant
            continue
        break
    else:
        raise RuntimeError("HLS master playlist redirect depth exceeded")

    if not segments:
        raise RuntimeError("no media segments found in HLS playlist")

    base_stem = custom_name.strip() if custom_name else Path(urllib.parse.urlsplit(url).path).stem
    base_stem = base_stem or "stream"
    if base_stem.lower().endswith((".ts", ".mp4")):
        raw_name = base_stem
    else:
        raw_name = f"{base_stem}.mp4" if has_ffmpeg() else f"{base_stem}.ts"
    final_name = rust_bridge.safe_name(raw_name)
    on_started(final_name, -1)

    with open(part_path, "wb") as out:
        for seg_url in segments:
            if cancel.is_set():
                raise RuntimeError("cancelled")
            conn, res, _ = open_http_fn(seg_url, headers=headers, proxy=proxy)
            on_active(1)
            try:
                while True:
                    if cancel.is_set():
                        raise RuntimeError("cancelled")
                    chunk_sz = limiter.chunk_size()  # type: ignore[attr-defined]
                    data = res.read(chunk_sz)
                    if not data:
                        break
                    out.write(data)
                    n = len(data)
                    on_progress(n)
                    limiter.wait(n, cancel)  # type: ignore[attr-defined]
            finally:
                on_active(-1)
                conn.close()
        out.flush()

    if final_name.lower().endswith(".mp4") and has_ffmpeg():
        muxed = part_path.with_suffix(".muxed.mp4")
        if _remux_with_ffmpeg(part_path, muxed):
            try:
                part_path.unlink()
            except OSError:
                pass
            return rust_bridge.publish_file(muxed, folder, final_name)

    return rust_bridge.publish_file(part_path, folder, final_name)


def parse_dash_mpd(xml_text: str, base_url: str) -> list[str]:
    """Extract segment/media URLs from an MPEG-DASH (.mpd) manifest (SegmentList or BaseURL)."""
    root = ET.fromstring(xml_text)
    urls: list[str] = []
    for elem in root.iter():
        tag = elem.tag.split("}")[-1]
        if tag == "SegmentURL":
            media_attr = elem.attrib.get("media")
            if media_attr:
                urls.append(urllib.parse.urljoin(base_url, media_attr))
        elif tag == "Initialization":
            src = elem.attrib.get("sourceURL")
            if src:
                urls.append(urllib.parse.urljoin(base_url, src))
    if not urls:
        for elem in root.iter():
            if elem.tag.split("}")[-1] == "BaseURL" and (elem.text or "").strip():
                urls.append(urllib.parse.urljoin(base_url, elem.text.strip()))
    return urls


def download_dash(
    url: str,
    part_path: Path,
    folder: Path,
    custom_name: str,
    open_http_fn: Callable,
    limiter: object,
    cancel: threading.Event,
    headers: Optional[dict[str, str]] = None,
    proxy: str = "",
    on_started: Callable[[str, int], None] = lambda _n, _s: None,
    on_progress: Callable[[int], None] = lambda _d: None,
    on_active: Callable[[int], None] = lambda _d: None,
) -> str:
    """Download an MPEG-DASH (.mpd) stream and merge segments cleanly."""
    conn, res, final_url = open_http_fn(url, headers=headers, proxy=proxy)
    try:
        xml_text = res.read().decode("utf-8", errors="replace")
    finally:
        conn.close()

    seg_urls = parse_dash_mpd(xml_text, final_url)
    if not seg_urls:
        raise RuntimeError("no downloadable segments found in DASH .mpd manifest")

    base_stem = custom_name.strip() if custom_name else Path(urllib.parse.urlsplit(url).path).stem
    raw_name = base_stem if base_stem.lower().endswith(".mp4") else f"{base_stem or 'dash_video'}.mp4"
    final_name = rust_bridge.safe_name(raw_name)
    on_started(final_name, -1)

    with open(part_path, "wb") as out:
        for seg_url in seg_urls:
            if cancel.is_set():
                raise RuntimeError("cancelled")
            conn, res, _ = open_http_fn(seg_url, headers=headers, proxy=proxy)
            on_active(1)
            try:
                while True:
                    if cancel.is_set():
                        raise RuntimeError("cancelled")
                    data = res.read(limiter.chunk_size())  # type: ignore[attr-defined]
                    if not data:
                        break
                    out.write(data)
                    on_progress(len(data))
                    limiter.wait(len(data), cancel)  # type: ignore[attr-defined]
            finally:
                on_active(-1)
                conn.close()
        out.flush()

    return rust_bridge.publish_file(part_path, folder, final_name)


def download_with_ytdlp(url: str, folder: Path) -> str:
    if not has_ytdlp():
        raise RuntimeError("yt-dlp is not installed on this system")
    folder.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(
        ["yt-dlp", "-P", str(folder), "--print", "after_move:filename", url],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or "yt-dlp failed")
    lines = [ln.strip() for ln in proc.stdout.splitlines() if ln.strip()]
    return Path(lines[-1]).name if lines else "video"
