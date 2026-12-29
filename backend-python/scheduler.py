"""Download Scheduler — time-window evaluation supporting overnight schedules."""

from __future__ import annotations

import datetime
import re

HHMM_RE = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")


def normalize_hhmm(value: str, fallback: str) -> str:
    value = value.strip()
    return value if HHMM_RE.match(value) else fallback


def _to_minutes(hhmm: str) -> int:
    h, m = hhmm.split(":", 1)
    return int(h) * 60 + int(m)


def is_in_window(start_hhmm: str, end_hhmm: str, now: datetime.datetime | None = None) -> bool:
    """Return True if now falls within [start_hhmm, end_hhmm), supporting overnight wrap."""
    now = now or datetime.datetime.now()
    cur = now.hour * 60 + now.minute
    start = _to_minutes(normalize_hhmm(start_hhmm, "00:00"))
    end = _to_minutes(normalize_hhmm(end_hhmm, "06:00"))
    if start == end:
        return True
    if start < end:
        return start <= cur < end
    # Overnight window, e.g., 23:00 -> 06:00
    return cur >= start or cur < end
