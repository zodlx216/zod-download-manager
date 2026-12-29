"""BitTorrent (.torrent & magnet:) parser, selective file inspector, BEP-19 WebSeed downloader, and aria2c bridge."""

from __future__ import annotations

import hashlib
import shutil
import subprocess
import urllib.parse
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


def bdecode(data: bytes) -> tuple[Any, int]:
    """Minimal pure-Python Bencode decoder (BEP 3)."""
    def _parse(pos: int) -> tuple[Any, int]:
        ch = data[pos : pos + 1]
        if ch == b"i":
            end = data.index(b"e", pos + 1)
            return int(data[pos + 1 : end]), end + 1
        if ch == b"l":
            out = []
            pos += 1
            while data[pos : pos + 1] != b"e":
                val, pos = _parse(pos)
                out.append(val)
            return out, pos + 1
        if ch == b"d":
            out = {}
            pos += 1
            while data[pos : pos + 1] != b"e":
                key, pos = _parse(pos)
                val, pos = _parse(pos)
                out[key] = val
            return out, pos + 1
        if ch.isdigit():
            colon = data.index(b":", pos)
            length = int(data[pos:colon])
            start = colon + 1
            return data[start : start + length], start + length
        raise ValueError(f"invalid bencode token at byte {pos}")

    return _parse(0)


def bencode(obj: Any) -> bytes:
    if isinstance(obj, int):
        return f"i{obj}e".encode("ascii")
    if isinstance(obj, bytes):
        return f"{len(obj)}:".encode("ascii") + obj
    if isinstance(obj, str):
        b = obj.encode("utf-8")
        return f"{len(b)}:".encode("ascii") + b
    if isinstance(obj, list):
        return b"l" + b"".join(bencode(x) for x in obj) + b"e"
    if isinstance(obj, dict):
        items = sorted(
            ((k.encode("utf-8") if isinstance(k, str) else k, v) for k, v in obj.items()),
            key=lambda kv: kv[0],
        )
        return b"d" + b"".join(bencode(k) + bencode(v) for k, v in items) + b"e"
    raise TypeError(f"cannot bencode {type(obj)}")


@dataclass
class TorrentInfo:
    name: str
    info_hash: str
    total_size: int
    files: list[dict[str, Any]] = field(default_factory=list)
    trackers: list[str] = field(default_factory=list)
    webseeds: list[str] = field(default_factory=list)


def parse_torrent_bytes(raw: bytes) -> TorrentInfo:
    meta, _ = bdecode(raw)
    if not isinstance(meta, dict) or b"info" not in meta:
        raise ValueError("invalid .torrent file (missing info dictionary)")
    info = meta[b"info"]
    info_hash = hashlib.sha1(bencode(info)).hexdigest()
    name = info.get(b"name", b"torrent").decode("utf-8", errors="replace")

    files: list[dict[str, Any]] = []
    if b"files" in info:
        total = 0
        for idx, f in enumerate(info[b"files"]):
            length = int(f[b"length"])
            parts = [p.decode("utf-8", errors="replace") for p in f[b"path"]]
            files.append({"index": idx + 1, "path": "/".join(parts), "size": length})
            total += length
    else:
        total = int(info.get(b"length", 0))
        files.append({"index": 1, "path": name, "size": total})

    trackers: list[str] = []
    if b"announce" in meta and isinstance(meta[b"announce"], bytes):
        trackers.append(meta[b"announce"].decode("utf-8", errors="replace"))
    for tier in meta.get(b"announce-list", []):
        for tr in tier:
            u = tr.decode("utf-8", errors="replace")
            if u not in trackers:
                trackers.append(u)

    webseeds: list[str] = []
    url_list = meta.get(b"url-list")
    if isinstance(url_list, bytes):
        webseeds.append(url_list.decode("utf-8", errors="replace"))
    elif isinstance(url_list, list):
        for u in url_list:
            if isinstance(u, bytes):
                webseeds.append(u.decode("utf-8", errors="replace"))

    return TorrentInfo(
        name=name,
        info_hash=info_hash,
        total_size=total,
        files=files,
        trackers=trackers,
        webseeds=webseeds,
    )


def parse_magnet_uri(uri: str) -> TorrentInfo:
    if not uri.lower().startswith("magnet:?"):
        raise ValueError("not a magnet: URI")
    qs = urllib.parse.parse_qs(uri[len("magnet:?") :])
    xt_list = qs.get("xt", [])
    info_hash = ""
    for xt in xt_list:
        if xt.lower().startswith("urn:btih:"):
            info_hash = xt[len("urn:btih:") :].lower()
            break
    if not info_hash:
        raise ValueError("magnet URI missing xt=urn:btih infohash")
    name = (qs.get("dn") or [f"torrent-{info_hash[:8]}"])[0]
    trackers = qs.get("tr", [])
    webseeds = qs.get("ws", [])
    return TorrentInfo(
        name=name,
        info_hash=info_hash,
        total_size=-1,
        files=[],
        trackers=trackers,
        webseeds=webseeds,
    )


def has_aria2c() -> bool:
    return shutil.which("aria2c") is not None


def download_magnet_via_aria2c(
    magnet_uri: str,
    folder: Path,
    select_files: str = "",
    limit_kb: int = 0,
) -> str:
    """Download a BitTorrent magnet URI via aria2c when installed."""
    if not has_aria2c():
        raise RuntimeError(
            "BitTorrent peer swarming requires aria2c (install aria2c, or use a magnet/torrent with HTTP WebSeed ws=)"
        )
    folder.mkdir(parents=True, exist_ok=True)
    cmd = ["aria2c", "--seed-time=0", "--dir", str(folder), "--summary-interval=0"]
    if select_files.strip():
        cmd.append(f"--select-file={select_files.strip()}")
    if limit_kb > 0:
        cmd.append(f"--max-overall-download-limit={limit_kb}K")
    cmd.append(magnet_uri)
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or proc.stdout.strip() or "aria2c failed")
    info = parse_magnet_uri(magnet_uri)
    return info.name
