"""Comprehensive tests for ZDM Polyglot 3.0 (cURL, Batch Patterns, Multi-Mirror, DASH, HLS, Torrent/Magnet, Safety Shield, Rules, Gaming Mode, Plugins, Analytics)."""

from __future__ import annotations

import datetime
import hashlib
import http.client
import http.server
import io
import json
import os
import tempfile
import threading
import time
import unittest
import urllib.parse
import zipfile
from pathlib import Path

import importers
import manager as mgr_mod
import scheduler
import server as srv_mod
import torrent


class FakeFileServer:
    def __init__(self) -> None:
        self.data = os.urandom(1536 * 1024 + 321)
        self.etag = '"v1"'
        self.required_cookie = ""
        self.hls_seg1 = b"HLS-SEGMENT-ONE-" * 100
        self.hls_seg2 = b"HLS-SEGMENT-TWO-" * 100
        self.dash_seg = b"DASH-MP4-DATA-" * 120
        zbuf = io.BytesIO()
        with zipfile.ZipFile(zbuf, "w") as zf:
            zf.writestr("hello.txt", "extracted-ok")
            zf.writestr("../../evil.txt", "must-be-blocked")
        self.zip_bytes = zbuf.getvalue()
        outer = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, format, *args):  # noqa: A002
                return

            def do_GET(self):  # noqa: N802
                if outer.required_cookie and self.headers.get("Cookie") != outer.required_cookie:
                    self.send_error(403)
                    return
                if self.path in ("/missing", "/dead-mirror"):
                    self.send_error(503 if self.path == "/dead-mirror" else 404)
                    return
                if self.path == "/expired":
                    self.send_error(403)
                    return
                if self.path == "/empty":
                    if self.headers.get("Range"):
                        self.send_response(416)
                        self.end_headers()
                        return
                    self.send_response(200)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                if self.path == "/stream.m3u8":
                    pl = b"#EXTM3U\n#EXTINF:5.0,\n/seg1.ts\n#EXTINF:5.0,\n/seg2.ts\n#EXT-X-ENDLIST\n"
                    self.send_response(200)
                    self.send_header("Content-Type", "application/vnd.apple.mpegurl")
                    self.send_header("Content-Length", str(len(pl)))
                    self.end_headers()
                    self.wfile.write(pl)
                    return
                if self.path == "/video.mpd":
                    mpd = b'<MPD><Period><AdaptationSet><Representation><SegmentList><SegmentURL media="/dash1.m4s"/></SegmentList></Representation></AdaptationSet></Period></MPD>'
                    self.send_response(200)
                    self.send_header("Content-Type", "application/dash+xml")
                    self.send_header("Content-Length", str(len(mpd)))
                    self.end_headers()
                    self.wfile.write(mpd)
                    return
                if self.path == "/dash1.m4s":
                    self.send_response(200)
                    self.send_header("Content-Length", str(len(outer.dash_seg)))
                    self.end_headers()
                    self.wfile.write(outer.dash_seg)
                    return
                if self.path == "/seg1.ts":
                    self.send_response(200)
                    self.send_header("Content-Length", str(len(outer.hls_seg1)))
                    self.end_headers()
                    self.wfile.write(outer.hls_seg1)
                    return
                if self.path == "/seg2.ts":
                    self.send_response(200)
                    self.send_header("Content-Length", str(len(outer.hls_seg2)))
                    self.end_headers()
                    self.wfile.write(outer.hls_seg2)
                    return
                if self.path == "/bundle.zip":
                    self.send_response(200)
                    self.send_header("Content-Length", str(len(outer.zip_bytes)))
                    self.end_headers()
                    self.wfile.write(outer.zip_bytes)
                    return
                if self.path == "/noranges":
                    self.send_response(200)
                    self.send_header("Content-Length", str(len(outer.data)))
                    self.end_headers()
                    try:
                        self.wfile.write(outer.data)
                    except (BrokenPipeError, ConnectionResetError):
                        pass
                    return
                rng = self.headers.get("Range")
                if rng and rng.startswith("bytes="):
                    a_s, b_s = rng[len("bytes=") :].split("-", 1)
                    start = int(a_s)
                    end = int(b_s) if b_s else len(outer.data) - 1
                    chunk = outer.data[start : end + 1]
                    self.send_response(206)
                    self.send_header("ETag", outer.etag)
                    self.send_header("Content-Range", f"bytes {start}-{end}/{len(outer.data)}")
                    self.send_header("Content-Length", str(len(chunk)))
                    self.end_headers()
                    self.wfile.write(chunk)
                    return
                self.send_response(200)
                self.send_header("ETag", outer.etag)
                self.send_header("Content-Length", str(len(outer.data)))
                self.end_headers()
                self.wfile.write(outer.data)

        self.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.httpd.server_address[1]}"
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def close(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()


class ZdmPolyglotV3Tests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.fake = FakeFileServer()

    def tearDown(self) -> None:
        self.fake.close()
        self.tmp.cleanup()

    def _wait_status(self, m: mgr_mod.DownloadManager, expected: str, item_id: int = 0, timeout: float = 15.0) -> dict:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            views, _, busy = m.snapshot()
            target = next((v for v in views if (item_id == 0 or v["ID"] == item_id)), None)
            if target and target["Status"] == expected and (not busy or expected in ("completed", "failed")):
                return target
            time.sleep(0.02)
        views, _, _ = m.snapshot()
        self.fail(f"expected status {expected}, got {views}")

    def test_curl_importer_and_batch_patterns_and_metalink(self) -> None:
        parsed = importers.parse_curl_command(
            "curl 'https://example.com/archive.zip' -H 'Referer: https://example.com/' -b 'sid=abc' --compressed"
        )
        self.assertEqual(parsed.url, "https://example.com/archive.zip")
        self.assertEqual(parsed.headers["Referer"], "https://example.com/")
        self.assertEqual(parsed.headers["Cookie"], "sid=abc")

        # Windows CMD cURL syntax
        win_parsed = importers.parse_curl_command('curl ^"https://example.com/a.bin^" -H ^"Authorization: Bearer tok^"')
        self.assertEqual(win_parsed.url, "https://example.com/a.bin")
        self.assertEqual(win_parsed.headers["Authorization"], "Bearer tok")

        # Batch patterns
        self.assertEqual(
            importers.expand_url_pattern("https://cdn.test/ep_[01-03].mp4"),
            ["https://cdn.test/ep_01.mp4", "https://cdn.test/ep_02.mp4", "https://cdn.test/ep_03.mp4"],
        )
        self.assertEqual(
            importers.expand_url_pattern("https://cdn.test/p_[1-5:2]_[a-b].bin"),
            [
                "https://cdn.test/p_1_a.bin",
                "https://cdn.test/p_1_b.bin",
                "https://cdn.test/p_3_a.bin",
                "https://cdn.test/p_3_b.bin",
                "https://cdn.test/p_5_a.bin",
                "https://cdn.test/p_5_b.bin",
            ],
        )

        # Metalink XML
        ml = '<metalink><file name="iso.bin"><hash type="sha-256">abcd</hash><url>https://m1/iso.bin</url><url>https://m2/iso.bin</url></file></metalink>'
        entries = importers.parse_metalink_xml(ml)
        self.assertEqual(entries[0]["url"], "https://m1/iso.bin")
        self.assertEqual(entries[0]["mirrors"], ["https://m2/iso.bin"])

    def test_multi_mirror_failover_and_dedup_and_analytics(self) -> None:
        m = mgr_mod.DownloadManager(self.root / "data", self.root / "dl")
        try:
            # Primary mirror fails (503), second mirror succeeds cleanly!
            m.add(
                [f"{self.fake.url}/dead-mirror"],
                "",
                "mirrored.bin",
                hashlib.md5(self.fake.data).hexdigest(),
                4,
                mirrors=[f"{self.fake.url}/file.bin"],
            )
            v = self._wait_status(m, "completed")
            self.assertEqual((Path(v["Folder"]) / v["Name"]).read_bytes(), self.fake.data)
            self.assertEqual(v["ScanStatus"], "clean")

            # Smart deduplication finds it!
            dup = m.find_duplicate(f"{self.fake.url}/dead-mirror")
            self.assertIsNotNone(dup)
            self.assertEqual(dup["status"], "completed")

            # Analytics recorded bytes & file count + CSV export works
            stats = m.get_analytics()
            self.assertEqual(stats["totalFiles"], 1)
            self.assertEqual(stats["totalBytes"], len(self.fake.data))
            csv_text, mime = m.export_history("csv")
            self.assertIn("text/csv", mime)
            self.assertIn("mirrored.bin", csv_text)
        finally:
            m.close()

    def test_rules_engine_move_and_extract_and_plugins(self) -> None:
        m = mgr_mod.DownloadManager(self.root / "data", self.root / "dl")
        try:
            # Built-in plugins loaded and transform GitHub/Dropbox URLs
            self.assertGreaterEqual(len(m.plugins.list_plugins()), 2)
            gh = m.plugins.resolve_url("https://github.com/user/repo/blob/main/file.txt")
            self.assertEqual(gh["url"], "https://raw.githubusercontent.com/user/repo/main/file.txt")
            dbx = m.plugins.resolve_url("https://www.dropbox.com/s/xyz/file.zip?dl=0")
            self.assertIn("dl=1", dbx["url"])

            # Automation rule: move all .zip files to custom subfolder + extract
            custom_dir = self.root / "archives_dest"
            m.add_rule("Move ZIPs", "zip", "", 0, "move", str(custom_dir))
            m.add([f"{self.fake.url}/bundle.zip"], "", "bundle.zip", "", 2, auto_extract=True)
            v = self._wait_status(m, "completed")
            self.assertEqual(Path(v["Folder"]), custom_dir)
            self.assertTrue((custom_dir / "bundle" / "hello.txt").is_file())
            self.assertFalse((self.root / "dl" / "evil.txt").exists())
        finally:
            m.close()

    def test_hls_dash_and_torrent_webseed(self) -> None:
        # Bencode roundtrip & .torrent metadata inspection
        raw_tor = torrent.bencode(
            {
                b"announce": b"http://tracker.example/announce",
                b"url-list": f"{self.fake.url}/file.bin".encode(),
                b"info": {b"name": b"distro.iso", b"length": len(self.fake.data), b"piece length": 262144, b"pieces": b"0" * 20},
            }
        )
        tinfo = torrent.parse_torrent_bytes(raw_tor)
        self.assertEqual(tinfo.name, "distro.iso")
        self.assertEqual(tinfo.total_size, len(self.fake.data))
        self.assertEqual(len(tinfo.webseeds), 1)

        m = mgr_mod.DownloadManager(self.root / "data", self.root / "dl")
        try:
            # HLS .m3u8
            m.add([f"{self.fake.url}/stream.m3u8"], "", "live", "", 4)
            v_hls = self._wait_status(m, "completed")
            self.assertEqual((Path(v_hls["Folder"]) / v_hls["Name"]).read_bytes(), self.fake.hls_seg1 + self.fake.hls_seg2)

            # MPEG-DASH .mpd
            m.clear_completed()
            m.add([f"{self.fake.url}/video.mpd"], "", "dash_clip", "", 4)
            v_dash = self._wait_status(m, "completed")
            self.assertEqual((Path(v_dash["Folder"]) / v_dash["Name"]).read_bytes(), self.fake.dash_seg)

            # Magnet URI with BEP-19 WebSeed downloads natively via ZDM!
            m.clear_completed()
            ws = urllib.parse.quote(f"{self.fake.url}/file.bin", safe="")
            magnet = f"magnet:?xt=urn:btih:{'a' * 40}&dn=webseed.bin&ws={ws}"
            m.add([magnet], "", "", "", 4)
            v_mag = self._wait_status(m, "completed")
            self.assertEqual((Path(v_mag["Folder"]) / v_mag["Name"]).read_bytes(), self.fake.data)
        finally:
            m.close()

    def test_gaming_mode_scheduler_and_pwa_remote(self) -> None:
        self.assertTrue(scheduler.is_in_window("23:00", "06:00", datetime.datetime(2026, 1, 1, 2, 0)))
        m = mgr_mod.DownloadManager(self.root / "data", self.root / "dl")
        lan = srv_mod.LanRemoteManager(m)
        lan.configure(True, "654321")
        try:
            m.set_gaming_mode(True)
            self.assertTrue(m.settings.gaming_mode)
            m.set_gaming_mode(False)
            self.assertFalse(m.settings.gaming_mode)

            # PWA manifest + PIN protection
            conn = http.client.HTTPConnection("127.0.0.1", lan.port, timeout=2)
            conn.request("GET", "/remote/manifest.webmanifest")
            res = conn.getresponse()
            self.assertEqual(res.status, 200)
            self.assertIn("ZDM Remote", res.read().decode())
            conn.close()

            conn = http.client.HTTPConnection("127.0.0.1", lan.port, timeout=2)
            conn.request("POST", "/remote/state", body="{}", headers={"X-Pin": "000000"})
            self.assertEqual(conn.getresponse().status, 403)
            conn.close()

            conn = http.client.HTTPConnection("127.0.0.1", lan.port, timeout=2)
            conn.request("POST", "/remote/state", body="{}", headers={"X-Pin": "654321"})
            self.assertEqual(conn.getresponse().status, 200)
            conn.close()
        finally:
            lan.close()
            m.close()


if __name__ == "__main__":
    unittest.main()
