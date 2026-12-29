# Changelog

All notable changes to **ZOD Download Manager (ZDM)** are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [3.0.0] - 2026-12-29

### Added
- **Polyglot Architecture:** Complete rewrite combining a zero-dependency **Rust** native core (`core-rust/`), **Python 3 + SQLite WAL** orchestrator (`backend-python/`), modular **JavaScript/HTML/CSS** bilingual UI (`frontend-web/`), **Kotlin** tray & floating drop-basket companion (`desktop-kotlin/`), and native **C/C++** launchers and desktop windows (`native-c/`, `desktop-native/`).
- **Native Standalone Desktop Windows:**
  - **Linux:** Compiled GTK 3 + WebKit2GTK 4.1 window (`bin/zdm-desktop`) with dark background (`#100020`), app icon, external link handoff, and automatic browser fallback.
  - **Windows:** Compiled Win32 + Windows 10/11 Dark Titlebar + Microsoft Edge WebView2 window (`bin/zdm-desktop.exe` + `WebView2Loader.dll`) with single-window focus/reuse (`WM_COPYDATA`) and automatic browser fallback.
- **Zero-Prerequisite Windows Packaging:** `ZDM-Setup-3.0.0.exe` (NSIS bilingual English/Arabic installer) now bundles official **Python 3.12.8 Embeddable (64-bit)**, `zdm-desktop.exe`, `WebView2Loader.dll`, Rust `zdm-core.exe`, `ZDM.exe`, plugins, and browser extensions.
- **Native Linux Distribution Packages:** Debian/Ubuntu/Mint (`.deb`), Fedora/RHEL/openSUSE (`.rpm`), and universal portable/rootless archive (`.tar.gz` with `./install-user.sh`), complete with desktop entries, icons, `systemd --user` service, and automatic browser Native Messaging registration.
- **Chrome & Firefox Manifest V3 Extensions (`extensions/`):**
  - Dedicated packages (`zdm-chrome-extension-3.0.0.zip` and `zdm-firefox-extension-3.0.0.xpi`) with fixed Extension IDs (`eklonbebhejplcekplamhlkkjbljbigo` for Chromium, `zdm-connector@zod-software.local` for Firefox) for zero-config Native Messaging (`com.zod.zdm`).
  - Auto-capture with min-size threshold, excluded domains, extension filters, site cookie/referer forwarding, page link grabber, right-click menus, live English/Arabic RTL popup, and token fallback mode.
- **High-Speed Engine & Protocols:** Up to 32 concurrent byte-range connections with dynamic work-stealing, multi-mirror & `.metalink`/`.meta4` instant failover, crash-safe SQLite WAL checkpoints, expired-link refresh (`403`), pre-flight disk space checks, `FTP`/`FTPS`, `SOCKS5`/`HTTP` proxy, `HLS (.m3u8)`, `MPEG-DASH (.mpd)`, and `.torrent`/`magnet:` support (BEP-19 WebSeed & `aria2c`).
- **Importers, Automation & Security:**
  - One-click `Copy as cURL` importer (Bash & Windows CMD) and batch URL pattern builder (`[01-24]`, `[a-z]`).
  - `IF → THEN` Automation Rules engine (move, Zip-Slip safe archive extraction, priority, defer, Telegram/Discord webhooks).
  - Safety Shield (Windows Defender / ClamAV + optional VirusTotal v3 SHA-256 lookup) and multi-hash verification (`MD5`, `SHA-1`, `SHA-256`, `SHA-512`).
  - Adaptive Gaming & Call Mode, Night Scheduler with post-queue sleep/shutdown, smart deduplication, 30-day Analytics dashboard (`CSV`/`JSON` export), PIN-protected Mobile PWA Remote, and Python Plugin System (`github_raw_plugin.py`, `dropbox_direct_plugin.py`).
- **Docker & Headless Server Support:** Multi-stage `Dockerfile`, `docker-compose.yml`, `--no-idle-exit`, `--downloads`, and fixed-port `ZDM_LAN_PORT` support for servers and NAS devices.
- **CI/CD Automation:** GitHub Actions workflow (`.github/workflows/ci-release.yml`) testing Ubuntu, macOS, Windows, Kotlin JAR, Linux packages, and automated GitHub Release publishing with `SHA256SUMS.txt`.
