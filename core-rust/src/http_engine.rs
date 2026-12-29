//! Zero-dependency multi-threaded HTTP/1.1 byte-range download engine.

use std::collections::HashMap;
use std::fs::{self, OpenOptions};
use std::io::{self, BufRead, BufReader, Read, Seek, SeekFrom, Write};
use std::net::TcpStream;
use std::path::Path;
use std::sync::atomic::{AtomicBool, AtomicU64, Ordering};
use std::sync::{Arc, Mutex};
use std::thread;
use std::time::Duration;

use crate::limiter::Limiter;
use crate::publish::publish_file;
use crate::sanitize::safe_name;
use crate::segments::split_segments;
use crate::sha256::hash_file;

#[derive(Debug, Clone)]
pub struct ParsedUrl {
    pub host: String,
    pub port: u16,
    pub path: String,
}

impl ParsedUrl {
    pub fn parse(raw: &str) -> Result<Self, String> {
        let rest = raw
            .strip_prefix("http://")
            .ok_or_else(|| "Rust native engine handles http:// URLs (use Python TLS backend for https://)".to_string())?;
        let (authority, path) = match rest.find('/') {
            Some(idx) => (&rest[..idx], &rest[idx..]),
            None => (rest, "/"),
        };
        if authority.is_empty() {
            return Err("missing host in URL".into());
        }
        let (host, port) = match authority.rsplit_once(':') {
            Some((h, p)) => (
                h.to_string(),
                p.parse::<u16>().map_err(|_| "invalid port in URL".to_string())?,
            ),
            None => (authority.to_string(), 80),
        };
        Ok(Self {
            host,
            port,
            path: path.to_string(),
        })
    }

    pub fn host_header(&self) -> String {
        if self.port == 80 {
            self.host.clone()
        } else {
            format!("{}:{}", self.host, self.port)
        }
    }
}

struct HttpResponse {
    status: u16,
    headers: HashMap<String, String>,
    reader: BufReader<TcpStream>,
}

fn http_get(url: &ParsedUrl, extra_headers: &[(&str, &str)]) -> Result<HttpResponse, String> {
    let addr = format!("{}:{}", url.host, url.port);
    let mut stream = TcpStream::connect(&addr).map_err(|e| format!("connect error: {}", e))?;
    let _ = stream.set_read_timeout(Some(Duration::from_secs(30)));
    let _ = stream.set_write_timeout(Some(Duration::from_secs(15)));

    let mut req = format!(
        "GET {} HTTP/1.1\r\nHost: {}\r\nUser-Agent: ZDM-Rust/1.0\r\nConnection: close\r\n",
        url.path,
        url.host_header()
    );
    for (k, v) in extra_headers {
        req.push_str(&format!("{}: {}\r\n", k, v));
    }
    req.push_str("\r\n");

    stream
        .write_all(req.as_bytes())
        .map_err(|e| format!("write request error: {}", e))?;

    let mut reader = BufReader::new(stream);
    let mut status_line = String::new();
    reader
        .read_line(&mut status_line)
        .map_err(|e| format!("read status error: {}", e))?;
    let status = status_line
        .split_whitespace()
        .nth(1)
        .and_then(|s| s.parse::<u16>().ok())
        .ok_or_else(|| format!("malformed HTTP status line: {}", status_line.trim()))?;

    let mut headers = HashMap::new();
    loop {
        let mut line = String::new();
        reader
            .read_line(&mut line)
            .map_err(|e| format!("read header error: {}", e))?;
        let trimmed = line.trim_end_matches(&['\r', '\n'][..]);
        if trimmed.is_empty() {
            break;
        }
        if let Some((k, v)) = trimmed.split_once(':') {
            headers.insert(k.trim().to_ascii_lowercase(), v.trim().to_string());
        }
    }

    Ok(HttpResponse {
        status,
        headers,
        reader,
    })
}

#[derive(Debug)]
pub struct DownloadResult {
    pub name: String,
    pub size: u64,
    pub sha256: String,
    pub segments: usize,
}

