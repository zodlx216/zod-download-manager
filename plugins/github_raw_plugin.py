"""Built-in ZDM Plugin: normalizes GitHub blob links to raw direct-download URLs."""

from __future__ import annotations

import re

GH_BLOB_RE = re.compile(r"^https://github\.com/([^/]+)/([^/]+)/blob/(.+)$")


def can_handle(url: str) -> bool:
    return bool(GH_BLOB_RE.match(url.strip()))


def resolve(url: str) -> dict:
    m = GH_BLOB_RE.match(url.strip())
    if not m:
        return {"url": url}
    owner, repo, rest = m.groups()
    raw_url = f"https://raw.githubusercontent.com/{owner}/{repo}/{rest}"
    return {"url": raw_url}


def register() -> dict:
    return {
        "name": "GitHub Raw Resolver",
        "version": "1.0",
        "description": "Automatically converts GitHub /blob/ links to direct raw download URLs.",
        "can_handle": can_handle,
        "resolve": resolve,
    }
