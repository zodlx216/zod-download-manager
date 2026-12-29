"""Automation Rules Engine — user-defined IF -> THEN post-download and pre-download rules."""

from __future__ import annotations

import http.client
import json
import shutil
import ssl
import urllib.parse
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import rust_bridge


@dataclass
class AutomationRule:
    id: int
    name: str
    enabled: bool = True
    match_ext: str = ""       # comma-separated extensions, e.g. "zip,rar"
    match_domain: str = ""    # substring match on host/URL, e.g. "github.com"
    min_size_mb: int = 0      # trigger when size >= min_size_mb
    action: str = "move"      # move | extract_and_delete | boost_priority | defer_paused | webhook
    action_value: str = ""    # target folder path or webhook URL

    def to_api(self) -> dict[str, Any]:
        return {
            "ID": self.id,
            "Name": self.name,
            "Enabled": self.enabled,
            "MatchExt": self.match_ext,
            "MatchDomain": self.match_domain,
            "MinSizeMB": self.min_size_mb,
            "Action": self.action,
            "ActionValue": self.action_value,
        }


def rule_matches(rule: AutomationRule, url: str, name: str, size_bytes: int) -> bool:
    if not rule.enabled:
        return False
    if rule.match_ext.strip():
        exts = {e.strip().lower().lstrip(".") for e in rule.match_ext.split(",") if e.strip()}
        dot = name.rfind(".")
        cur_ext = name[dot + 1 :].lower() if dot > 0 else ""
        if cur_ext not in exts:
            return False
    if rule.match_domain.strip():
        host = urllib.parse.urlsplit(url).netloc.lower()
        needle = rule.match_domain.strip().lower()
        if needle not in host and needle not in url.lower():
            return False
    if rule.min_size_mb > 0 and size_bytes >= 0:
        if size_bytes < rule.min_size_mb * 1024 * 1024:
            return False
    return True


def _send_webhook(webhook_url: str, payload: dict[str, Any]) -> None:
    p = urllib.parse.urlsplit(webhook_url)
    if p.scheme not in ("http", "https") or not p.hostname:
        return
    body = json.dumps(payload).encode("utf-8")
    path = (p.path or "/") + (f"?{p.query}" if p.query else "")
    conn = (
        http.client.HTTPSConnection(p.hostname, p.port or 443, timeout=8, context=ssl.create_default_context())
        if p.scheme == "https"
        else http.client.HTTPConnection(p.hostname, p.port or 80, timeout=8)
    )
    try:
        conn.request("POST", path, body=body, headers={"Content-Type": "application/json", "User-Agent": "ZDM-Rules/3.0"})
        res = conn.getresponse()
        res.read()
    except OSError:
        pass
    finally:
        conn.close()


def apply_post_rules(
    rules: list[AutomationRule], url: str, file_path: Path, size_bytes: int
) -> Path:
    """Apply matching post-download rules (move, extract_and_delete, webhook). Returns updated file_path."""
    current = file_path
    for rule in rules:
        if not rule_matches(rule, url, current.name, size_bytes):
            continue
        if rule.action == "move" and rule.action_value.strip():
            dest_dir = Path(rule.action_value.strip())
            if dest_dir.is_absolute():
                dest_dir.mkdir(parents=True, exist_ok=True)
                target = dest_dir / current.name
                if target != current and current.is_file():
                    shutil.move(str(current), str(target))
                    current = target
        elif rule.action == "extract_and_delete" and current.suffix.lower() == ".zip" and current.is_file():
            extracted = rust_bridge.extract_zip_safely(current)
            if extracted is not None:
                try:
                    current.unlink()
                except OSError:
                    pass
        elif rule.action == "webhook" and rule.action_value.strip():
            _send_webhook(
                rule.action_value.strip(),
                {
                    "event": "download_completed",
                    "name": current.name,
                    "folder": str(current.parent),
                    "size": size_bytes,
                    "url": url,
                    "rule": rule.name,
                    "content": f"ZDM completed: {current.name} ({size_bytes} bytes)",
                },
            )
    return current
