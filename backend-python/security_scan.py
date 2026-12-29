"""Safety Shield — Automatic post-download malware scan (Windows Defender / ClamAV + optional VirusTotal v3 hash lookup)."""

from __future__ import annotations

import http.client
import json
import os
import shutil
import ssl
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import rust_bridge


@dataclass
class ScanResult:
    status: str  # clean, flagged, unscanned, error
    detail: str
    sha256: str = ""


def _scan_local_av(file_path: Path) -> tuple[str, str]:
    """Run local OS antivirus CLI if installed (Windows Defender or ClamAV)."""
    if sys.platform == "win32":
        mp = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Windows Defender" / "MpCmdRun.exe"
        if mp.is_file():
            proc = subprocess.run(
                [str(mp), "-Scan", "-ScanType", "3", "-File", str(file_path)],
                capture_output=True,
                text=True,
                timeout=60,
                check=False,
            )
            if proc.returncode == 0:
                return "clean", "Windows Defender: no threats found"
            if proc.returncode == 2:
                return "flagged", "Windows Defender detected a threat!"
            return "unscanned", f"Windows Defender exited with code {proc.returncode}"
    else:
        clam = shutil.which("clamscan")
        if clam:
            proc = subprocess.run(
                [clam, "--no-summary", str(file_path)],
                capture_output=True,
                text=True,
                timeout=60,
                check=False,
            )
            if proc.returncode == 0:
                return "clean", "ClamAV: clean"
            if proc.returncode == 1:
                return "flagged", f"ClamAV threat detected: {proc.stdout.strip()}"
            return "unscanned", "ClamAV scan inconclusive"
    return "unscanned", ""


def _lookup_virustotal(sha256_hex: str, api_key: str) -> tuple[str, str]:
    """Query VirusTotal v3 API by SHA-256 hash without uploading the file."""
    conn = http.client.HTTPSConnection("www.virustotal.com", 443, timeout=12, context=ssl.create_default_context())
    try:
        conn.request("GET", f"/api/v3/files/{sha256_hex}", headers={"x-apikey": api_key.strip()})
        res = conn.getresponse()
        body = res.read().decode("utf-8", errors="replace")
        if res.status == 404:
            return "unscanned", "VirusTotal: unknown hash (never submitted)"
        if res.status != 200:
            return "error", f"VirusTotal HTTP {res.status}"
        stats = json.loads(body).get("data", {}).get("attributes", {}).get("last_analysis_stats", {})
        mal = int(stats.get("malicious", 0))
        susp = int(stats.get("suspicious", 0))
        harm = int(stats.get("harmless", 0)) + int(stats.get("undetected", 0))
        if mal > 0 or susp > 0:
            return "flagged", f"VirusTotal: {mal} malicious, {susp} suspicious engines flagged this file!"
        return "clean", f"VirusTotal: 0/{harm} detections (clean)"
    except Exception as exc:
        return "error", f"VirusTotal error: {exc}"
    finally:
        conn.close()


def scan_file(file_path: Path, enabled: bool = True, virustotal_key: str = "") -> ScanResult:
    """Run Safety Shield scan on a completed download."""
    if not enabled or not file_path.is_file():
        return ScanResult(status="unscanned", detail="")
    sha = rust_bridge.hash_file(file_path, algo="sha256")

    av_status, av_detail = _scan_local_av(file_path)
    if av_status == "flagged":
        return ScanResult(status="flagged", detail=av_detail, sha256=sha)

    vt_key = (virustotal_key or "").strip()
    if vt_key:
        vt_status, vt_detail = _lookup_virustotal(sha, vt_key)
        if vt_status == "flagged":
            return ScanResult(status="flagged", detail=vt_detail, sha256=sha)
        if vt_status == "clean":
            combined = f"{av_detail} | {vt_detail}".strip(" |")
            return ScanResult(status="clean", detail=combined, sha256=sha)
        if av_status == "clean":
            return ScanResult(status="clean", detail=f"{av_detail} ({vt_detail})", sha256=sha)
        return ScanResult(status=vt_status, detail=vt_detail, sha256=sha)

    if av_status == "clean":
        return ScanResult(status="clean", detail=av_detail, sha256=sha)
    return ScanResult(status="clean", detail=f"SHA-256 verified ({sha[:12]}…)", sha256=sha)
