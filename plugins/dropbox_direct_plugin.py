"""Built-in ZDM Plugin: resolves Dropbox share links (?dl=0 -> ?dl=1) for direct downloading."""

from __future__ import annotations

import urllib.parse


def can_handle(url: str) -> bool:
    host = urllib.parse.urlsplit(url.strip()).netloc.lower()
    return host.endswith("dropbox.com")


def resolve(url: str) -> dict:
    p = urllib.parse.urlsplit(url.strip())
    qs = urllib.parse.parse_qs(p.query, keep_blank_values=True)
    qs["dl"] = ["1"]
    new_query = urllib.parse.urlencode(qs, doseq=True)
    direct = urllib.parse.urlunsplit((p.scheme, p.netloc, p.path, new_query, ""))
    return {"url": direct}


def register() -> dict:
    return {
        "name": "Dropbox Direct Link",
        "version": "1.0",
        "description": "Converts Dropbox preview links (?dl=0) to direct downloads (?dl=1).",
        "can_handle": can_handle,
        "resolve": resolve,
    }