pub fn download_http(
    url_str: &str,
    folder: &Path,
    custom_name: Option<&str>,
    connections: usize,
    limit_kb: u64,
    expected_sha256: Option<&str>,
) -> Result<DownloadResult, String> {
    fs::create_dir_all(folder).map_err(|e| format!("mkdir error: {}", e))?;
    let parsed = ParsedUrl::parse(url_str)?;

    // Probe server for size and byte-range support.
    let mut probe = http_get(&parsed, &[("Range", "bytes=0-0")])?;
    if probe.status == 416 {
        probe = http_get(&parsed, &[])?;
    }

    let (total_size, ranged) = if probe.status == 206 {
        let cr = probe
            .headers
            .get("content-range")
            .cloned()
            .unwrap_or_default();
        if let Some(total_str) = cr.strip_prefix("bytes 0-0/").or_else(|| cr.strip_prefix("Bytes 0-0/")) {
            match total_str.trim().parse::<u64>() {
                Ok(n) => (Some(n), n > 0),
                Err(_) => (None, false),
            }
        } else {
            return Err(format!("unexpected Content-Range: {}", cr));
        }
    } else if probe.status == 200 {
        let len = probe
            .headers
            .get("content-length")
            .and_then(|v| v.parse::<u64>().ok());
        (len, false)
    } else {
        return Err(format!("HTTP {}", probe.status));
    };

    let raw_name = custom_name
        .filter(|s| !s.trim().is_empty())
        .map(|s| s.to_string())
        .unwrap_or_else(|| {
            let clean_path = parsed.path.split('?').next().unwrap_or("");
            clean_path.rsplit('/').next().unwrap_or("download").to_string()
        });
    let file_name = safe_name(&raw_name);
    let part_path = folder.join(format!(".zdm-rust-{}.part", std::process::id()));

    let part_file = OpenOptions::new()
        .create(true)
        .truncate(true)
        .read(true)
        .write(true)
        .open(&part_path)
        .map_err(|e| format!("open part error: {}", e))?;

    let limiter = Arc::new(Limiter::new(limit_kb.saturating_mul(1024)));
    let cancel = Arc::new(AtomicBool::new(false));
    let received = Arc::new(AtomicU64::new(0));
    let seg_count;

    if ranged {
        let size = total_size.unwrap();
        part_file
            .set_len(size)
            .map_err(|e| format!("reserve space error: {}", e))?;
        drop(part_file);

        let segments = split_segments(size, connections);
        seg_count = segments.len();
        let first_err: Arc<Mutex<Option<String>>> = Arc::new(Mutex::new(None));
        let mut handles = Vec::with_capacity(seg_count);

        for seg in segments {
            let url_c = parsed.clone();
            let part_c = part_path.clone();
            let lim_c = limiter.clone();
            let cancel_c = cancel.clone();
            let recv_c = received.clone();
            let err_c = first_err.clone();

            handles.push(thread::spawn(move || {
                let range_hdr = format!("bytes={}-{}", seg.start, seg.end);
                let mut res = match http_get(&url_c, &[("Range", &range_hdr)]) {
                    Ok(r) => r,
                    Err(e) => {
                        cancel_c.store(true, Ordering::Relaxed);
                        let mut guard = err_c.lock().unwrap();
                        if guard.is_none() {
                            *guard = Some(e);
                        }
                        return;
                    }
                };
                if res.status != 206 {
                    cancel_c.store(true, Ordering::Relaxed);
                    let mut guard = err_c.lock().unwrap();
                    if guard.is_none() {
                        *guard = Some(format!("expected HTTP 206, got {}", res.status));
                    }
                    return;
                }
                let mut out = match OpenOptions::new().write(true).open(&part_c) {
                    Ok(f) => f,
                    Err(e) => {
                        cancel_c.store(true, Ordering::Relaxed);
                        let mut guard = err_c.lock().unwrap();
                        if guard.is_none() {
                            *guard = Some(format!("open segment file: {}", e));
                        }
                        return;
                    }
                };
                if let Err(e) = out.seek(SeekFrom::Start(seg.start)) {
                    cancel_c.store(true, Ordering::Relaxed);
                    let mut guard = err_c.lock().unwrap();
                    if guard.is_none() {
                        *guard = Some(format!("seek error: {}", e));
                    }
                    return;
                }

                let mut remaining = seg.len();
                let mut buf = vec![0u8; 65536];
                while remaining > 0 && !cancel_c.load(Ordering::Relaxed) {
                    let want = (remaining as usize).min(lim_c.chunk_size());
                    match res.reader.read(&mut buf[..want]) {
                        Ok(0) => {
                            cancel_c.store(true, Ordering::Relaxed);
                            let mut guard = err_c.lock().unwrap();
                            if guard.is_none() {
                                *guard = Some("unexpected EOF in segment".into());
                            }
                            return;
                        }
                        Ok(n) => {
                            if let Err(e) = out.write_all(&buf[..n]) {
                                cancel_c.store(true, Ordering::Relaxed);
                                let mut guard = err_c.lock().unwrap();
                                if guard.is_none() {
                                    *guard = Some(format!("disk write error: {}", e));
                                }
                                return;
                            }
                            remaining -= n as u64;
                            recv_c.fetch_add(n as u64, Ordering::Relaxed);
                            lim_c.wait(n, &cancel_c);
                        }
                        Err(e) if e.kind() == io::ErrorKind::Interrupted => continue,
                        Err(e) => {
                            cancel_c.store(true, Ordering::Relaxed);
                            let mut guard = err_c.lock().unwrap();
                            if guard.is_none() {
                                *guard = Some(format!("read error: {}", e));
                            }
                            return;
                        }
                    }
                }
                let _ = out.sync_data();
            }));
        }

        for h in handles {
            let _ = h.join();
        }
        let maybe_err = first_err.lock().unwrap().take();
        if let Some(err) = maybe_err {
            let _ = fs::remove_file(&part_path);
            return Err(err);
        }
    } else {
        seg_count = 1;
        let mut out = part_file;
        let mut res = http_get(&parsed, &[])?;
        if res.status != 200 {
            let _ = fs::remove_file(&part_path);
            return Err(format!("expected HTTP 200, got {}", res.status));
        }
        let mut buf = vec![0u8; 65536];
        let mut remaining = total_size;
        loop {
            let chunk = match remaining {
                Some(0) => break,
                Some(rem) => (rem as usize).min(limiter.chunk_size()),
                None => limiter.chunk_size(),
            };
            match res.reader.read(&mut buf[..chunk]) {
                Ok(0) => break,
                Ok(n) => {
                    out.write_all(&buf[..n])
                        .map_err(|e| format!("disk write error: {}", e))?;
                    if let Some(ref mut rem) = remaining {
                        *rem -= n as u64;
                    }
                    received.fetch_add(n as u64, Ordering::Relaxed);
                    limiter.wait(n, &cancel);
                }
                Err(e) if e.kind() == io::ErrorKind::Interrupted => continue,
                Err(e) => {
                    let _ = fs::remove_file(&part_path);
                    return Err(format!("read error: {}", e));
                }
            }
        }
        out.sync_all().map_err(|e| format!("sync error: {}", e))?;
    }

    let final_size = fs::metadata(&part_path)
        .map_err(|e| format!("stat error: {}", e))?
        .len();
    if let Some(expected) = total_size {
        if final_size != expected {
            let _ = fs::remove_file(&part_path);
            return Err(format!("size mismatch: got {}, expected {}", final_size, expected));
        }
    }

    let actual_hash = hash_file(&part_path).map_err(|e| format!("hash error: {}", e))?;
    if let Some(want_sha) = expected_sha256.filter(|s| !s.trim().is_empty()) {
        if !actual_hash.eq_ignore_ascii_case(want_sha.trim()) {
            let _ = fs::remove_file(&part_path);
            return Err("SHA-256 mismatch; downloaded data discarded".into());
        }
    }

    let published_name = publish_file(&part_path, folder, &file_name)
        .map_err(|e| format!("publish error: {}", e))?;

    Ok(DownloadResult {
        name: published_name,
        size: final_size,
        sha256: actual_hash,
        segments: seg_count,
    })
}
