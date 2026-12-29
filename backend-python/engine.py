"""HTTP/HTTPS/FTP/HLS/DASH/Magnet multi-segment download engine with dynamic splitting, multi-mirror failover, SOCKS5/HTTP proxy, and multi-hash checks."""

from __future__ import annotations

import base64
import email.utils
import http.client
import os
import shutil
import ssl
import threading
import time
import urllib.parse
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional

import media
import protocols
import rust_bridge
import torrent

CHECKPOINT_BYTES = 1024 * 1024
MAX_REDIRECTS = 10
RETRIES = 5
BACKOFF_SEC = 1.0
IDLE_TIMEOUT_SEC = 30.0


class TransientError(Exception):
    def __init__(self, msg: str, delay: float = 0.0) -> None:
        super().__init__(msg)
        self.delay = delay


class HttpStatusError(Exception):
    def __init__(self, code: int, msg: str) -> None:
        super().__init__(msg)
        self.code = code


class HashMismatchError(Exception):
    pass


class FileChangedError(Exception):
    pass


class CancelledError(Exception):
    pass


class Limiter:
    """Thread-safe shared speed limiter with immediate wakeup when rate changes."""

    def __init__(self, bytes_per_sec: int = 0) -> None:
        self._lock = threading.Lock()
        self._cond = threading.Condition(self._lock)
        self._rate = max(0, int(bytes_per_sec))
        self._next = 0.0
        self._gen = 0

    def set(self, bytes_per_sec: int) -> None:
        with self._cond:
            self._rate = max(0, int(bytes_per_sec))
            self._next = 0.0
            self._gen += 1
            self._cond.notify_all()

    def chunk_size(self) -> int:
        with self._lock:
            if self._rate > 0:
                return int(max(1024, min(65536, self._rate // 10)))
            return 65536

    def wait(self, n: int, cancel: threading.Event) -> None:
        with self._cond:
            while True:
                if cancel.is_set() or self._rate <= 0:
                    return
                now = time.monotonic()
                if self._next < now:
                    self._next = now
                ahead = self._next - now
                if ahead > 0.5:
                    self._cond.wait(timeout=0.5)
                    continue
                self._next += n / float(self._rate)
                delay = self._next - time.monotonic()
                if delay > 0:
                    self._cond.wait(timeout=delay)
                return


def check_url(raw: str) -> None:
    raw = raw.strip()
    if raw.lower().startswith("magnet:?"):
        torrent.parse_magnet_uri(raw)
        return
    parsed = urllib.parse.urlsplit(raw)
    if parsed.scheme not in ("http", "https", "ftp", "ftps") or not parsed.netloc:
        raise ValueError("only http://, https://, ftp://, ftps://, and magnet:? links are supported")


def parse_retry_after(raw: Optional[str]) -> float:
    if not raw:
        return 0.0
    raw = raw.strip()
    try:
        return float(max(0, min(int(raw), 120)))
    except ValueError:
        pass
    try:
        dt = email.utils.parsedate_to_datetime(raw)
        delta = dt.timestamp() - time.time()
        return float(max(0.0, min(delta, 120.0)))
    except Exception:
        return 0.0


def strong_validator(etag: str, modified: str) -> bool:
    return (bool(etag) and not etag.startswith("W/")) or bool(modified)


def valid_segments(segments: list[dict[str, int]], size: int) -> bool:
    if not segments or size <= 0:
        return False
    ordered = sorted(segments, key=lambda s: s["start"])
    expected = 0
    for seg in ordered:
        start, end, done = seg["start"], seg["end"], seg["done"]
        if start != expected or end < start or end >= size:
            return False
        if done < 0 or done > (end - start + 1):
            return False
        expected = end + 1
    return expected == size


def check_disk_space(folder: Path, needed_bytes: int) -> None:
    if needed_bytes <= 0:
        return
    folder.mkdir(parents=True, exist_ok=True)
    usage = shutil.disk_usage(folder)
    margin = 4 * 1024 * 1024
    if usage.free < needed_bytes + margin:
        free_mb = usage.free / (1024 * 1024)
        need_mb = needed_bytes / (1024 * 1024)
        raise RuntimeError(f"not enough free disk space ({free_mb:.1f} MB free, need {need_mb:.1f} MB)")


class _Socks5HTTPConnection(http.client.HTTPConnection):
    def __init__(self, host: str, port: int, proxy_url: str, timeout: float = IDLE_TIMEOUT_SEC) -> None:
        super().__init__(host, port, timeout=timeout)
        self._proxy_url = proxy_url

    def connect(self) -> None:
        self.sock = protocols.connect_via_socks5(self._proxy_url, self.host, self.port, timeout=self.timeout or IDLE_TIMEOUT_SEC)


class _Socks5HTTPSConnection(http.client.HTTPSConnection):
    def __init__(
        self, host: str, port: int, proxy_url: str, context: ssl.SSLContext, timeout: float = IDLE_TIMEOUT_SEC
    ) -> None:
        super().__init__(host, port, timeout=timeout, context=context)
        self._proxy_url = proxy_url

    def connect(self) -> None:
        raw_sock = protocols.connect_via_socks5(self._proxy_url, self.host, self.port, timeout=self.timeout or IDLE_TIMEOUT_SEC)
        self.sock = self._context.wrap_socket(raw_sock, server_hostname=self.host)


def _open_http(
    url: str,
    headers: Optional[dict[str, str]] = None,
    timeout: float = IDLE_TIMEOUT_SEC,
    proxy: str = "",
) -> tuple[http.client.HTTPConnection, http.client.HTTPResponse, str]:
    """Open an HTTP/HTTPS connection (via direct, HTTP proxy, or SOCKS5 proxy) following redirects safely."""
    current = url
    req_headers = {"User-Agent": "ZDM-Polyglot/3.0", "Accept-Encoding": "identity"}
    if headers:
        for k, v in headers.items():
            if k and v is not None:
                req_headers[str(k).strip()] = str(v).strip()

    proxy = (proxy or "").strip()
    proxy_parsed = urllib.parse.urlsplit(proxy) if proxy else None
    if proxy_parsed and proxy_parsed.scheme not in ("http", "https", "socks5", "socks5h"):
        raise ValueError("proxy must use http://, https://, or socks5:// scheme")

    ssl_ctx = ssl.create_default_context()

    for _ in range(MAX_REDIRECTS + 1):
        parsed = urllib.parse.urlsplit(current)
        if parsed.scheme not in ("http", "https") or not parsed.hostname:
            raise ValueError("unsupported redirect scheme")
        path = parsed.path or "/"
        if parsed.query:
            path += "?" + parsed.query

        target_port = parsed.port or (443 if parsed.scheme == "https" else 80)
        send_headers = dict(req_headers)
        request_target = path

        conn: http.client.HTTPConnection
        if proxy_parsed and proxy_parsed.scheme in ("socks5", "socks5h"):
            if parsed.scheme == "https":
                conn = _Socks5HTTPSConnection(parsed.hostname, target_port, proxy, ssl_ctx, timeout=timeout)
            else:
                conn = _Socks5HTTPConnection(parsed.hostname, target_port, proxy, timeout=timeout)
        elif proxy_parsed and proxy_parsed.hostname:
            p_port = proxy_parsed.port or (443 if proxy_parsed.scheme == "https" else 8080)
            p_auth_hdr: dict[str, str] = {}
            if proxy_parsed.username is not None:
                cred = f"{proxy_parsed.username}:{proxy_parsed.password or ''}".encode("utf-8")
                p_auth_hdr["Proxy-Authorization"] = "Basic " + base64.b64encode(cred).decode("ascii")
            if parsed.scheme == "https":
                conn = http.client.HTTPSConnection(proxy_parsed.hostname, p_port, timeout=timeout, context=ssl_ctx)
                conn.set_tunnel(parsed.hostname, target_port, headers=p_auth_hdr or None)
            else:
                conn = http.client.HTTPConnection(proxy_parsed.hostname, p_port, timeout=timeout)
                request_target = current
                send_headers.update(p_auth_hdr)
        else:
            if parsed.scheme == "https":
                conn = http.client.HTTPSConnection(parsed.hostname, target_port, timeout=timeout, context=ssl_ctx)
            else:
                conn = http.client.HTTPConnection(parsed.hostname, target_port, timeout=timeout)

        try:
            conn.request("GET", request_target, headers=send_headers)
            res = conn.getresponse()
        except ssl.SSLCertVerificationError as exc:
            conn.close()
            raise RuntimeError(f"invalid certificate: {exc}") from exc
        except OSError as exc:
            conn.close()
            raise TransientError(f"network error: {exc}") from exc

        if res.status in (301, 302, 303, 307, 308):
            loc = res.getheader("Location")
            res.read()
            conn.close()
            if not loc:
                raise RuntimeError(f"HTTP {res.status} without Location header")
            nxt = urllib.parse.urljoin(current, loc)
            nxt_parsed = urllib.parse.urlsplit(nxt)
            if parsed.scheme == "https" and nxt_parsed.scheme != "https":
                raise RuntimeError("refused redirect from HTTPS to plain HTTP")
            current = nxt
            continue

        code = res.status
        if code in (200, 206, 416):
            return conn, res, current

        retry_after = parse_retry_after(res.getheader("Retry-After"))
        res.read()
        conn.close()
        explain = {
            401: "login required",
            403: "access denied (the link may have expired)",
            404: "file not found",
            408: "server timed out",
            410: "file is no longer available",
            429: "server is rate limiting requests",
            500: "server error",
            502: "bad gateway",
            503: "service unavailable",
            504: "gateway timeout",
        }.get(code, "")
        msg = f"HTTP {code} {explain}".strip()
        if code in (408, 429, 500, 502, 503, 504):
            raise TransientError(msg, retry_after)
        raise HttpStatusError(code, msg)

    raise RuntimeError("too many redirects")


@dataclass
class ProbeInfo:
    url: str
    name: str
    etag: str
    modified: str
    size: int = -1
    ranged: bool = False


def _filename_from_disposition(header_val: Optional[str]) -> str:
    if not header_val:
        return ""
    for part in header_val.split(";")[1:]:
        part = part.strip()
        lower = part.lower()
        if lower.startswith("filename*="):
            val = part.split("=", 1)[1].strip().strip('"')
            if "''" in val:
                _, encoded = val.split("''", 1)
                return urllib.parse.unquote(encoded)
        elif lower.startswith("filename="):
            return part.split("=", 1)[1].strip().strip('"')
    return ""


def probe(url: str, headers: Optional[dict[str, str]] = None, proxy: str = "") -> ProbeInfo:
    check_url(url)
    hdrs = dict(headers or {})
    hdrs["Range"] = "bytes=0-0"
    conn, res, final_url = _open_http(url, hdrs, proxy=proxy)
    try:
        if res.status == 416:
            conn.close()
            conn, res, final_url = _open_http(url, headers=headers, proxy=proxy)
        etag = res.getheader("ETag") or ""
        modified = res.getheader("Last-Modified") or ""
        size = -1
        ranged = False
        cr = (res.getheader("Content-Range") or "").strip()
        if res.status == 206 and cr.lower().startswith("bytes 0-0/"):
            total_str = cr[len("bytes 0-0/") :]
            if total_str.isdigit():
                size = int(total_str)
                ranged = size > 0
        elif res.status == 200:
            cl = res.getheader("Content-Length")
            if cl is not None and cl.strip().isdigit():
                size = int(cl.strip())
        else:
            raise RuntimeError(f"unexpected HTTP status {res.status}")

        disp_name = _filename_from_disposition(res.getheader("Content-Disposition"))
        raw_name = disp_name or urllib.parse.unquote(urllib.parse.urlsplit(final_url).path)
        return ProbeInfo(
            url=final_url,
            name=rust_bridge.safe_name(raw_name),
            etag=etag,
            modified=modified,
            size=size,
            ranged=ranged,
        )
    finally:
        conn.close()


def _retry(
    cancel: threading.Event,
    progressed: Callable[[], int],
    action: Callable[[], None],
) -> None:
    failures = 0
    mark = progressed()
    while True:
        if cancel.is_set():
            raise CancelledError()
        try:
            action()
            return
        except TransientError as exc:
            if cancel.is_set():
                raise CancelledError() from exc
            if progressed() > mark:
                failures = 0
                mark = progressed()
            failures += 1
            if failures > RETRIES:
                raise RuntimeError(f"{exc} (gave up after {RETRIES} retries)") from exc
            delay = exc.delay if exc.delay > 0 else min(BACKOFF_SEC * (2 ** (failures - 1)), 30.0)
            cancel.wait(timeout=delay)


@dataclass
class DownloadJob:
    url: str
    folder: Path
    name: str
    sha256: str
    connections: int
    part_path: Path
    size: int = -1
    etag: str = ""
    modified: str = ""
    segments: list[dict[str, int]] = field(default_factory=list)
    headers: dict[str, str] = field(default_factory=dict)
    mirrors: list[str] = field(default_factory=list)
    proxy: str = ""
    auto_categorize: bool = False
    limiter: Limiter = field(default_factory=Limiter)
    on_started: Callable[[DownloadJob], None] = lambda _: None
    on_progress: Callable[[int], None] = lambda _: None
    on_active: Callable[[int], None] = lambda _: None
    on_save_segment: Callable[[int, int], None] = lambda _i, _d: None
    on_segments_changed: Callable[[list[dict[str, int]]], None] = lambda _s: None


def download(job: DownloadJob, cancel: threading.Event) -> tuple[str, Path]:
    """Execute or resume a download job (HTTP/HTTPS/FTP/FTPS/HLS/DASH/Magnet) and return (filename, folder)."""
    job.folder.mkdir(parents=True, exist_ok=True)
    lower_url = job.url.lower()

    # 1) Magnet / BitTorrent support (BEP-19 WebSeed native or aria2c peer swarm)
    if lower_url.startswith("magnet:?"):
        tinfo = torrent.parse_magnet_uri(job.url)
        if tinfo.webseeds:
            # Native ZDM accelerated download via WebSeed!
            job.url = tinfo.webseeds[0]
            job.mirrors = tinfo.webseeds[1:] + list(job.mirrors)
            if not job.name:
                job.name = tinfo.name
        else:
            job.name = job.name or tinfo.name
            job.on_started(job)
            published = torrent.download_magnet_via_aria2c(job.url, job.folder)
            return published, job.folder

    # 2) FTP / FTPS support
    if lower_url.startswith(("ftp://", "ftps://")):
        def ftp_started(fname: str, sz: int) -> None:
            job.name = fname
            job.size = sz
            job.segments = []
            job.on_started(job)

        published = protocols.download_ftp(
            url=job.url,
            part_path=job.part_path,
            folder=job.folder,
            custom_name=job.name,
            limiter=job.limiter,
            cancel=cancel,
            on_started=ftp_started,
            on_progress=job.on_progress,
            on_active=job.on_active,
        )
        return published, job.folder

    # 3) HLS (.m3u8) & MPEG-DASH (.mpd) streaming media support
    if media.is_hls_url(job.url) or media.is_dash_url(job.url):
        def media_started(fname: str, sz: int) -> None:
            job.name = fname
            job.size = sz
            job.segments = []
            job.on_started(job)

        target_folder = job.folder / "Videos" if job.auto_categorize else job.folder
        target_folder.mkdir(parents=True, exist_ok=True)
        fn = media.download_hls if media.is_hls_url(job.url) else media.download_dash
        published = fn(
            url=job.url,
            part_path=job.part_path,
            folder=target_folder,
            custom_name=job.name,
            open_http_fn=_open_http,
            limiter=job.limiter,
            cancel=cancel,
            headers=job.headers,
            proxy=job.proxy,
            on_started=media_started,
            on_progress=job.on_progress,
            on_active=job.on_active,
        )
        return published, target_folder

    # 4) HTTP / HTTPS (with instant Multi-Mirror failover before retrying with backoff)
    candidate_urls = [job.url] + [m for m in job.mirrors if m and m != job.url]
    info_box: list[ProbeInfo] = []

    def probe_any_mirror() -> None:
        last_err: Optional[Exception] = None
        for cand in candidate_urls:
            if cancel.is_set():
                raise CancelledError()
            try:
                info_box.append(probe(cand, job.headers, job.proxy))
                return
            except Exception as exc:
                last_err = exc
        if last_err is not None:
            raise last_err
        raise RuntimeError("all mirrors failed during probe")

    _retry(cancel, lambda: 0, probe_any_mirror)
    info = info_box[-1]

    # Verify additional mirrors match size before adding them to the multi-mirror pool
    verified_mirrors: list[str] = [info.url]
    if info.ranged and len(candidate_urls) > 1:
        for m_url in candidate_urls:
            if m_url == job.url or m_url == info.url:
                continue
            try:
                m_info = probe(m_url, job.headers, job.proxy)
                if m_info.ranged and m_info.size == info.size and m_info.url not in verified_mirrors:
                    verified_mirrors.append(m_info.url)
            except Exception:
                continue

    name = rust_bridge.safe_name(job.name) if job.name else info.name
    part_exists = job.part_path.is_file()
    part_size = job.part_path.stat().st_size if part_exists else -1

    resume = (
        info.ranged
        and valid_segments(job.segments, info.size)
        and part_exists
        and part_size == info.size
        and info.size == job.size
        and strong_validator(info.etag, info.modified)
        and info.etag == job.etag
        and info.modified == job.modified
    )

    if not resume:
        if info.size > 0:
            check_disk_space(job.folder, info.size)
        job.segments = rust_bridge.split_segments(info.size, job.connections) if info.ranged else []

    job.name = name
    job.size = info.size
    job.etag = info.etag
    job.modified = info.modified

    mode = "r+b" if (resume and part_exists) else "w+b"
    with open(job.part_path, mode) as f:
        if info.ranged and not resume:
            f.truncate(info.size)
            f.flush()

    job.on_started(job)

    if info.ranged:
        _download_ranged(job, info, verified_mirrors, cancel)
    else:
        _download_single(job, info, cancel)

    actual_size = job.part_path.stat().st_size
    if info.size >= 0 and actual_size != info.size:
        raise RuntimeError("size check failed")

    if job.sha256:
        algo, expected_hex = rust_bridge.parse_checksum(job.sha256)
        digest = rust_bridge.hash_file(job.part_path, algo=algo)
        if digest.lower() != expected_hex:
            try:
                job.part_path.unlink()
            except OSError:
                pass
            raise HashMismatchError(f"{algo.upper()} mismatch; the downloaded data was discarded")

    target_folder = job.folder
    if job.auto_categorize:
        cat = rust_bridge.category_for_name(name)
        target_folder = job.folder / cat
        target_folder.mkdir(parents=True, exist_ok=True)

    published_name = rust_bridge.publish_file(job.part_path, target_folder, name)
    return published_name, target_folder


def _download_ranged(
    job: DownloadJob, info: ProbeInfo, mirror_pool: list[str], parent_cancel: threading.Event
) -> None:
    abort = threading.Event()
    validator = info.etag if (info.etag and not info.etag.startswith("W/")) else info.modified

    url_lock = threading.Lock()
    pool = list(mirror_pool) if mirror_pool else [info.url]
    last_refresh = [0.0]

    def refresh_primary(failed_url: str) -> bool:
        if job.url == failed_url:
            return False
        with url_lock:
            if pool[0] != failed_url:
                return True
            if time.monotonic() - last_refresh[0] < 2.0:
                return False
            fresh = probe(job.url, job.headers, job.proxy)
            last_refresh[0] = time.monotonic()
            if fresh.size != info.size or fresh.etag != info.etag or fresh.modified != info.modified:
                raise FileChangedError("the file changed on the server; press Resume to restart it")
            if fresh.url == failed_url:
                return False
            pool[0] = fresh.url
            return True

    def is_stopped() -> bool:
        return parent_cancel.is_set() or abort.is_set()

    class _CancelProxy:
        def is_set(self) -> bool:
            return is_stopped()

        def wait(self, timeout: float = 0.0) -> bool:
            end = time.monotonic() + timeout
            while time.monotonic() < end:
                if is_stopped():
                    return True
                time.sleep(min(0.05, max(0.0, end - time.monotonic())))
            return is_stopped()

    cancel_proxy = _CancelProxy()
    err_lock = threading.Lock()
    first_err: list[Optional[Exception]] = [None]

    seg_lock = threading.Lock()
    segments: list[dict[str, int]] = [dict(s) for s in job.segments]
    max_total_segments = rust_bridge.MAX_CONN * 2

    def try_steal_segment() -> Optional[int]:
        with seg_lock:
            if len(segments) >= max_total_segments or is_stopped():
                return None
            best_idx = -1
            best_rem = 0
            for idx, s in enumerate(segments):
                rem = s["end"] - (s["start"] + s["done"]) + 1
                if rem > best_rem:
                    best_rem = rem
                    best_idx = idx
            if best_idx < 0 or best_rem < 2 * rust_bridge.MIN_SEGMENT:
                return None
            donor = segments[best_idx]
            cur_pos = donor["start"] + donor["done"]
            mid = cur_pos + (best_rem // 2)
            old_end = donor["end"]
            donor["end"] = mid - 1
            new_idx = len(segments)
            segments.append({"start": mid, "end": old_end, "done": 0})
            snap = [dict(x) for x in segments]
        job.on_segments_changed(snap)
        return new_idx

    def worker(initial_idx: int) -> None:
        idx = initial_idx
        mirror_offset = [initial_idx]
        while True:
            def current_done() -> int:
                with seg_lock:
                    return segments[idx]["done"]

            def attempt() -> None:
                with seg_lock:
                    seg_start = segments[idx]["start"]
                    seg_end = segments[idx]["end"]
                    seg_done = segments[idx]["done"]
                pos = seg_start + seg_done
                if pos > seg_end:
                    return
                with url_lock:
                    target_url = pool[mirror_offset[0] % len(pool)]
                    multi_mirror = len(pool) > 1
                hdrs = dict(job.headers)
                hdrs["Range"] = f"bytes={pos}-{seg_end}"
                # Only attach If-Range for single-origin downloads (different mirrors may have distinct ETags).
                if validator and not multi_mirror:
                    hdrs["If-Range"] = validator
                try:
                    conn, res, _ = _open_http(target_url, hdrs, proxy=job.proxy)
                except (HttpStatusError, TransientError) as exc:
                    if multi_mirror:
                        mirror_offset[0] += 1
                        raise TransientError("failing over to alternate mirror", 0.05) from exc
                    if isinstance(exc, HttpStatusError) and exc.code in (401, 403, 410) and refresh_primary(target_url):
                        raise TransientError("refreshing expired download link", 0.1) from exc
                    raise

                unsaved = 0
                try:
                    expected_cr = f"bytes {pos}-{seg_end}/{info.size}"
                    actual_cr = (res.getheader("Content-Range") or "").strip()
                    if res.status != 206 or actual_cr.lower() != expected_cr.lower():
                        if multi_mirror:
                            mirror_offset[0] += 1
                            raise TransientError("mirror range mismatch; switching mirror", 0.05)
                        raise FileChangedError("the file changed on the server; press Resume to restart it")
                    job.on_active(1)
                    with open(job.part_path, "r+b") as f:
                        f.seek(pos)
                        try:
                            while True:
                                if is_stopped():
                                    raise CancelledError()
                                with seg_lock:
                                    cur_done = segments[idx]["done"]
                                    cur_end = segments[idx]["end"]
                                rem_before = cur_end - (seg_start + cur_done) + 1
                                if rem_before <= 0:
                                    break
                                chunk_len = min(job.limiter.chunk_size(), rem_before)
                                try:
                                    data = res.read(chunk_len)
                                except OSError as exc:
                                    if multi_mirror:
                                        mirror_offset[0] += 1
                                    raise TransientError("connection lost or stalled") from exc
                                if not data:
                                    if multi_mirror:
                                        mirror_offset[0] += 1
                                    raise TransientError("connection lost or stalled")

                                with seg_lock:
                                    cur_done = segments[idx]["done"]
                                    cur_end = segments[idx]["end"]
                                    allowed = max(0, cur_end - (seg_start + cur_done) + 1)
                                    trimmed = data[:allowed]
                                    n = len(trimmed)
                                    if n > 0:
                                        f.seek(seg_start + cur_done)
                                        f.write(trimmed)
                                        segments[idx]["done"] = cur_done + n
                                        new_done = cur_done + n
                                    else:
                                        new_done = cur_done
                                    finished_shrunk = n < len(data) or (seg_start + new_done > cur_end)

                                if n > 0:
                                    unsaved += n
                                    job.on_progress(n)
                                    if unsaved >= CHECKPOINT_BYTES:
                                        f.flush()
                                        os.fsync(f.fileno())
                                        job.on_save_segment(idx, new_done)
                                        unsaved = 0
                                    job.limiter.wait(n, cancel_proxy)  # type: ignore[arg-type]
                                if finished_shrunk:
                                    break
                        finally:
                            if unsaved > 0:
                                f.flush()
                                os.fsync(f.fileno())
                                job.on_save_segment(idx, current_done())
                finally:
                    job.on_active(-1)
                    conn.close()

            try:
                _retry(cancel_proxy, current_done, attempt)  # type: ignore[arg-type]
                with seg_lock:
                    s = segments[idx]
                    seg_complete = s["done"] == (s["end"] - s["start"] + 1)
                if not seg_complete:
                    raise RuntimeError("a segment is incomplete")
            except Exception as exc:
                with err_lock:
                    if first_err[0] is None:
                        first_err[0] = exc
                abort.set()
                return

            stolen = try_steal_segment()
            if stolen is None:
                return
            idx = stolen

    threads = [
        threading.Thread(target=worker, args=(i,), daemon=True)
        for i in range(len(segments))
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    if parent_cancel.is_set():
        raise CancelledError()
    if first_err[0] is not None:
        raise first_err[0]


def _download_single(job: DownloadJob, info: ProbeInfo, cancel: threading.Event) -> None:
    def attempt() -> None:
        job.on_progress(-1)
        with open(job.part_path, "wb") as f:
            conn, res, _ = _open_http(info.url, headers=job.headers, proxy=job.proxy)
            try:
                if res.status != 200:
                    raise RuntimeError(f"unexpected HTTP status {res.status}")
                job.on_active(1)
                got = 0
                want = info.size
                while want < 0 or got < want:
                    if cancel.is_set():
                        raise CancelledError()
                    chunk_len = job.limiter.chunk_size()
                    if want >= 0:
                        chunk_len = min(chunk_len, want - got)
                    try:
                        data = res.read(chunk_len)
                    except OSError as exc:
                        raise TransientError("connection lost or stalled") from exc
                    if not data:
                        if want < 0 or got == want:
                            break
                        raise TransientError("connection lost or stalled")
                    f.write(data)
                    n = len(data)
                    got += n
                    job.on_progress(n)
                    job.limiter.wait(n, cancel)
                f.flush()
                os.fsync(f.fileno())
            finally:
                job.on_active(-1)
                conn.close()

    _retry(cancel, lambda: 0, attempt)
