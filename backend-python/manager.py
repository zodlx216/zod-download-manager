"""SQLite-backed download queue manager v3.0: Deduplication, Safety Shield, Automation Rules, Adaptive Gaming Mode, Plugins, and Analytics."""

from __future__ import annotations

import collections
import csv
import datetime
import io
import json
import os
import secrets
import sqlite3
import subprocess
import sys
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

import adaptive
import engine
import importers
import plugin_loader
import rules as rules_mod
import rust_bridge
import scheduler
import security_scan

MAX_SIMULTANEOUS = 10
MAX_LIMIT_KB = 10_000_000
SAVE_THROTTLE_SEC = 1.0
SPEED_HISTORY_LEN = 60
VALID_POST_ACTIONS = ("none", "open_folder", "extract_zip", "sleep", "shutdown")


@dataclass
class Settings:
    folder: str
    connections: int = 8
    simultaneous: int = 3
    limit_kb: int = 0
    language: str = "en"
    auto_categorize: bool = False
    proxy: str = ""
    post_action: str = "none"
    sched_enabled: bool = False
    sched_start: str = "00:00"
    sched_end: str = "06:00"
    sched_limit_kb: int = 0
    lan_enabled: bool = False
    lan_pin: str = ""
    gaming_mode: bool = False
    gaming_auto: bool = False
    gaming_limit_kb: int = 250
    watched_apps: str = adaptive.DEFAULT_WATCHED_APPS
    safety_scan: bool = True
    virustotal_key: str = ""

    def to_api(self) -> dict[str, Any]:
        return {
            "Folder": self.folder,
            "Connections": self.connections,
            "Simultaneous": self.simultaneous,
            "LimitKB": self.limit_kb,
            "Language": self.language,
            "AutoCategorize": self.auto_categorize,
            "Proxy": self.proxy,
            "PostAction": self.post_action,
            "SchedEnabled": self.sched_enabled,
            "SchedStart": self.sched_start,
            "SchedEnd": self.sched_end,
            "SchedLimitKB": self.sched_limit_kb,
            "LanEnabled": self.lan_enabled,
            "LanPin": self.lan_pin,
            "GamingMode": self.gaming_mode,
            "GamingAuto": self.gaming_auto,
            "GamingLimitKB": self.gaming_limit_kb,
            "WatchedApps": self.watched_apps,
            "SafetyScan": self.safety_scan,
            "VirusTotalKey": self.virustotal_key,
        }


@dataclass
class RuntimeItem:
    id: int
    url: str
    folder: str
    name: str
    sha256: str
    connections: int
    size: int
    etag: str
    modified: str
    status: str
    error: str
    added: str
    bytes_done: int
    headers: dict[str, str] = field(default_factory=dict)
    mirrors: list[str] = field(default_factory=list)
    priority: int = 0
    auto_extract: bool = False
    scan_status: str = "unscanned"
    scan_detail: str = ""
    segments: list[dict[str, int]] = field(default_factory=list)
    received: int = 0
    active: int = 0
    speed: float = 0.0
    last: int = 0
    cancel: Optional[threading.Event] = None
    done: Optional[threading.Event] = None

    def part_path(self) -> Path:
        return Path(self.folder) / f".zdm-{self.id}.part"


def _validate_folder(folder: str) -> None:
    p = Path(folder)
    if not p.is_absolute():
        raise ValueError("the folder must be a full path")
    if p.exists() and not p.is_dir():
        raise ValueError("the selected folder path is an existing file")


def _trigger_system_power(action: str) -> None:
    try:
        if sys.platform == "win32":
            if action == "shutdown":
                subprocess.Popen(["shutdown", "/s", "/t", "30"])
            elif action == "sleep":
                subprocess.Popen(["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"])
        elif sys.platform == "darwin":
            if action == "sleep":
                subprocess.Popen(["pmset", "sleepnow"])
        else:
            if action == "shutdown":
                subprocess.Popen(["systemctl", "poweroff"])
            elif action == "sleep":
                subprocess.Popen(["systemctl", "suspend"])
    except OSError:
        pass


