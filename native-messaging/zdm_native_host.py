#!/usr/bin/env python3
"""ZOD Download Manager — Chrome/Edge Native Messaging Host.

Eliminates manual token copying by reading the active local ZDM session directly
and forwarding download requests from the browser extension over stdio JSON frames.
"""

from __future__ import annotations

import http.client
import json
import os
import struct
import sys
from pathlib import Path
from typing import Any, Optional


def default_data_dir() -> Path:
    if sys.platform == "win32":
        return Path(os.environ.get("APPDATA") or str(Path.home())) / "ZDM"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "ZDM"
    return Path(os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")) / "ZDM"


def read_session() -> Optional[tuple[str, int, str]]:
    running = default_data_dir() / "running"
    if not running.is_file():
        return None
    raw = running.read_text(encoding="utf-8").strip()
    if " " not in raw:
        return None
    host_port, token = raw.split(" ", 1)
    if not host_port.startswith("127.0.0.1:"):
        return None
    port = int(host_port.split(":", 1)[1])
    return "127.0.0.1", port, token


def read_message() -> Optional[dict[str, Any]]:
    raw_len = sys.stdin.buffer.read(4)
    if len(raw_len) < 4:
        return None
    msg_len = struct.unpack("<I", raw_len)[0]
    if msg_len > (1 << 20):
        return None
    data = sys.stdin.buffer.read(msg_len)
    return json.loads(data.decode("utf-8"))


def write_message(payload: dict[str, Any]) -> None:
    encoded = json.dumps(payload).encode("utf-8")
    sys.stdout.buffer.write(struct.pack("<I", len(encoded)))
    sys.stdout.buffer.write(encoded)
    sys.stdout.buffer.flush()


def forward_to_zdm(action: str, body: dict[str, Any]) -> dict[str, Any]:
    sess = read_session()
    if not sess:
        return {"ok": False, "error": "ZDM daemon is not running"}
    host, port, token = sess
    conn = http.client.HTTPConnection(host, port, timeout=5)
    try:
        conn.request(
            "POST",
            f"/api/{action}",
            body=json.dumps(body).encode("utf-8"),
            headers={"X-Token": token, "Content-Type": "application/json"},
        )
        res = conn.getresponse()
        text = res.read().decode("utf-8", errors="replace")
        if 200 <= res.status < 300:
            return {"ok": True, "data": json.loads(text) if text else None}
        return {"ok": False, "error": text or f"HTTP {res.status}"}
    except OSError as exc:
        return {"ok": False, "error": str(exc)}
    finally:
        conn.close()


def main() -> None:
    while True:
        msg = read_message()
        if msg is None:
            break
        action = str(msg.get("action") or "state")
        body = msg.get("body") or {}
        if action not in ("add", "state", "show", "pause", "resume"):
            write_message({"ok": False, "error": "disallowed action"})
            continue
        write_message(forward_to_zdm(action, body if isinstance(body, dict) else {}))


if __name__ == "__main__":
    main()
