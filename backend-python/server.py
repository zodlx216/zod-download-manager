"""ZOD Download Manager 3.0 — Local HTTP API, Folder Picker, Full Mobile PWA Remote, Rules, Analytics & Plugins Server."""

from __future__ import annotations

import argparse
import base64
import hmac
import http.client
import http.server
import json
import os
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any, Optional

_BACKEND_DIR = str(Path(__file__).resolve().parent)
if _BACKEND_DIR not in sys.path:
    sys.path.insert(0, _BACKEND_DIR)

import importers
import manager as mgr_mod
import media
import rust_bridge
import torrent

ROOT_DIR = Path(__file__).resolve().parent.parent
WEB_DIR = ROOT_DIR / "frontend-web"
ASSETS_DIR = ROOT_DIR / "assets"
TICK_SEC = 0.5
IDLE_EXIT_TICKS = 360


def default_data_dir() -> Path:
    if sys.platform == "win32":
        base = os.environ.get("APPDATA") or str(Path.home())
        return Path(base) / "ZDM"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "ZDM"
    xdg = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(xdg) / "ZDM"


def acquire_instance_lock(data_dir: Path) -> Optional[Any]:
    data_dir.mkdir(parents=True, exist_ok=True)
    lock_file = open(data_dir / "instance.lock", "a+b")
    try:
        if sys.platform == "win32":
            import msvcrt

            msvcrt.locking(lock_file.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        return lock_file
    except OSError:
        lock_file.close()
        return None


def open_path(target: Path) -> None:
    if not target.exists():
        raise FileNotFoundError("the file or folder no longer exists")
    if sys.platform == "win32":
        os.startfile(str(target))  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(target)])
    else:
        subprocess.Popen(["xdg-open", str(target)])


