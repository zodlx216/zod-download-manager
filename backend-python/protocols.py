"""Extended network protocols: pure-Python RFC 1928 SOCKS5 proxy tunnel and FTP/FTPS downloader."""

from __future__ import annotations

import ftplib
import socket
import ssl
import struct
import threading
import urllib.parse
from pathlib import Path
from typing import Callable

import rust_bridge


def connect_via_socks5(
    proxy_url: str, dest_host: str, dest_port: int, timeout: float = 30.0
) -> socket.socket:
    """Establish a TCP tunnel through an RFC 1928 SOCKS5 proxy (with optional username/password auth)."""
    p = urllib.parse.urlsplit(proxy_url)
    proxy_host = p.hostname
    proxy_port = p.port or 1080
    if not proxy_host:
        raise ValueError("invalid SOCKS5 proxy host")

    sock = socket.create_connection((proxy_host, proxy_port), timeout=timeout)
    try:
        has_auth = p.username is not None
        methods = bytes([0x00, 0x02]) if has_auth else bytes([0x00])
        sock.sendall(bytes([0x05, len(methods)]) + methods)
        resp = sock.recv(2)
        if len(resp) != 2 or resp[0] != 0x05:
            raise OSError("invalid SOCKS5 greeting response")
        chosen = resp[1]
        if chosen == 0xFF:
            raise OSError("SOCKS5 proxy rejected authentication methods")
        if chosen == 0x02:
            if not has_auth:
                raise OSError("SOCKS5 proxy requires username/password")
            user = (p.username or "").encode("utf-8")[:255]
            pwd = (p.password or "").encode("utf-8")[:255]
            sock.sendall(bytes([0x01, len(user)]) + user + bytes([len(pwd)]) + pwd)
            auth_resp = sock.recv(2)
            if len(auth_resp) != 2 or auth_resp[1] != 0x00:
                raise OSError("SOCKS5 authentication failed")

        # Send CONNECT request with domain name (ATYP=0x03)
        host_bytes = dest_host.encode("utf-8")
        req = bytes([0x05, 0x01, 0x00, 0x03, len(host_bytes)]) + host_bytes + struct.pack("!H", dest_port)
        sock.sendall(req)
        hdr = sock.recv(4)
        if len(hdr) != 4 or hdr[1] != 0x00:
            raise OSError(f"SOCKS5 CONNECT failed (reply code {hdr[1] if len(hdr) > 1 else -1})")
        atyp = hdr[3]
        if atyp == 0x01:
            sock.recv(4 + 2)
        elif atyp == 0x03:
            dlen = sock.recv(1)[0]
            sock.recv(dlen + 2)
        elif atyp == 0x04:
            sock.recv(16 + 2)
        return sock
    except Exception:
        sock.close()
        raise


def download_ftp(
    url: str,
    part_path: Path,
    folder: Path,
    custom_name: str,
    limiter: object,
    cancel: threading.Event,
    on_started: Callable[[str, int], None] = lambda _n, _s: None,
    on_progress: Callable[[int], None] = lambda _d: None,
    on_active: Callable[[int], None] = lambda _d: None,
) -> str:
    """Download a file over FTP or FTPS with resume (REST) and speed limiting."""
    p = urllib.parse.urlsplit(url)
    host = p.hostname
    if not host:
        raise ValueError("missing FTP host")
    is_tls = p.scheme.lower() == "ftps"
    port = p.port or 21
    user = urllib.parse.unquote(p.username) if p.username else "anonymous"
    pwd = urllib.parse.unquote(p.password) if p.password else "zdm@local"
    remote_path = urllib.parse.unquote(p.path or "/")

    raw_name = custom_name.strip() if custom_name else remote_path.rsplit("/", 1)[-1]
    final_name = rust_bridge.safe_name(raw_name or "download")

    ftp: ftplib.FTP = ftplib.FTP_TLS(context=ssl.create_default_context()) if is_tls else ftplib.FTP()
    ftp.connect(host, port, timeout=30)
    try:
        ftp.login(user, pwd)
        if is_tls and isinstance(ftp, ftplib.FTP_TLS):
            ftp.prot_p()
        ftp.voidcmd("TYPE I")
        try:
            size = int(ftp.size(remote_path) or -1)
        except Exception:
            size = -1

        resume_offset = 0
        if part_path.is_file() and size > 0:
            existing = part_path.stat().st_size
            if 0 < existing < size:
                resume_offset = existing

        on_started(final_name, size)
        if resume_offset > 0:
            on_progress(resume_offset)

        mode = "r+b" if resume_offset > 0 else "wb"
        on_active(1)
        try:
            with open(part_path, mode) as f:
                if resume_offset > 0:
                    f.seek(resume_offset)
                rest_arg = resume_offset if resume_offset > 0 else None

                def on_chunk(data: bytes) -> None:
                    if cancel.is_set():
                        raise RuntimeError("cancelled")
                    f.write(data)
                    n = len(data)
                    on_progress(n)
                    limiter.wait(n, cancel)  # type: ignore[attr-defined]

                ftp.retrbinary(f"RETR {remote_path}", on_chunk, blocksize=32768, rest=rest_arg)
                f.flush()
        finally:
            on_active(-1)
    finally:
        try:
            ftp.quit()
        except Exception:
            ftp.close()

    return rust_bridge.publish_file(part_path, folder, final_name)
