"""Importers & Exporters: Copy-as-cURL parser, Batch URL Pattern expander, Metalink parser, and cURL/aria2 exporter."""

from __future__ import annotations

import re
import shlex
import urllib.parse
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field

PATTERN_RE = re.compile(r"\[([0-9]+)-([0-9]+)(?::([0-9]+))?\]|\[([a-zA-Z])-([a-zA-Z])\]")
MAX_EXPANDED_URLS = 500


@dataclass
class ParsedCurl:
    url: str
    headers: dict[str, str] = field(default_factory=dict)


def parse_curl_command(raw: str) -> ParsedCurl:
    """Parse a browser 'Copy as cURL' command (Bash or Windows CMD format) into URL + headers."""
    text = raw.strip()
    if not text:
        raise ValueError("paste a cURL command")

    # Normalize multiline continuations (Bash backslash-newline and Windows CMD caret-newline).
    text = re.sub(r"\\\r?\n", " ", text)
    text = re.sub(r"\^\r?\n", " ", text)
    # Handle Windows CMD escaped quotes ^" -> "
    if '^"' in text:
        text = text.replace('^"', '"').replace("^%", "%").replace("^&", "&").replace("^^", "^")

    try:
        tokens = shlex.split(text)
    except ValueError as exc:
        raise ValueError(f"could not parse cURL command: {exc}") from exc

    if not tokens:
        raise ValueError("empty cURL command")
    if tokens[0].lower() in ("curl", "curl.exe"):
        tokens = tokens[1:]

    url = ""
    headers: dict[str, str] = {}
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        if tok in ("-H", "--header") and i + 1 < len(tokens):
            hdr = tokens[i + 1]
            if ":" in hdr:
                k, v = hdr.split(":", 1)
                k = k.strip()
                v = v.strip()
                if k and k.lower() not in ("host", "content-length", "accept-encoding"):
                    headers[k] = v
            i += 2
        elif tok in ("-b", "--cookie") and i + 1 < len(tokens):
            headers["Cookie"] = tokens[i + 1].strip()
            i += 2
        elif tok in ("-e", "--referer") and i + 1 < len(tokens):
            headers["Referer"] = tokens[i + 1].strip()
            i += 2
        elif tok in ("-A", "--user-agent") and i + 1 < len(tokens):
            headers["User-Agent"] = tokens[i + 1].strip()
            i += 2
        elif tok == "--url" and i + 1 < len(tokens):
            url = tokens[i + 1].strip()
            i += 2
        elif tok in ("-X", "--request", "-o", "--output", "-d", "--data", "--data-raw", "--data-binary") and i + 1 < len(tokens):
            i += 2
        elif tok.startswith("-"):
            i += 1
        else:
            if not url and tok.lower().startswith(("http://", "https://", "ftp://", "ftps://")):
                url = tok
            i += 1

    if not url:
        raise ValueError("no http(s):// or ftp(s):// URL found in cURL command")
    return ParsedCurl(url=url, headers=headers)


def expand_url_pattern(template: str) -> list[str]:
    """Expand batch URL patterns like https://site/ep_[01-12].mp4 or [1-10:2] or [a-d]."""
    template = template.strip()
    if not template:
        return []
    match = PATTERN_RE.search(template)
    if not match:
        return [template]

    values: list[str] = []
    if match.group(1) is not None:
        start_s, end_s, step_s = match.group(1), match.group(2), match.group(3)
        start, end = int(start_s), int(end_s)
        step = max(1, int(step_s)) if step_s else 1
        width = len(start_s) if start_s.startswith("0") and len(start_s) > 1 else 0
        if start <= end:
            rng = range(start, end + 1, step)
        else:
            rng = range(start, end - 1, -step)
        for n in rng:
            values.append(str(n).zfill(width) if width else str(n))
            if len(values) >= MAX_EXPANDED_URLS:
                break
    else:
        c1, c2 = ord(match.group(4)), ord(match.group(5))
        step = 1 if c1 <= c2 else -1
        for code in range(c1, c2 + step, step):
            values.append(chr(code))
            if len(values) >= MAX_EXPANDED_URLS:
                break

    prefix = template[: match.start()]
    suffix = template[match.end() :]
    results: list[str] = []
    for val in values:
        for sub in expand_url_pattern(f"{prefix}{val}{suffix}"):
            results.append(sub)
            if len(results) >= MAX_EXPANDED_URLS:
                return results
    return results


def parse_metalink_xml(xml_text: str) -> list[dict[str, object]]:
    """Parse Metalink v3 (.metalink) or v4 (.meta4) XML into file entries with mirror URLs and hashes."""
    root = ET.fromstring(xml_text)
    entries: list[dict[str, object]] = []
    for elem in root.iter():
        tag = elem.tag.split("}")[-1].lower()
        if tag != "file":
            continue
        name = elem.attrib.get("name", "")
        urls: list[str] = []
        checksum = ""
        for child in elem.iter():
            ctag = child.tag.split("}")[-1].lower()
            text = (child.text or "").strip()
            if ctag == "url" and text.startswith(("http://", "https://", "ftp://")):
                urls.append(text)
            elif ctag == "hash" and text:
                htype = (child.attrib.get("type") or "").lower().replace("-", "")
                if htype in ("sha256", "sha512", "sha1", "md5"):
                    if not checksum or htype == "sha256":
                        checksum = f"{htype}:{text}" if htype != "sha256" else text
        if urls:
            entries.append({"name": name, "url": urls[0], "mirrors": urls[1:], "checksum": checksum})
    return entries


def export_as_curl(url: str, headers: dict[str, str] | None = None, name: str = "") -> str:
    parts = ["curl", "-L", shlex.quote(url)]
    for k, v in (headers or {}).items():
        parts.extend(["-H", shlex.quote(f"{k}: {v}")])
    if name:
        parts.extend(["-o", shlex.quote(name)])
    return " ".join(parts)


def normalize_url_for_dedup(raw: str) -> str:
    p = urllib.parse.urlsplit(raw.strip())
    return urllib.parse.urlunsplit((p.scheme.lower(), p.netloc.lower(), p.path, p.query, ""))
