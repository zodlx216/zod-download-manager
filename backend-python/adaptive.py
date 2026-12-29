"""Adaptive Bandwidth Controller — Smart Gaming & Video Call Mode."""

from __future__ import annotations

import subprocess
import sys

DEFAULT_WATCHED_APPS = "zoom,teams,discord,obs,obs64,cs2,valorant,steam,dota2,fortnite"


def detect_active_watched_app(watched_csv: str) -> str:
    """Return the first watched app currently running on the system, or empty string."""
    names = [n.strip().lower() for n in (watched_csv or "").split(",") if n.strip()]
    if not names:
        return ""
    try:
        if sys.platform == "win32":
            proc = subprocess.run(
                ["tasklist", "/NH", "/FO", "CSV"],
                capture_output=True,
                text=True,
                timeout=2,
                check=False,
            )
            listing = proc.stdout.lower()
        else:
            proc = subprocess.run(
                ["ps", "-eo", "comm="],
                capture_output=True,
                text=True,
                timeout=2,
                check=False,
            )
            listing = proc.stdout.lower()
    except OSError:
        return ""

    lines = [ln.strip().strip('"') for ln in listing.splitlines() if ln.strip()]
    for target in names:
        for proc_line in lines:
            exe = proc_line.split(",")[0].strip('"')
            if exe == target or exe == f"{target}.exe" or exe.startswith(target + "-"):
                return target
    return ""
