"""Bridge to the native Rust zdm-core binary with transparent Python fallbacks."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path
from typing import Optional

BAD_CHARS_RE = re.compile(r'[<>:"|?*\x00-\x1f\x7f]')
RESERVED_RE = re.compile(r"^(con|prn|aux|nul|com\d|lpt\d)(\..*)?$", re.IGNORECASE)
HEX_RE = re.compile(r"^[0-9a-fA-F]+$")
MIN_SEGMENT = 256 * 1024
MAX_CONN = 32

HASH_LENGTHS = {
    32: "md5",
    40: "sha1",
    64: "sha256",
    128: "sha512",
}

CATEGORY_EXTENSIONS: dict[str, set[str]] = {
    "Programs": {"exe", "msi", "apk", "dmg", "deb", "rpm", "appimage"},
    "Documents": {"pdf", "doc", "docx", "xls", "xlsx", "ppt", "pptx", "txt", "epub"},
    "Music": {"mp3", "wav", "flac", "aac", "m4a", "ogg"},
    "Videos": {"mp4", "mkv", "webm", "mov", "avi", "ts"},
    "Compressed": {"zip", "rar", "7z", "tar", "gz", "xz", "iso"},
}


def find_rust_binary() -> Optional[Path]:
    """Locate the compiled Rust zdm-core executable if available."""
    env_bin = os.environ.get("ZDM_CORE_BIN")
    if env_bin and Path(env_bin).is_file():
        return Path(env_bin)

    exe = "zdm-core.exe" if sys.platform == "win32" else "zdm-core"
    root = Path(__file__).resolve().parent.parent
    candidates = [
        root / "bin" / exe,
        root / "core-rust" / "target" / "release" / exe,
        root / "core-rust" / "target" / "debug" / exe,
        Path(__file__).resolve().parent / exe,
        Path("/opt/zdm/bin") / exe,
    ]
    for path in candidates:
        if path.is_file():
            return path
    which_bin = shutil.which(exe)
    if which_bin:
        return Path(which_bin)
    return None


def _run_rust(args: list[str]) -> Optional[object]:
    binary = find_rust_binary()
    if not binary:
        return None
    proc = subprocess.run(
        [str(binary), *args],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        err_msg = proc.stderr.strip() or proc.stdout.strip() or "zdm-core error"
        try:
            err_msg = json.loads(err_msg).get("error", err_msg)
        except Exception:
            pass
        raise RuntimeError(err_msg)
    return json.loads(proc.stdout)


def parse_checksum(raw: str) -> tuple[str, str]:
    """Parse an optional checksum string into (algorithm, lowercase_hex).

    Accepts optional prefix (md5:, sha1:, sha256:, sha512:) or auto-detects by hex length.
    Returns ("", "") when empty, or raises ValueError if invalid.
    """
    raw = raw.strip()
    if not raw:
        return "", ""
    explicit_algo = ""
    if ":" in raw:
        prefix, rest = raw.split(":", 1)
        p = prefix.strip().lower().replace("-", "")
        if p in ("md5", "sha1", "sha256", "sha512"):
            explicit_algo = p
            raw = rest.strip()
    if not HEX_RE.match(raw):
        raise ValueError("checksum must be hexadecimal (MD5, SHA-1, SHA-256, or SHA-512)")
    detected = HASH_LENGTHS.get(len(raw))
    if not detected:
        raise ValueError("checksum must be 32 (MD5), 40 (SHA-1), 64 (SHA-256), or 128 (SHA-512) hex characters")
    if explicit_algo and explicit_algo != detected:
        raise ValueError(f"checksum length does not match {explicit_algo.upper()}")
    return detected, raw.lower()


def category_for_name(name: str) -> str:
    dot = name.rfind(".")
    if dot <= 0:
        return "Other"
    ext = name[dot + 1 :].lower()
    for cat, exts in CATEGORY_EXTENSIONS.items():
        if ext in exts:
            return cat
    return "Other"


def safe_name(name: str) -> str:
    """Sanitize an untrusted filename using Rust zdm-core (or Python fallback)."""
    res = _run_rust(["sanitize", name])
    if isinstance(res, dict) and "name" in res:
        return str(res["name"])

    cleaned = name.replace("\\", "/").rsplit("/", 1)[-1]
    cleaned = BAD_CHARS_RE.sub("_", cleaned).strip(" .")
    dot = cleaned.rfind(".")
    if dot > 0:
        stem, ext = cleaned[:dot], cleaned[dot:]
    else:
        stem, ext = cleaned, ""
    final_name = (stem[:150] + ext[:20]).strip(" .")
    if RESERVED_RE.match(final_name):
        final_name = "_" + final_name
    return final_name or "download"


def hash_file(path: Path, algo: str = "sha256") -> str:
    """Compute file digest using Rust zdm-core (md5/sha256) or hashlib (sha1/sha512/fallback)."""
    algo = algo.lower().replace("-", "")
    if algo in ("sha256", "md5"):
        res = _run_rust(["hash", "--algo", algo, str(path)])
        if isinstance(res, dict):
            digest = res.get("digest") or res.get("sha256")
            if digest:
                return str(digest)

    h = hashlib.new(algo)
    with open(path, "rb") as f:
        while chunk := f.read(256 * 1024):
            h.update(chunk)
    return h.hexdigest()


def split_segments(size: int, connections: int) -> list[dict[str, int]]:
    """Plan byte-range segments using Rust zdm-core (or Python fallback)."""
    if size <= 0:
        return []
    res = _run_rust(["plan", str(size), str(connections)])
    if isinstance(res, list):
        return [
            {"start": int(s["start"]), "end": int(s["end"]), "done": int(s.get("done", 0))}
            for s in res
        ]

    n = max(1, min(connections, MAX_CONN))
    n = max(1, min(n, size // MIN_SEGMENT))
    step = size // n
    segs = []
    for i in range(n):
        start = i * step
        end = size - 1 if i == n - 1 else (i + 1) * step - 1
        segs.append({"start": start, "end": end, "done": 0})
    return segs


def publish_file(part: Path, folder: Path, name: str) -> str:
    """Atomically publish part file without overwriting existing files."""
    folder.mkdir(parents=True, exist_ok=True)
    res = _run_rust(["publish", str(part), str(folder), name])
    if isinstance(res, dict) and "name" in res:
        return str(res["name"])

    dot = name.rfind(".")
    stem, ext = (name[:dot], name[dot:]) if dot > 0 else (name, "")
    for i in range(10_000):
        candidate = name if i == 0 else f"{stem} ({i}){ext}"
        target = folder / candidate
        try:
            os.link(part, target)
            try:
                os.unlink(part)
            except OSError:
                pass
            return candidate
        except FileExistsError:
            continue
        except OSError:
            try:
                fd = os.open(str(target), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
                os.close(fd)
            except FileExistsError:
                continue
            try:
                os.replace(part, target)
                return candidate
            except OSError:
                try:
                    os.unlink(target)
                except OSError:
                    pass
                raise
    raise RuntimeError("too many files with the same name")


def extract_zip_safely(zip_path: Path) -> Optional[Path]:
    """Safely extract a .zip archive into a sibling directory, blocking Zip-Slip traversal."""
    if not zipfile.is_zipfile(zip_path):
        return None
    dest = zip_path.parent / zip_path.stem
    dest.mkdir(parents=True, exist_ok=True)
    dest_resolved = dest.resolve()
    with zipfile.ZipFile(zip_path, "r") as zf:
        for member in zf.infolist():
            member_target = (dest / member.filename).resolve()
            if not str(member_target).startswith(str(dest_resolved) + os.sep) and member_target != dest_resolved:
                continue  # refuse path traversal entries
            if member.is_dir():
                member_target.mkdir(parents=True, exist_ok=True)
            else:
                member_target.parent.mkdir(parents=True, exist_ok=True)
                with zf.open(member, "r") as src, open(member_target, "wb") as dst:
                    while chunk := src.read(65536):
                        dst.write(chunk)
    return dest