class DownloadManager:
    def __init__(self, data_dir: Path, default_downloads: Path) -> None:
        data_dir.mkdir(parents=True, exist_ok=True)
        self.db_path = data_dir / "zdm.sqlite3"
        self.default_downloads = str(default_downloads)
        self._mu = threading.Lock()
        self._db_lock = threading.Lock()
        self._closed = False
        self._last_seg_save = 0.0
        self._last_gaming_poll = 0.0
        self._sched_active_last: Optional[bool] = None
        self.active_watched_app: str = ""
        self.limiter = engine.Limiter(0)
        self.plugins = plugin_loader.PluginManager()
        self.items: list[RuntimeItem] = []
        self.rules: list[rules_mod.AutomationRule] = []
        self.settings = Settings(folder=self.default_downloads, lan_pin=f"{secrets.randbelow(900000) + 100000}")
        self.speed_history: collections.deque[float] = collections.deque([0.0] * SPEED_HISTORY_LEN, maxlen=SPEED_HISTORY_LEN)
        self.on_lan_settings_changed: Optional[Any] = None

        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        schema_sql = (Path(__file__).resolve().parent / "schema.sql").read_text(encoding="utf-8")
        self._conn.executescript(schema_sql)
        self._migrate_schema()
        self._load_state()
        self._apply_effective_limit()
        with self._mu:
            self._schedule()

    def _migrate_schema(self) -> None:
        with self._db_lock:
            set_cols = {r[1] for r in self._conn.execute("PRAGMA table_info(settings)").fetchall()}
            for col, ddl in [
                ("language", "TEXT NOT NULL DEFAULT 'en'"),
                ("auto_categorize", "INTEGER NOT NULL DEFAULT 0"),
                ("proxy", "TEXT NOT NULL DEFAULT ''"),
                ("post_action", "TEXT NOT NULL DEFAULT 'none'"),
                ("sched_enabled", "INTEGER NOT NULL DEFAULT 0"),
                ("sched_start", "TEXT NOT NULL DEFAULT '00:00'"),
                ("sched_end", "TEXT NOT NULL DEFAULT '06:00'"),
                ("sched_limit_kb", "INTEGER NOT NULL DEFAULT 0"),
                ("lan_enabled", "INTEGER NOT NULL DEFAULT 0"),
                ("lan_pin", "TEXT NOT NULL DEFAULT ''"),
                ("gaming_mode", "INTEGER NOT NULL DEFAULT 0"),
                ("gaming_auto", "INTEGER NOT NULL DEFAULT 0"),
                ("gaming_limit_kb", "INTEGER NOT NULL DEFAULT 250"),
                ("watched_apps", f"TEXT NOT NULL DEFAULT '{adaptive.DEFAULT_WATCHED_APPS}'"),
                ("safety_scan", "INTEGER NOT NULL DEFAULT 1"),
                ("virustotal_key", "TEXT NOT NULL DEFAULT ''"),
            ]:
                if col not in set_cols:
                    self._conn.execute(f"ALTER TABLE settings ADD COLUMN {col} {ddl}")

            dl_cols = {r[1] for r in self._conn.execute("PRAGMA table_info(downloads)").fetchall()}
            for col, ddl in [
                ("headers_json", "TEXT NOT NULL DEFAULT '{}'"),
                ("mirrors_json", "TEXT NOT NULL DEFAULT '[]'"),
                ("priority", "INTEGER NOT NULL DEFAULT 0"),
                ("auto_extract", "INTEGER NOT NULL DEFAULT 0"),
                ("scan_status", "TEXT NOT NULL DEFAULT 'unscanned'"),
                ("scan_detail", "TEXT NOT NULL DEFAULT ''"),
            ]:
                if col not in dl_cols:
                    self._conn.execute(f"ALTER TABLE downloads ADD COLUMN {col} {ddl}")
            self._conn.commit()

    def _load_state(self) -> None:
        with self._db_lock:
            row = self._conn.execute("SELECT * FROM settings WHERE id = 1").fetchone()
            if row:
                folder = str(row["folder"]).strip()
                if not folder or not Path(folder).is_absolute():
                    folder = self.default_downloads
                pin = str(row["lan_pin"] or "").strip() or f"{secrets.randbelow(900000) + 100000}"
                lang = str(row["language"] or "en")
                if lang not in ("en", "ar"):
                    lang = "en"
                post_act = str(row["post_action"] or "none")
                if post_act not in VALID_POST_ACTIONS:
                    post_act = "none"
                self.settings = Settings(
                    folder=folder,
                    connections=max(1, min(int(row["connections"]), rust_bridge.MAX_CONN)),
                    simultaneous=max(1, min(int(row["simultaneous"]), MAX_SIMULTANEOUS)),
                    limit_kb=max(0, min(int(row["limit_kb"]), MAX_LIMIT_KB)),
                    language=lang,
                    auto_categorize=bool(row["auto_categorize"]),
                    proxy=str(row["proxy"] or "").strip(),
                    post_action=post_act,
                    sched_enabled=bool(row["sched_enabled"]),
                    sched_start=scheduler.normalize_hhmm(str(row["sched_start"] or "00:00"), "00:00"),
                    sched_end=scheduler.normalize_hhmm(str(row["sched_end"] or "06:00"), "06:00"),
                    sched_limit_kb=max(0, min(int(row["sched_limit_kb"] or 0), MAX_LIMIT_KB)),
                    lan_enabled=bool(row["lan_enabled"]),
                    lan_pin=pin,
                    gaming_mode=bool(row["gaming_mode"]),
                    gaming_auto=bool(row["gaming_auto"]),
                    gaming_limit_kb=max(10, min(int(row["gaming_limit_kb"] or 250), MAX_LIMIT_KB)),
                    watched_apps=str(row["watched_apps"] or adaptive.DEFAULT_WATCHED_APPS),
                    safety_scan=bool(row["safety_scan"]),
                    virustotal_key=str(row["virustotal_key"] or "").strip(),
                )
            else:
                self._conn.execute(
                    """INSERT INTO settings
                       (id, folder, connections, simultaneous, limit_kb, language, auto_categorize,
                        proxy, post_action, sched_enabled, sched_start, sched_end, sched_limit_kb,
                        lan_enabled, lan_pin, gaming_mode, gaming_auto, gaming_limit_kb, watched_apps,
                        safety_scan, virustotal_key)
                       VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        self.settings.folder,
                        self.settings.connections,
                        self.settings.simultaneous,
                        self.settings.limit_kb,
                        self.settings.language,
                        int(self.settings.auto_categorize),
                        self.settings.proxy,
                        self.settings.post_action,
                        int(self.settings.sched_enabled),
                        self.settings.sched_start,
                        self.settings.sched_end,
                        self.settings.sched_limit_kb,
                        int(self.settings.lan_enabled),
                        self.settings.lan_pin,
                        int(self.settings.gaming_mode),
                        int(self.settings.gaming_auto),
                        self.settings.gaming_limit_kb,
                        self.settings.watched_apps,
                        int(self.settings.safety_scan),
                        self.settings.virustotal_key,
                    ),
                )
                self._conn.commit()

            for rr in self._conn.execute("SELECT * FROM rules ORDER BY id ASC").fetchall():
                self.rules.append(
                    rules_mod.AutomationRule(
                        id=int(rr["id"]),
                        name=str(rr["name"]),
                        enabled=bool(rr["enabled"]),
                        match_ext=str(rr["match_ext"]),
                        match_domain=str(rr["match_domain"]),
                        min_size_mb=int(rr["min_size_mb"]),
                        action=str(rr["action"]),
                        action_value=str(rr["action_value"]),
                    )
                )

            rows = self._conn.execute("SELECT * FROM downloads ORDER BY priority DESC, id ASC").fetchall()
            for r in rows:
                status = str(r["status"])
                if status == "downloading":
                    status = "paused"
                    self._conn.execute("UPDATE downloads SET status = 'paused' WHERE id = ?", (r["id"],))
                seg_rows = self._conn.execute(
                    "SELECT seg_index, start_byte, end_byte, done_bytes FROM segments WHERE download_id = ? ORDER BY seg_index ASC",
                    (r["id"],),
                ).fetchall()
                segs = [
                    {"start": int(sr["start_byte"]), "end": int(sr["end_byte"]), "done": max(0, int(sr["done_bytes"]))}
                    for sr in seg_rows
                ]
                received = sum(s["done"] for s in segs) if segs else max(0, int(r["bytes_done"]))
                try:
                    hdrs = json.loads(str(r["headers_json"] or "{}"))
                    if not isinstance(hdrs, dict):
                        hdrs = {}
                except Exception:
                    hdrs = {}
                try:
                    mirrors = json.loads(str(r["mirrors_json"] or "[]"))
                    if not isinstance(mirrors, list):
                        mirrors = []
                except Exception:
                    mirrors = []
                self.items.append(
                    RuntimeItem(
                        id=int(r["id"]),
                        url=str(r["url"]),
                        folder=str(r["folder"]),
                        name=str(r["name"]),
                        sha256=str(r["sha256"]),
                        connections=int(r["connections"]),
                        size=int(r["size"]),
                        etag=str(r["etag"]),
                        modified=str(r["modified"]),
                        status=status,
                        error=str(r["error"]),
                        added=str(r["added_at"]),
                        bytes_done=int(r["bytes_done"]),
                        headers={str(k): str(v) for k, v in hdrs.items()},
                        mirrors=[str(m) for m in mirrors if m],
                        priority=int(r["priority"] or 0),
                        auto_extract=bool(r["auto_extract"]),
                        scan_status=str(r["scan_status"] or "unscanned"),
                        scan_detail=str(r["scan_detail"] or ""),
                        segments=segs,
                        received=received,
                        last=received,
                    )
                )
            self._conn.commit()

    def _apply_effective_limit(self) -> None:
        s = self.settings
        if s.gaming_mode or (s.gaming_auto and bool(self.active_watched_app)):
            eff_kb = s.gaming_limit_kb
        elif s.sched_enabled and scheduler.is_in_window(s.sched_start, s.sched_end):
            eff_kb = s.sched_limit_kb if s.sched_limit_kb > 0 else s.limit_kb
        else:
            eff_kb = s.limit_kb
        self.limiter.set(eff_kb * 1024)

    def _record_analytics(self, bytes_added: int = 0, files_done: int = 0, speed_bps: float = 0.0) -> None:
        day = datetime.date.today().isoformat()
        with self._db_lock:
            self._conn.execute(
                """INSERT INTO analytics_daily (day, bytes_total, files_done, peak_speed)
                   VALUES (?, ?, ?, ?)
                   ON CONFLICT(day) DO UPDATE SET
                     bytes_total = bytes_total + excluded.bytes_total,
                     files_done  = files_done + excluded.files_done,
                     peak_speed  = MAX(peak_speed, excluded.peak_speed)""",
                (day, max(0, int(bytes_added)), max(0, int(files_done)), max(0.0, float(speed_bps))),
            )
            self._conn.commit()

    def get_analytics(self) -> dict[str, Any]:
        with self._db_lock:
            rows = self._conn.execute(
                "SELECT day, bytes_total, files_done, peak_speed FROM analytics_daily ORDER BY day DESC LIMIT 30"
            ).fetchall()
            totals = self._conn.execute(
                "SELECT COALESCE(SUM(bytes_total),0), COALESCE(SUM(files_done),0), COALESCE(MAX(peak_speed),0) FROM analytics_daily"
            ).fetchone()
        return {
            "totalBytes": int(totals[0]),
            "totalFiles": int(totals[1]),
            "peakSpeed": float(totals[2]),
            "daily": [
                {"day": r["day"], "bytes": int(r["bytes_total"]), "files": int(r["files_done"]), "peakSpeed": float(r["peak_speed"])}
                for r in reversed(rows)
            ],
        }

    def export_history(self, fmt: str = "json") -> tuple[str, str]:
        views, _, _ = self.snapshot()
        if fmt == "csv":
            buf = io.StringIO()
            w = csv.writer(buf)
            w.writerow(["ID", "Name", "Status", "Size", "Done", "Folder", "URL", "Added", "ScanStatus"])
            for v in views:
                w.writerow([v["ID"], v["Name"], v["Status"], v["Size"], v["Done"], v["Folder"], v["URL"], v["Added"], v["ScanStatus"]])
            return buf.getvalue(), "text/csv; charset=utf-8"
        return json.dumps(views, indent=2), "application/json; charset=utf-8"

    def find_duplicate(self, url: str) -> Optional[dict[str, Any]]:
        norm = importers.normalize_url_for_dedup(url)
        with self._mu:
            for it in self.items:
                if importers.normalize_url_for_dedup(it.url) == norm:
                    return {
                        "id": it.id,
                        "name": it.name or it.url,
                        "status": it.status,
                        "folder": it.folder,
                        "size": it.size,
                    }
        return None

    def add_rule(
        self, name: str, match_ext: str, match_domain: str, min_size_mb: int, action: str, action_value: str
    ) -> dict[str, Any]:
        name = name.strip() or "Rule"
        if action not in ("move", "extract_and_delete", "boost_priority", "defer_paused", "webhook"):
            raise ValueError("invalid rule action")
        with self._mu:
            with self._db_lock:
                cur = self._conn.execute(
                    """INSERT INTO rules (name, enabled, match_ext, match_domain, min_size_mb, action, action_value)
                       VALUES (?, 1, ?, ?, ?, ?, ?)""",
                    (name, match_ext.strip(), match_domain.strip(), max(0, int(min_size_mb)), action, action_value.strip()),
                )
                rid = int(cur.lastrowid)
                self._conn.commit()
            rule = rules_mod.AutomationRule(
                id=rid,
                name=name,
                enabled=True,
                match_ext=match_ext.strip(),
                match_domain=match_domain.strip(),
                min_size_mb=max(0, int(min_size_mb)),
                action=action,
                action_value=action_value.strip(),
            )
            self.rules.append(rule)
            return rule.to_api()

    def delete_rule(self, rule_id: int) -> None:
        with self._mu:
            self.rules = [r for r in self.rules if r.id != rule_id]
            with self._db_lock:
                self._conn.execute("DELETE FROM rules WHERE id = ?", (rule_id,))
                self._conn.commit()

    def list_rules(self) -> list[dict[str, Any]]:
        with self._mu:
            return [r.to_api() for r in self.rules]

    def _save_item_db(self, it: RuntimeItem, include_segments: bool = True) -> None:
        with self._db_lock:
            self._conn.execute(
                """UPDATE downloads
                   SET url=?, folder=?, name=?, size=?, etag=?, modified=?, status=?, error=?,
                       bytes_done=?, priority=?, auto_extract=?, scan_status=?, scan_detail=?
                   WHERE id=?""",
                (
                    it.url,
                    it.folder,
                    it.name,
                    it.size,
                    it.etag,
                    it.modified,
                    it.status,
                    it.error,
                    it.bytes_done,
                    it.priority,
                    int(it.auto_extract),
                    it.scan_status,
                    it.scan_detail,
                    it.id,
                ),
            )
            if include_segments:
                self._conn.execute("DELETE FROM segments WHERE download_id=?", (it.id,))
                if it.segments:
                    self._conn.executemany(
                        "INSERT INTO segments (download_id, seg_index, start_byte, end_byte, done_bytes) VALUES (?, ?, ?, ?, ?)",
                        [(it.id, i, s["start"], s["end"], s["done"]) for i, s in enumerate(it.segments)],
                    )
            self._conn.commit()

    def _update_segment_db(self, item_id: int, seg_idx: int, done_bytes: int) -> None:
        with self._db_lock:
            self._conn.execute(
                "UPDATE segments SET done_bytes=? WHERE download_id=? AND seg_index=?",
                (done_bytes, item_id, seg_idx),
            )
            self._conn.commit()

    def _find(self, item_id: int) -> Optional[RuntimeItem]:
        for it in self.items:
            if it.id == item_id:
                return it
        return None

    def _schedule(self) -> None:
        if self.settings.sched_enabled and not scheduler.is_in_window(
            self.settings.sched_start, self.settings.sched_end
        ):
            return
        running = sum(1 for it in self.items if it.done is not None)
        candidates = sorted(
            (it for it in self.items if it.status == "queued" and it.done is None),
            key=lambda x: (-x.priority, x.id),
        )
        for it in candidates:
            if self._closed or running >= self.settings.simultaneous:
                return
            cancel = threading.Event()
            done = threading.Event()
            it.cancel = cancel
            it.done = done
            it.status = "downloading"
            it.error = ""
            it.last = it.received
            running += 1
            t = threading.Thread(target=self._run, args=(it, cancel, done), daemon=True)
            t.start()

    def _run(self, it: RuntimeItem, cancel: threading.Event, done: threading.Event) -> None:
        with self._mu:
            segs_copy = [dict(s) for s in it.segments]
            job = engine.DownloadJob(
                url=it.url,
                folder=Path(it.folder),
                name=it.name,
                sha256=it.sha256,
                connections=it.connections,
                part_path=it.part_path(),
                size=it.size,
                etag=it.etag,
                modified=it.modified,
                segments=segs_copy,
                headers=dict(it.headers),
                mirrors=list(it.mirrors),
                proxy=self.settings.proxy,
                auto_categorize=self.settings.auto_categorize,
                limiter=self.limiter,
            )

        def on_started(j: engine.DownloadJob) -> None:
            with self._mu:
                it.name = j.name
                it.size = j.size
                it.etag = j.etag
                it.modified = j.modified
                it.segments = [dict(s) for s in j.segments]
                it.received = sum(s["done"] for s in it.segments)
                it.last = it.received
                snap = RuntimeItem(**{**it.__dict__, "segments": [dict(s) for s in it.segments]})
            self._save_item_db(snap, include_segments=True)

        def on_progress(delta: int) -> None:
            with self._mu:
                if delta < 0:
                    it.received = 0
                else:
                    it.received += delta

        def on_active(delta: int) -> None:
            with self._mu:
                it.active = max(0, it.active + delta)

        def on_save_segment(idx: int, n: int) -> None:
            persist = False
            with self._mu:
                if 0 <= idx < len(it.segments):
                    it.segments[idx]["done"] = n
                now = time.monotonic()
                if now - self._last_seg_save >= SAVE_THROTTLE_SEC:
                    self._last_seg_save = now
                    persist = True
            if persist:
                self._update_segment_db(it.id, idx, n)

        def on_segments_changed(new_segs: list[dict[str, int]]) -> None:
            with self._mu:
                it.segments = [dict(s) for s in new_segs]
                snap = RuntimeItem(**{**it.__dict__, "segments": [dict(s) for s in it.segments]})
            self._save_item_db(snap, include_segments=True)

        job.on_started = on_started
        job.on_progress = on_progress
        job.on_active = on_active
        job.on_save_segment = on_save_segment
        job.on_segments_changed = on_segments_changed

        err: Optional[Exception] = None
        published_name = ""
        final_folder = Path(it.folder)
        try:
            published_name, final_folder = engine.download(job, cancel)
        except Exception as exc:
            err = exc

        final_file_path: Optional[Path] = None
        scan_res = security_scan.ScanResult(status="unscanned", detail="")
        final_size = 0

        if err is None:
            final_file_path = final_folder / published_name
            if final_file_path.is_file():
                final_size = final_file_path.stat().st_size
            with self._mu:
                should_extract = it.auto_extract or self.settings.post_action == "extract_zip"
                do_scan = self.settings.safety_scan
                vt_key = self.settings.virustotal_key
                active_rules = list(self.rules)

            # 1) Safety Shield scan BEFORE completing
            if do_scan and final_file_path.is_file():
                scan_res = security_scan.scan_file(final_file_path, enabled=True, virustotal_key=vt_key)

            # 2) Post-download automation rules (move / extract_and_delete / webhook)
            if final_file_path.is_file() and active_rules:
                final_file_path = rules_mod.apply_post_rules(active_rules, it.url, final_file_path, final_size)
                final_folder = final_file_path.parent
                published_name = final_file_path.name

            # 3) Explicit per-item or global zip extraction
            if should_extract and final_file_path.is_file() and final_file_path.suffix.lower() == ".zip":
                try:
                    rust_bridge.extract_zip_safely(final_file_path)
                except Exception:
                    pass

            # 4) Record daily analytics
            self._record_analytics(bytes_added=final_size, files_done=1)

        run_post_action = "none"

        with self._mu:
            if err is None:
                it.status = "completed"
                it.name = published_name
                it.folder = str(final_folder)
                it.segments = []
                it.scan_status = scan_res.status
                it.scan_detail = scan_res.detail
                if final_size > 0 or (final_file_path and final_file_path.is_file()):
                    it.size = final_size
                    it.received = final_size
            elif isinstance(err, engine.CancelledError) or cancel.is_set():
                if it.status == "downloading":
                    it.status = "paused"
            else:
                it.status = "failed"
                it.error = str(err)
                if isinstance(err, engine.HashMismatchError):
                    it.segments = []
                    it.received = 0
                    it.last = 0
            it.bytes_done = it.received
            it.speed = 0.0
            it.active = 0
            it.cancel = None
            it.done = None
            snap = RuntimeItem(**{**it.__dict__, "segments": [dict(s) for s in it.segments]})
            done.set()
            self._schedule()
            still_busy = any(x.done is not None or x.status == "queued" for x in self.items)
            if err is None and not still_busy and self.settings.post_action in ("sleep", "shutdown"):
                run_post_action = self.settings.post_action

        self._save_item_db(snap, include_segments=True)

        if run_post_action in ("sleep", "shutdown"):
            _trigger_system_power(run_post_action)

    def add(
        self,
        links: list[str],
        folder: str,
        name: str,
        sha: str,
        connections: int,
        headers: Optional[dict[str, str]] = None,
        mirrors: Optional[list[str]] = None,
        priority: int = 0,
        auto_extract: bool = False,
    ) -> None:
        expanded: list[str] = []
        for raw_link in links:
            raw_link = raw_link.strip()
            if not raw_link:
                continue
            for item_url in importers.expand_url_pattern(raw_link):
                expanded.append(item_url)
        if not expanded:
            raise ValueError("enter at least one link")

        resolved_entries: list[dict[str, Any]] = []
        for link in expanded:
            resolved = self.plugins.resolve_url(link)
            final_url = str(resolved.get("url") or link).strip()
            engine.check_url(final_url)
            entry_headers = dict(headers or {})
            entry_headers.update(resolved.get("headers") or {})
            entry_mirrors = list(mirrors or []) + list(resolved.get("mirrors") or [])
            resolved_entries.append(
                {
                    "url": final_url,
                    "name": str(resolved.get("name") or ""),
                    "headers": entry_headers,
                    "mirrors": [m for m in entry_mirrors if isinstance(m, str) and m.strip()],
                }
            )

        sha = sha.strip()
        name = name.strip()
        if len(resolved_entries) > 1:
            name, sha = "", ""
        if sha:
            algo, digest = rust_bridge.parse_checksum(sha)
            sha = f"{algo}:{digest}" if algo != "sha256" else digest

        with self._mu:
            target_folder = folder.strip() or self.settings.folder
            _validate_folder(target_folder)
            if connections < 1 or connections > rust_bridge.MAX_CONN:
                connections = self.settings.connections
            added_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")

            with self._db_lock:
                for entry in resolved_entries:
                    item_name = name or entry["name"]
                    item_prio = int(priority)
                    item_status = "queued"
                    # Apply pre-download automation rules (boost_priority / defer_paused)
                    for rule in self.rules:
                        if rules_mod.rule_matches(rule, entry["url"], item_name or entry["url"], -1):
                            if rule.action == "boost_priority":
                                item_prio += 2
                            elif rule.action == "defer_paused":
                                item_status = "paused"

                    clean_headers = {
                        str(k).strip(): str(v).strip()
                        for k, v in entry["headers"].items()
                        if str(k).strip() and str(v).strip()
                    }
                    cur = self._conn.execute(
                        """INSERT INTO downloads
                           (url, folder, name, sha256, connections, size, status, added_at,
                            headers_json, mirrors_json, priority, auto_extract)
                           VALUES (?, ?, ?, ?, ?, -1, ?, ?, ?, ?, ?, ?)""",
                        (
                            entry["url"],
                            target_folder,
                            item_name,
                            sha,
                            connections,
                            item_status,
                            added_str,
                            json.dumps(clean_headers),
                            json.dumps(entry["mirrors"]),
                            item_prio,
                            int(auto_extract),
                        ),
                    )
                    new_id = int(cur.lastrowid)
                    self.items.append(
                        RuntimeItem(
                            id=new_id,
                            url=entry["url"],
                            folder=target_folder,
                            name=item_name,
                            sha256=sha,
                            connections=connections,
                            size=-1,
                            etag="",
                            modified="",
                            status=item_status,
                            error="",
                            added=added_str,
                            bytes_done=0,
                            headers=clean_headers,
                            mirrors=entry["mirrors"],
                            priority=item_prio,
                            auto_extract=bool(auto_extract),
                        )
                    )
                self._conn.commit()
            self._schedule()

    def refresh_link(self, item_id: int, new_url: str) -> None:
        new_url = new_url.strip()
        engine.check_url(new_url)
        snap: Optional[RuntimeItem] = None
        with self._mu:
            it = self._find(item_id)
            if not it:
                raise ValueError("download not found")
            if it.done is not None or it.status == "downloading":
                raise ValueError("pause the download before refreshing its link")
            if it.status == "completed":
                raise ValueError("download is already completed")
            it.url = new_url
            it.status = "queued"
            it.error = ""
            snap = RuntimeItem(**{**it.__dict__, "segments": [dict(s) for s in it.segments]})
            self._schedule()
        if snap:
            self._save_item_db(snap, include_segments=False)

    def set_priority(self, item_id: int, move: str) -> None:
        snap: Optional[RuntimeItem] = None
        with self._mu:
            it = self._find(item_id)
            if not it:
                return
            if move == "top":
                max_p = max((x.priority for x in self.items), default=0)
                it.priority = max_p + 1
            elif move == "up":
                it.priority += 1
            elif move == "down":
                it.priority -= 1
            snap = RuntimeItem(**{**it.__dict__, "segments": [dict(s) for s in it.segments]})
            self._schedule()
        if snap:
            self._save_item_db(snap, include_segments=False)

    def set_gaming_mode(self, enabled: bool) -> None:
        with self._mu:
            self.settings.gaming_mode = bool(enabled)
            self._apply_effective_limit()
            with self._db_lock:
                self._conn.execute("UPDATE settings SET gaming_mode=? WHERE id=1", (int(self.settings.gaming_mode),))
                self._conn.commit()

    def pause(self, item_id: int) -> None:
        snap: Optional[RuntimeItem] = None
        with self._mu:
            it = self._find(item_id)
            if it and it.status in ("queued", "downloading"):
                it.status = "paused"
                if it.cancel:
                    it.cancel.set()
                snap = RuntimeItem(**{**it.__dict__, "segments": [dict(s) for s in it.segments]})
        if snap:
            self._save_item_db(snap, include_segments=False)

    def resume(self, item_id: int) -> None:
        snap: Optional[RuntimeItem] = None
        with self._mu:
            it = self._find(item_id)
            if it and it.status in ("paused", "failed"):
                it.status = "queued"
                it.error = ""
                snap = RuntimeItem(**{**it.__dict__, "segments": [dict(s) for s in it.segments]})
                self._schedule()
        if snap:
            self._save_item_db(snap, include_segments=False)

    def remove(self, item_id: int, delete_file: bool = False) -> None:
        self.pause(item_id)
        with self._mu:
            it = self._find(item_id)
            done = it.done if it else None
        if not it:
            return
        if done:
            done.wait()
        with self._mu:
            if self._find(item_id) is not it:
                return
            if it.done is not None:
                raise RuntimeError("the download was restarted; try again")
            if it.status != "completed":
                try:
                    it.part_path().unlink()
                except OSError:
                    pass
            elif delete_file and it.name:
                target = Path(it.folder) / it.name
                try:
                    target.unlink()
                except FileNotFoundError:
                    pass
            self.items = [x for x in self.items if x is not it]
            with self._db_lock:
                self._conn.execute("DELETE FROM downloads WHERE id = ?", (it.id,))
                self._conn.commit()
            self._schedule()

    def clear_completed(self) -> int:
        with self._mu:
            removed_ids = [x.id for x in self.items if x.status == "completed"]
            if not removed_ids:
                return 0
            self.items = [x for x in self.items if x.status != "completed"]
            with self._db_lock:
                self._conn.execute("DELETE FROM downloads WHERE status = 'completed'")
                self._conn.commit()
            return len(removed_ids)

    def configure(
        self,
        folder: str,
        connections: int,
        simultaneous: int,
        limit_kb: int,
        language: Optional[str] = None,
        auto_categorize: Optional[bool] = None,
        proxy: Optional[str] = None,
        post_action: Optional[str] = None,
        sched_enabled: Optional[bool] = None,
        sched_start: Optional[str] = None,
        sched_end: Optional[str] = None,
        sched_limit_kb: Optional[int] = None,
        lan_enabled: Optional[bool] = None,
        lan_pin: Optional[str] = None,
        gaming_mode: Optional[bool] = None,
        gaming_auto: Optional[bool] = None,
        gaming_limit_kb: Optional[int] = None,
        watched_apps: Optional[str] = None,
        safety_scan: Optional[bool] = None,
        virustotal_key: Optional[str] = None,
    ) -> None:
        folder = folder.strip()
        _validate_folder(folder)
        connections = max(1, min(int(connections), rust_bridge.MAX_CONN))
        simultaneous = max(1, min(int(simultaneous), MAX_SIMULTANEOUS))
        limit_kb = max(0, min(int(limit_kb), MAX_LIMIT_KB))

        clean_proxy = (self.settings.proxy if proxy is None else proxy).strip()
        if clean_proxy and not clean_proxy.startswith(("http://", "https://", "socks5://", "socks5h://")):
            raise ValueError("proxy must start with http://, https://, or socks5://")

        with self._mu:
            cur = self.settings
            lang = cur.language if language is None else (language if language in ("en", "ar") else "en")
            post_act = cur.post_action if post_action is None else (post_action if post_action in VALID_POST_ACTIONS else "none")
            pin = cur.lan_pin if lan_pin is None else (lan_pin.strip() or cur.lan_pin)
            self.settings = Settings(
                folder=folder,
                connections=connections,
                simultaneous=simultaneous,
                limit_kb=limit_kb,
                language=lang,
                auto_categorize=cur.auto_categorize if auto_categorize is None else bool(auto_categorize),
                proxy=clean_proxy,
                post_action=post_act,
                sched_enabled=cur.sched_enabled if sched_enabled is None else bool(sched_enabled),
                sched_start=scheduler.normalize_hhmm(cur.sched_start if sched_start is None else sched_start, "00:00"),
                sched_end=scheduler.normalize_hhmm(cur.sched_end if sched_end is None else sched_end, "06:00"),
                sched_limit_kb=max(0, min(int(cur.sched_limit_kb if sched_limit_kb is None else sched_limit_kb), MAX_LIMIT_KB)),
                lan_enabled=cur.lan_enabled if lan_enabled is None else bool(lan_enabled),
                lan_pin=pin,
                gaming_mode=cur.gaming_mode if gaming_mode is None else bool(gaming_mode),
                gaming_auto=cur.gaming_auto if gaming_auto is None else bool(gaming_auto),
                gaming_limit_kb=max(10, min(int(cur.gaming_limit_kb if gaming_limit_kb is None else gaming_limit_kb), MAX_LIMIT_KB)),
                watched_apps=cur.watched_apps if watched_apps is None else watched_apps.strip(),
                safety_scan=cur.safety_scan if safety_scan is None else bool(safety_scan),
                virustotal_key=cur.virustotal_key if virustotal_key is None else virustotal_key.strip(),
            )
            self._apply_effective_limit()
            with self._db_lock:
                self._conn.execute(
                    """UPDATE settings
                       SET folder=?, connections=?, simultaneous=?, limit_kb=?, language=?, auto_categorize=?,
                           proxy=?, post_action=?, sched_enabled=?, sched_start=?, sched_end=?, sched_limit_kb=?,
                           lan_enabled=?, lan_pin=?, gaming_mode=?, gaming_auto=?, gaming_limit_kb=?,
                           watched_apps=?, safety_scan=?, virustotal_key=?
                       WHERE id=1""",
                    (
                        self.settings.folder,
                        self.settings.connections,
                        self.settings.simultaneous,
                        self.settings.limit_kb,
                        self.settings.language,
                        int(self.settings.auto_categorize),
                        self.settings.proxy,
                        self.settings.post_action,
                        int(self.settings.sched_enabled),
                        self.settings.sched_start,
                        self.settings.sched_end,
                        self.settings.sched_limit_kb,
                        int(self.settings.lan_enabled),
                        self.settings.lan_pin,
                        int(self.settings.gaming_mode),
                        int(self.settings.gaming_auto),
                        self.settings.gaming_limit_kb,
                        self.settings.watched_apps,
                        int(self.settings.safety_scan),
                        self.settings.virustotal_key,
                    ),
                )
                self._conn.commit()
            self._schedule()
            cb = self.on_lan_settings_changed
            lan_cfg = (self.settings.lan_enabled, self.settings.lan_pin)
        if cb:
            cb(*lan_cfg)

    def tick(self, interval_sec: float) -> None:
        peak_now = 0.0
        with self._mu:
            total_speed = 0.0
            for it in self.items:
                now = it.received
                if it.status != "downloading":
                    it.speed = 0.0
                else:
                    instant = max(0, now - it.last) / interval_sec
                    it.speed = 0.6 * it.speed + 0.4 * instant
                    total_speed += it.speed
                it.last = now
            self.speed_history.append(round(total_speed, 1))
            peak_now = total_speed

            if self.settings.sched_enabled:
                in_win = scheduler.is_in_window(self.settings.sched_start, self.settings.sched_end)
                if self._sched_active_last is None or in_win != self._sched_active_last:
                    self._sched_active_last = in_win
                    self._apply_effective_limit()
                    if in_win:
                        self._schedule()
                    else:
                        for it in self.items:
                            if it.status == "downloading" and it.cancel:
                                it.status = "queued"
                                it.cancel.set()
            else:
                self._sched_active_last = None

            # Poll watched apps every 5s when Smart Gaming/Call auto-detect is enabled
            do_poll = self.settings.gaming_auto and (time.monotonic() - self._last_gaming_poll >= 5.0)
            watched = self.settings.watched_apps
            if do_poll:
                self._last_gaming_poll = time.monotonic()

        if do_poll:
            detected = adaptive.detect_active_watched_app(watched)
            with self._mu:
                if detected != self.active_watched_app:
                    self.active_watched_app = detected
                    self._apply_effective_limit()

        if peak_now > 1024:
            self._record_analytics(speed_bps=peak_now)

    def snapshot(self) -> tuple[list[dict[str, Any]], dict[str, Any], bool]:
        with self._mu:
            views = [
                {
                    "ID": it.id,
                    "URL": it.url,
                    "Folder": it.folder,
                    "Name": it.name,
                    "Status": it.status,
                    "Error": it.error,
                    "Added": it.added,
                    "Size": it.size,
                    "Done": it.received,
                    "Speed": it.speed,
                    "Connections": it.active,
                    "Priority": it.priority,
                    "Mirrors": len(it.mirrors),
                    "ScanStatus": it.scan_status,
                    "ScanDetail": it.scan_detail,
                    "Curl": importers.export_as_curl(it.url, it.headers, it.name),
                    "Segments": [
                        {"start": s["start"], "end": s["end"], "done": s["done"]}
                        for s in it.segments
                    ],
                }
                for it in sorted(self.items, key=lambda x: (-x.priority, x.id))
            ]
            busy = any(it.done is not None or it.status == "queued" for it in self.items)
            return views, self.settings.to_api(), busy

    def speed_series(self) -> list[float]:
        with self._mu:
            return list(self.speed_history)

    def close(self) -> None:
        waiting: list[threading.Event] = []
        with self._mu:
            self._closed = True
            for it in self.items:
                if it.done is not None:
                    if it.status == "downloading":
                        it.status = "queued"
                    if it.cancel:
                        it.cancel.set()
                    waiting.append(it.done)
        for ev in waiting:
            ev.wait()
        with self._mu:
            snaps = [
                RuntimeItem(**{**it.__dict__, "segments": [dict(s) for s in it.segments]})
                for it in self.items
            ]
        for s in snaps:
            self._save_item_db(s, include_segments=True)
        with self._db_lock:
            self._conn.close()
