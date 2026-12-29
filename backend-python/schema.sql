-- ZOD Download Manager 3.0 (Polyglot Ultimate Edition) — SQLite Relational Schema

PRAGMA foreign_keys = ON;
PRAGMA journal_mode = WAL;

CREATE TABLE IF NOT EXISTS settings (
    id              INTEGER PRIMARY KEY CHECK (id = 1),
    folder          TEXT    NOT NULL,
    connections     INTEGER NOT NULL DEFAULT 8 CHECK (connections BETWEEN 1 AND 32),
    simultaneous    INTEGER NOT NULL DEFAULT 3 CHECK (simultaneous BETWEEN 1 AND 10),
    limit_kb        INTEGER NOT NULL DEFAULT 0 CHECK (limit_kb >= 0),
    language        TEXT    NOT NULL DEFAULT 'en',
    auto_categorize INTEGER NOT NULL DEFAULT 0,
    proxy           TEXT    NOT NULL DEFAULT '',
    post_action     TEXT    NOT NULL DEFAULT 'none',
    sched_enabled   INTEGER NOT NULL DEFAULT 0,
    sched_start     TEXT    NOT NULL DEFAULT '00:00',
    sched_end       TEXT    NOT NULL DEFAULT '06:00',
    sched_limit_kb  INTEGER NOT NULL DEFAULT 0,
    lan_enabled     INTEGER NOT NULL DEFAULT 0,
    lan_pin         TEXT    NOT NULL DEFAULT '',
    gaming_mode     INTEGER NOT NULL DEFAULT 0,
    gaming_auto     INTEGER NOT NULL DEFAULT 0,
    gaming_limit_kb INTEGER NOT NULL DEFAULT 250,
    watched_apps    TEXT    NOT NULL DEFAULT 'zoom,teams,discord,obs,obs64,cs2,valorant,steam,dota2,fortnite',
    safety_scan     INTEGER NOT NULL DEFAULT 1,
    virustotal_key  TEXT    NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS downloads (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    url           TEXT    NOT NULL,
    folder        TEXT    NOT NULL,
    name          TEXT    NOT NULL DEFAULT '',
    sha256        TEXT    NOT NULL DEFAULT '',
    connections   INTEGER NOT NULL DEFAULT 8,
    size          INTEGER NOT NULL DEFAULT -1,
    etag          TEXT    NOT NULL DEFAULT '',
    modified      TEXT    NOT NULL DEFAULT '',
    status        TEXT    NOT NULL DEFAULT 'queued'
                  CHECK (status IN ('queued', 'downloading', 'paused', 'completed', 'failed')),
    error         TEXT    NOT NULL DEFAULT '',
    added_at      TEXT    NOT NULL,
    bytes_done    INTEGER NOT NULL DEFAULT 0,
    headers_json  TEXT    NOT NULL DEFAULT '{}',
    mirrors_json  TEXT    NOT NULL DEFAULT '[]',
    priority      INTEGER NOT NULL DEFAULT 0,
    auto_extract  INTEGER NOT NULL DEFAULT 0,
    scan_status   TEXT    NOT NULL DEFAULT 'unscanned',
    scan_detail   TEXT    NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS segments (
    download_id   INTEGER NOT NULL,
    seg_index     INTEGER NOT NULL,
    start_byte    INTEGER NOT NULL,
    end_byte      INTEGER NOT NULL,
    done_bytes    INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (download_id, seg_index),
    FOREIGN KEY (download_id) REFERENCES downloads(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS rules (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    name          TEXT    NOT NULL,
    enabled       INTEGER NOT NULL DEFAULT 1,
    match_ext     TEXT    NOT NULL DEFAULT '',
    match_domain  TEXT    NOT NULL DEFAULT '',
    min_size_mb   INTEGER NOT NULL DEFAULT 0,
    action        TEXT    NOT NULL DEFAULT 'move',
    action_value  TEXT    NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS analytics_daily (
    day           TEXT    PRIMARY KEY,
    bytes_total   INTEGER NOT NULL DEFAULT 0,
    files_done    INTEGER NOT NULL DEFAULT 0,
    peak_speed    REAL    NOT NULL DEFAULT 0.0
);

CREATE INDEX IF NOT EXISTS idx_downloads_status ON downloads(status);
CREATE INDEX IF NOT EXISTS idx_downloads_priority ON downloads(priority DESC, id ASC);