def _open_browser_fallback(link: str) -> None:
    if sys.platform == "win32":
        for root_env in ("ProgramFiles(x86)", "ProgramFiles", "LocalAppData"):
            base = os.environ.get(root_env)
            if not base:
                continue
            for rel in (
                r"Microsoft\Edge\Application\msedge.exe",
                r"Google\Chrome\Application\chrome.exe",
            ):
                exe = Path(base) / rel
                if exe.is_file():
                    try:
                        subprocess.Popen([str(exe), f"--app={link}"])
                        return
                    except OSError:
                        pass
        os.startfile(link)  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", link])
    else:
        for browser in (
            "google-chrome",
            "google-chrome-stable",
            "chromium",
            "chromium-browser",
            "microsoft-edge",
            "microsoft-edge-stable",
            "brave-browser",
            "vivaldi",
        ):
            exe = shutil.which(browser)
            if exe:
                try:
                    subprocess.Popen([exe, f"--app={link}"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    return
                except OSError:
                    pass
        subprocess.Popen(["xdg-open", link], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _find_native_gui() -> Optional[Path]:
    exe_name = "zdm-desktop.exe" if sys.platform == "win32" else "zdm-desktop"
    for cand in (ROOT_DIR / "bin" / exe_name, ROOT_DIR / exe_name):
        if cand.is_file() and (sys.platform == "win32" or os.access(cand, os.X_OK)):
            return cand
    found = shutil.which(exe_name)
    return Path(found) if found else None


def open_window(link: str) -> None:
    """Open ZDM in its native standalone desktop window, falling back to browser app mode."""
    native_gui = _find_native_gui()
    if native_gui and (sys.platform == "win32" or os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        cmd = [str(native_gui), link]
        if sys.platform != "win32":
            logo = ASSETS_DIR / "logo.png"
            if logo.is_file():
                cmd.extend(["--icon", str(logo)])
        try:
            proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

            def _watch_fallback() -> None:
                try:
                    rc = proc.wait(timeout=4.0)
                    if rc != 0:
                        _open_browser_fallback(link)
                except subprocess.TimeoutExpired:
                    pass

            threading.Thread(target=_watch_fallback, daemon=True).start()
            return
        except OSError:
            pass
    _open_browser_fallback(link)


def browse_folder_dialog(initial: str = "") -> str:
    if sys.platform == "win32":
        safe_init = initial.replace("'", "")
        ps_script = (
            "Add-Type -AssemblyName System.Windows.Forms;"
            "$d = New-Object System.Windows.Forms.FolderBrowserDialog;"
            f"if (Test-Path '{safe_init}') {{ $d.SelectedPath = '{safe_init}'; }}"
            "if ($d.ShowDialog() -eq 'OK') { Write-Output $d.SelectedPath }"
        )
        proc = subprocess.run(["powershell", "-NoProfile", "-Command", ps_script], capture_output=True, text=True)
        return proc.stdout.strip()
    if sys.platform == "darwin":
        proc = subprocess.run(
            ["osascript", "-e", 'POSIX path of (choose folder with prompt "Select download folder")'],
            capture_output=True,
            text=True,
        )
        return proc.stdout.strip()
    if shutil.which("zenity"):
        cmd = ["zenity", "--file-selection", "--directory", "--title=Select download folder"]
        if initial and Path(initial).is_dir():
            cmd.append(f"--filename={initial.rstrip('/')}/")
        proc = subprocess.run(cmd, capture_output=True, text=True)
        return proc.stdout.strip()
    if shutil.which("kdialog"):
        proc = subprocess.run(["kdialog", "--getexistingdirectory", initial or str(Path.home())], capture_output=True, text=True)
        return proc.stdout.strip()
    try:
        import tkinter as tk
        from tkinter import filedialog

        root = tk.Tk()
        root.withdraw()
        selected = filedialog.askdirectory(initialdir=initial or str(Path.home()))
        root.destroy()
        return selected or ""
    except Exception:
        raise RuntimeError("no desktop folder picker available on this system")


def detect_lan_ip() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))
            return str(s.getsockname()[0])
    except OSError:
        return "127.0.0.1"


def already_running(running_file: Path) -> bool:
    try:
        raw = running_file.read_text(encoding="utf-8").strip()
    except OSError:
        return False
    if " " not in raw:
        return False
    host_port, token = raw.split(" ", 1)
    if not host_port.startswith("127.0.0.1:") or not token:
        return False
    try:
        port = int(host_port.split(":", 1)[1])
        if not (1 <= port <= 65535):
            return False
    except ValueError:
        return False
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=2)
    try:
        conn.request("POST", "/api/show", body="{}", headers={"X-Token": token})
        res = conn.getresponse()
        res.read()
        return res.status == 200
    except OSError:
        return False
    finally:
        conn.close()


REMOTE_PWA_MANIFEST = json.dumps(
    {
        "name": "ZOD Download Manager Remote",
        "short_name": "ZDM Remote",
        "start_url": "/remote",
        "display": "standalone",
        "background_color": "#100020",
        "theme_color": "#803cff",
    }
)

REMOTE_MOBILE_HTML = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<link rel="manifest" href="/remote/manifest.webmanifest"><meta name="theme-color" content="#803cff">
<title>ZDM Mobile Remote PWA</title>
<style>
body{margin:0;padding:16px;font:15px/1.5 system-ui,sans-serif;background:#100020;color:#fff;max-width:520px;margin:auto}
h2{background:linear-gradient(90deg,#803cff,#f0448b);-webkit-background-clip:text;color:transparent;margin:0 0 12px}
input,textarea{width:100%;box-sizing:border-box;padding:10px;border-radius:8px;border:1px solid #3d2a60;background:#1a0d2e;color:#fff;margin:6px 0 10px;font:inherit}
button{padding:10px 14px;border:0;border-radius:8px;background:linear-gradient(90deg,#803cff,#f0448b);color:#fff;font:inherit;font-weight:600;cursor:pointer}
.btn-sm{padding:5px 9px;font-size:12px;background:#2a1a45;border:1px solid #3d2a60}
.card{background:#1a0d2e;border:1px solid #2a1a45;border-radius:10px;padding:10px;margin:8px 0}
.bar{height:5px;background:#100020;border-radius:3px;overflow:hidden;margin:6px 0}.bar i{display:block;height:100%;background:linear-gradient(90deg,#803cff,#f0448b)}
.row{display:flex;justify-content:space-between;align-items:center;gap:8px}.dim{color:#b9afc7;font-size:12px}
#msg{margin:8px 0;font-size:13px;color:#7ef2c0}
</style></head><body>
<h2>ZOD Download Manager — Remote</h2>
<input id="pin" type="password" placeholder="6-digit Pairing PIN">
<textarea id="urls" rows="3" placeholder="Paste HTTP/HTTPS/FTP/Magnet links (one per line)…"></textarea>
<button id="send" style="width:100%">Send to Desktop ZDM</button>
<div id="msg"></div>
<div id="items"></div>
<script>
const pinEl = document.getElementById("pin");
const p = new URLSearchParams(location.search).get("pin") || localStorage.zdmPin || "";
if (p) { pinEl.value = p; localStorage.zdmPin = p; }
pinEl.onchange = () => { localStorage.zdmPin = pinEl.value.trim(); };
async function rApi(ep, body = {}) {
  const r = await fetch("/remote/" + ep, {method:"POST", headers:{"X-Pin":pinEl.value.trim(),"Content-Type":"application/json"}, body:JSON.stringify(body)});
  const d = await r.json();
  if (!r.ok) throw new Error(d.error || "Error");
  return d;
}
document.getElementById("send").onclick = async () => {
  const msg = document.getElementById("msg");
  try {
    await rApi("add", {urls: document.getElementById("urls").value.trim()});
    document.getElementById("urls").value = "";
    msg.style.color = "#7ef2c0"; msg.textContent = "Queued on desktop ZDM!";
    poll();
  } catch (e) { msg.style.color = "#ff8fb8"; msg.textContent = e.message; }
};
async function poll() {
  if (!pinEl.value.trim()) return;
  try {
    const d = await rApi("state");
    const box = document.getElementById("items");
    box.innerHTML = "";
    (d.items || []).slice().reverse().forEach(it => {
      const pct = it.Status === "completed" ? 100 : (it.Size > 0 ? Math.min(100, it.Done / it.Size * 100) : 0);
      const card = document.createElement("div"); card.className = "card";
      card.innerHTML = `<div class="row"><b>${(it.Name || it.URL).slice(0,40)}</b><span class="dim">${it.Status}</span></div>
        <div class="bar"><i style="width:${pct.toFixed(1)}%"></i></div>
        <div class="row"><span class="dim">${pct.toFixed(1)}%</span><div>
        <button class="btn-sm" data-a="pause" data-id="${it.ID}">Pause</button>
        <button class="btn-sm" data-a="resume" data-id="${it.ID}">Resume</button></div></div>`;
      box.append(card);
    });
    box.querySelectorAll("button[data-a]").forEach(b => b.onclick = () => rApi(b.dataset.a, {ids:[+b.dataset.id]}).then(poll));
  } catch {}
}
setInterval(poll, 1500); poll();
</script></body></html>"""


class LanRemoteManager:
    """Optional PIN-protected LAN Mobile PWA server allowing full download control over Wi-Fi."""

    def __init__(self, manager: mgr_mod.DownloadManager) -> None:
        self.manager = manager
        self._lock = threading.Lock()
        self._httpd: Optional[http.server.ThreadingHTTPServer] = None
        self._pin = ""
        self.port = 0

    def configure(self, enabled: bool, pin: str) -> None:
        with self._lock:
            self._pin = pin
            if enabled and self._httpd is None:
                outer = self

                class LanHandler(http.server.BaseHTTPRequestHandler):
                    def log_message(self, format, *args):  # noqa: A002
                        return

                    def do_GET(self):  # noqa: N802
                        if self.path == "/":
                            self.send_response(302)
                            self.send_header("Location", "/remote")
                            self.end_headers()
                            return
                        if self.path == "/remote/manifest.webmanifest":
                            body = REMOTE_PWA_MANIFEST.encode("utf-8")
                            self.send_response(200)
                            self.send_header("Content-Type", "application/manifest+json")
                            self.send_header("Content-Length", str(len(body)))
                            self.end_headers()
                            self.wfile.write(body)
                            return
                        if self.path.startswith("/remote"):
                            body = REMOTE_MOBILE_HTML.encode("utf-8")
                            self.send_response(200)
                            self.send_header("Content-Type", "text/html; charset=utf-8")
                            self.send_header("Content-Length", str(len(body)))
                            self.end_headers()
                            self.wfile.write(body)
                            return
                        self.send_error(404)

                    def do_POST(self):  # noqa: N802
                        if self.path not in ("/remote/add", "/remote/state", "/remote/pause", "/remote/resume"):
                            self.send_error(404)
                            return
                        pin_hdr = self.headers.get("X-Pin") or ""
                        if not outer._pin or not hmac.compare_digest(pin_hdr, outer._pin):
                            self.send_response(403)
                            self.send_header("Content-Type", "application/json")
                            self.end_headers()
                            self.wfile.write(b'{"error":"invalid pairing PIN"}')
                            return
                        try:
                            ln = int(self.headers.get("Content-Length", "0"))
                            payload = json.loads((self.rfile.read(ln) if ln > 0 else b"{}").decode("utf-8"))
                            if self.path == "/remote/state":
                                items, _, _ = outer.manager.snapshot()
                                out: Any = {"items": items}
                            elif self.path == "/remote/add":
                                outer.manager.add(str(payload.get("urls") or "").split("\n"), "", "", "", 0)
                                out = {"ok": True}
                            elif self.path == "/remote/pause":
                                for item_id in payload.get("ids") or []:
                                    outer.manager.pause(int(item_id))
                                out = {"ok": True}
                            else:
                                for item_id in payload.get("ids") or []:
                                    outer.manager.resume(int(item_id))
                                out = {"ok": True}
                            body = json.dumps(out).encode("utf-8")
                            code = 200
                        except Exception as exc:
                            body = json.dumps({"error": str(exc)}).encode("utf-8")
                            code = 400
                        self.send_response(code)
                        self.send_header("Content-Type", "application/json")
                        self.send_header("Content-Length", str(len(body)))
                        self.end_headers()
                        self.wfile.write(body)

                bind_port = int(os.environ.get("ZDM_LAN_PORT") or "0")
                self._httpd = http.server.ThreadingHTTPServer(("0.0.0.0", bind_port), LanHandler)
                self._httpd.daemon_threads = True
                self.port = int(self._httpd.server_address[1])
                threading.Thread(target=self._httpd.serve_forever, daemon=True).start()
            elif not enabled and self._httpd is not None:
                self._httpd.shutdown()
                self._httpd.server_close()
                self._httpd = None
                self.port = 0

    def info(self) -> dict[str, Any]:
        with self._lock:
            if not self._httpd:
                return {"enabled": False, "url": "", "pin": self._pin}
            ip = detect_lan_ip()
            return {
                "enabled": True,
                "url": f"http://{ip}:{self.port}/remote?pin={self._pin}",
                "pin": self._pin,
            }

    def close(self) -> None:
        self.configure(False, "")


class ZdmHttpServer(http.server.ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(
        self,
        server_address: tuple[str, int],
        manager: mgr_mod.DownloadManager,
        token: str,
        stop_event: threading.Event,
        lan_remote: Optional[LanRemoteManager] = None,
    ) -> None:
        self.manager = manager
        self.token = token
        self.stop_event = stop_event
        self.lan_remote = lan_remote
        self.idle_ticks = 0
        self.idle_lock = threading.Lock()
        super().__init__(server_address, ZdmRequestHandler)
        self.expected_host = f"127.0.0.1:{self.server_address[1]}"


class ZdmRequestHandler(http.server.BaseHTTPRequestHandler):
    server: ZdmHttpServer

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        return

    def _send_security_headers(self) -> None:
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")

    def _check_host(self) -> bool:
        if self.headers.get("Host") != self.server.expected_host:
            self.send_response(403)
            self._send_security_headers()
            self.end_headers()
            self.wfile.write(b"forbidden")
            return False
        return True

    def _serve_file(self, path: Path, content_type: str, cache: str = "no-store") -> None:
        if not path.is_file():
            self.send_error(404)
            return
        data = path.read_bytes()
        self.send_response(200)
        self._send_security_headers()
        self.send_header("Content-Type", content_type)
        self.send_header("Cache-Control", cache)
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:  # noqa: N802
        if not self._check_host():
            return
        routes = {
            "/": (WEB_DIR / "index.html", "text/html; charset=utf-8", "no-store"),
            "/styles.css": (WEB_DIR / "styles.css", "text/css; charset=utf-8", "no-store"),
            "/js/i18n.js": (WEB_DIR / "js" / "i18n.js", "application/javascript; charset=utf-8", "no-store"),
            "/js/format.js": (WEB_DIR / "js" / "format.js", "application/javascript; charset=utf-8", "no-store"),
            "/js/api.js": (WEB_DIR / "js" / "api.js", "application/javascript; charset=utf-8", "no-store"),
            "/js/app.js": (WEB_DIR / "js" / "app.js", "application/javascript; charset=utf-8", "no-store"),
            "/logo.png": (ASSETS_DIR / "logo.png", "image/png", "public, max-age=3600"),
        }
        entry = routes.get(self.path)
        if not entry:
            self.send_error(404)
            return
        self._serve_file(*entry)

    def _send_extension_cors_headers(self) -> None:
        origin = (self.headers.get("Origin") or "").strip()
        if origin.startswith("chrome-extension://") or origin.startswith("moz-extension://"):
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Access-Control-Allow-Methods", "POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type, X-Token")
            self.send_header("Vary", "Origin")

    def do_OPTIONS(self) -> None:  # noqa: N802
        if not self._check_host():
            return
        self.send_response(204)
        self._send_security_headers()
        self._send_extension_cors_headers()
        self.end_headers()

    def do_POST(self) -> None:  # noqa: N802
        if not self._check_host():
            return
        if not self.path.startswith("/api/"):
            self.send_error(404)
            return
        provided = self.headers.get("X-Token") or ""
        if not hmac.compare_digest(provided, self.server.token):
            self.send_response(403)
            self._send_security_headers()
            self._send_extension_cors_headers()
            self.end_headers()
            self.wfile.write(b"forbidden")
            return

        with self.server.idle_lock:
            self.server.idle_ticks = 0

        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length > (2 << 20):
                raise ValueError("request too large")
            raw = self.rfile.read(length) if length > 0 else b"{}"
            payload = json.loads(raw.decode("utf-8"))
        except Exception:
            self.send_response(400)
            self._send_security_headers()
            self._send_extension_cors_headers()
            self.end_headers()
            self.wfile.write(b"bad request")
            return

        action = self.path[len("/api/") :]
        status = 200
        out: Any = None
        try:
            out = self._dispatch(action, payload)
        except Exception as exc:
            status = 400
            out = {"error": str(exc)}

        body = json.dumps(out).encode("utf-8")
        self.send_response(status)
        self._send_security_headers()
        self._send_extension_cors_headers()
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _dispatch(self, action: str, data: dict[str, Any]) -> Any:
        m = self.server.manager
        if action == "state":
            items, settings, _ = m.snapshot()
            return {
                "items": items,
                "settings": settings,
                "speedHistory": m.speed_series(),
                "engine": "rust+python" if rust_bridge.find_rust_binary() else "python",
                "ytdlp": media.has_ytdlp(),
                "ffmpeg": media.has_ffmpeg(),
                "aria2c": torrent.has_aria2c(),
                "activeWatchedApp": m.active_watched_app,
                "plugins": m.plugins.list_plugins(),
                "lan": self.server.lan_remote.info() if self.server.lan_remote else {"enabled": False},
            }
        if action == "add":
            urls = str(data.get("urls") or data.get("URLs") or "").split("\n")
            hdrs = data.get("headers") or {}
            if not isinstance(hdrs, dict):
                hdrs = {}
            mirrors_raw = data.get("mirrors") or []
            if isinstance(mirrors_raw, str):
                mirrors = [x.strip() for x in mirrors_raw.splitlines() if x.strip()]
            elif isinstance(mirrors_raw, list):
                mirrors = [str(x).strip() for x in mirrors_raw if str(x).strip()]
            else:
                mirrors = []
            m.add(
                urls,
                str(data.get("folder") or data.get("Folder") or ""),
                str(data.get("name") or data.get("Name") or ""),
                str(data.get("sha256") or data.get("checksum") or data.get("SHA256") or ""),
                int(data.get("connections") or data.get("Connections") or 0),
                headers=hdrs,
                mirrors=mirrors,
                priority=int(data.get("priority") or 0),
                auto_extract=bool(data.get("autoExtract") or False),
            )
            return None
        if action == "import-curl":
            parsed = importers.parse_curl_command(str(data.get("command") or ""))
            if data.get("queue"):
                m.add(
                    [parsed.url],
                    str(data.get("folder") or ""),
                    str(data.get("name") or ""),
                    "",
                    int(data.get("connections") or 0),
                    headers=parsed.headers,
                )
            return {"url": parsed.url, "headers": parsed.headers}
        if action == "expand-pattern":
            urls = importers.expand_url_pattern(str(data.get("pattern") or ""))
            return {"urls": urls, "count": len(urls)}
        if action == "check-duplicate":
            dup = m.find_duplicate(str(data.get("url") or ""))
            return {"duplicate": dup}
        if action == "inspect-torrent":
            raw_b64 = str(data.get("torrentBase64") or "")
            mag = str(data.get("magnet") or "")
            tinfo = torrent.parse_torrent_bytes(base64.b64decode(raw_b64)) if raw_b64 else torrent.parse_magnet_uri(mag)
            return {
                "name": tinfo.name,
                "infoHash": tinfo.info_hash,
                "totalSize": tinfo.total_size,
                "files": tinfo.files,
                "trackers": tinfo.trackers,
                "webseeds": tinfo.webseeds,
            }
        if action == "gaming-mode":
            m.set_gaming_mode(bool(data.get("enabled")))
            return {"enabled": m.settings.gaming_mode}
        if action == "rules":
            return {"rules": m.list_rules()}
        if action == "rules/add":
            return m.add_rule(
                str(data.get("name") or "Rule"),
                str(data.get("matchExt") or ""),
                str(data.get("matchDomain") or ""),
                int(data.get("minSizeMB") or 0),
                str(data.get("action") or "move"),
                str(data.get("actionValue") or ""),
            )
        if action == "rules/delete":
            m.delete_rule(int(data["id"]))
            return {"ok": True}
        if action == "analytics":
            return m.get_analytics()
        if action == "export":
            fmt = str(data.get("format") or "json").lower()
            content, mime = m.export_history(fmt)
            return {"format": fmt, "mime": mime, "content": content}
        if action == "plugins":
            m.plugins.reload()
            return {"plugins": m.plugins.list_plugins()}
        if action == "refresh-link":
            m.refresh_link(int(data["id"]), str(data.get("url") or ""))
            return None
        if action == "priority":
            m.set_priority(int(data["id"]), str(data.get("move") or "up"))
            return None
        if action == "browse-folder":
            return {"folder": browse_folder_dialog(str(data.get("initial") or ""))}
        if action == "lan-info":
            return self.server.lan_remote.info() if self.server.lan_remote else {"enabled": False}
        if action == "pause":
            for item_id in data.get("ids") or data.get("IDs") or []:
                m.pause(int(item_id))
            return None
        if action == "resume":
            for item_id in data.get("ids") or data.get("IDs") or []:
                m.resume(int(item_id))
            return None
        if action == "remove":
            del_file = bool(data.get("deleteFile") or data.get("DeleteFile") or False)
            for item_id in data.get("ids") or data.get("IDs") or []:
                m.remove(int(item_id), del_file)
            return None
        if action == "clear":
            return {"removed": m.clear_completed()}
        if action == "settings":
            s = data.get("settings") or data.get("Settings") or {}
            m.configure(
                folder=str(s.get("folder") or s.get("Folder") or ""),
                connections=int(s.get("connections") or s.get("Connections") or 8),
                simultaneous=int(s.get("simultaneous") or s.get("Simultaneous") or 3),
                limit_kb=int(s.get("limitKB") or s.get("LimitKB") or 0),
                language=s.get("language") or s.get("Language"),
                auto_categorize=s.get("autoCategorize") if "autoCategorize" in s else s.get("AutoCategorize"),
                proxy=s.get("proxy") if "proxy" in s else s.get("Proxy"),
                post_action=s.get("postAction") or s.get("PostAction"),
                sched_enabled=s.get("schedEnabled") if "schedEnabled" in s else s.get("SchedEnabled"),
                sched_start=s.get("schedStart") or s.get("SchedStart"),
                sched_end=s.get("schedEnd") or s.get("SchedEnd"),
                sched_limit_kb=s.get("schedLimitKB") if "schedLimitKB" in s else s.get("SchedLimitKB"),
                lan_enabled=s.get("lanEnabled") if "lanEnabled" in s else s.get("LanEnabled"),
                lan_pin=s.get("lanPin") if "lanPin" in s else s.get("LanPin"),
                gaming_mode=s.get("gamingMode") if "gamingMode" in s else s.get("GamingMode"),
                gaming_auto=s.get("gamingAuto") if "gamingAuto" in s else s.get("GamingAuto"),
                gaming_limit_kb=s.get("gamingLimitKB") if "gamingLimitKB" in s else s.get("GamingLimitKB"),
                watched_apps=s.get("watchedApps") if "watchedApps" in s else s.get("WatchedApps"),
                safety_scan=s.get("safetyScan") if "safetyScan" in s else s.get("SafetyScan"),
                virustotal_key=s.get("virusTotalKey") if "virustotalKey" in s else s.get("VirusTotalKey"),
            )
            return None
        if action == "open":
            ids = data.get("ids") or data.get("IDs") or []
            items, _, _ = m.snapshot()
            for v in items:
                if len(ids) == 1 and v["ID"] == int(ids[0]):
                    if (data.get("folder") or data.get("Folder")) == "folder":
                        open_path(Path(v["Folder"]))
                        return None
                    if v["Status"] != "completed":
                        raise RuntimeError("the download is not finished")
                    if not v["Name"]:
                        raise RuntimeError("file name is missing")
                    open_path(Path(v["Folder"]) / v["Name"])
                    return None
            raise RuntimeError("download not found")
        if action == "exit":
            self.server.stop_event.set()
            return None
        if action == "show":
            link = f"http://{self.server.expected_host}/#{self.server.token}"
            threading.Thread(target=open_window, args=(link,), daemon=True).start()
            return None
        raise RuntimeError(f"unknown action: {action}")


def main() -> int:
    parser = argparse.ArgumentParser(description="ZOD Download Manager 3.0 (Polyglot Ultimate Edition)")
    parser.add_argument("--data", default=os.environ.get("ZDM_DATA_DIR") or str(default_data_dir()), help="directory for database and lock files")
    parser.add_argument("--downloads", default=os.environ.get("ZDM_DOWNLOADS_DIR") or str(Path.home() / "Downloads"), help="default downloads folder")
    parser.add_argument("--no-window", action="store_true", help="print local URL instead of opening a window")
    parser.add_argument("--no-idle-exit", action="store_true", help="keep daemon running indefinitely when idle (for servers/Docker)")
    args = parser.parse_args()

    no_idle_exit = args.no_idle_exit or (os.environ.get("ZDM_NO_IDLE_EXIT") == "1")
    data_dir = Path(args.data)
    downloads_dir = Path(args.downloads)
    downloads_dir.mkdir(parents=True, exist_ok=True)
    running_file = data_dir / "running"

    lock_handle = acquire_instance_lock(data_dir)
    if lock_handle is None:
        for _ in range(10):
            if already_running(running_file):
                return 0
            time.sleep(0.15)
        print("ZDM: another instance is already running", file=sys.stderr)
        return 1

    stop_event = threading.Event()
    token = secrets.token_hex(24)
    manager = mgr_mod.DownloadManager(data_dir, downloads_dir)
    lan_remote = LanRemoteManager(manager)
    manager.on_lan_settings_changed = lan_remote.configure

    env_lan_enabled = os.environ.get("ZDM_LAN_ENABLED") == "1"
    env_lan_pin = (os.environ.get("ZDM_LAN_PIN") or "").strip()
    lan_enabled = env_lan_enabled or manager.settings.lan_enabled
    lan_pin = env_lan_pin or manager.settings.lan_pin or "246810"
    lan_remote.configure(lan_enabled, lan_pin)

    server = ZdmHttpServer(("127.0.0.1", 0), manager, token, stop_event, lan_remote)

    def handle_sig(_signum: int, _frame: Any) -> None:
        stop_event.set()

    signal.signal(signal.SIGINT, handle_sig)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, handle_sig)

    serve_thread = threading.Thread(target=server.serve_forever, daemon=True)
    serve_thread.start()

    lock_content = f"{server.expected_host} {token}\n"
    running_file.write_text(lock_content, encoding="utf-8")

    link = f"http://{server.expected_host}/#{token}"
    if args.no_window:
        print(link, flush=True)
        if lan_enabled and lan_remote.port:
            print(f"LAN Remote PWA: http://0.0.0.0:{lan_remote.port}/remote", flush=True)
    else:
        open_window(link)

    try:
        while not stop_event.wait(timeout=TICK_SEC):
            manager.tick(TICK_SEC)
            _, _, busy = manager.snapshot()
            with server.idle_lock:
                if busy or no_idle_exit:
                    server.idle_ticks = 0
                else:
                    server.idle_ticks += 1
                    if server.idle_ticks >= IDLE_EXIT_TICKS:
                        stop_event.set()
    finally:
        lan_remote.close()
        server.shutdown()
        server.server_close()
        manager.close()
        try:
            if running_file.is_file() and running_file.read_text(encoding="utf-8") == lock_content:
                running_file.unlink()
        except OSError:
            pass
        lock_handle.close()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
