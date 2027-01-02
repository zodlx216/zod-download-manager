# ZOD Download Manager

<p align="center">
  <img src="assets/logo.png" alt="ZOD Download Manager's logo" width="144">
</p>

<h3 align="center">Fast, modern, multi-protocol downloads. Free, forever.</h3>

<p align="center">
  <a href="https://github.com/zodlx216/zod-download-manager/releases/latest"><img src="https://img.shields.io/badge/Download%20for-Windows-803cff?style=flat-square&logo=data%3Aimage%2Fsvg%2Bxml%3Bbase64%2CPHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCAyNCAyNCIgZmlsbD0id2hpdGUiPjxwYXRoIGQ9Ik0yIDMuNWw4LjUtMS4ydjguMkgyek0xMS41IDIuMkwyMiAuOHY5LjdIMTEuNXpNMiAxMS41aDguNXY4LjJMMiAxOC41ek0xMS41IDExLjVIMjJ2OS43bC0xMC41LTEuNHoiLz48L3N2Zz4%3D" alt="Download for Windows" height="34"></a>
  <a href="https://github.com/zodlx216/zod-download-manager/releases/latest"><img src="https://img.shields.io/badge/Download%20for-Linux-803cff?style=flat-square&logo=linux&logoColor=white" alt="Download for Linux" height="34"></a>
  <a href="https://github.com/zodlx216/zod-download-manager/releases/latest/download/ZDM-Android-3.0.0.apk"><img src="https://img.shields.io/badge/Download%20for-Android-803cff?style=flat-square&logo=android&logoColor=white" alt="Download for Android" height="34"></a>
  <a href="#on-macos"><img src="https://img.shields.io/badge/Build%20for-macOS-803cff?style=flat-square&logo=apple&logoColor=white" alt="Build for macOS" height="34"></a>
</p>

<p align="center">
  🧩 <b>Browser extensions (Manifest V3):</b><br>
  <a href="https://github.com/zodlx216/zod-download-manager/releases/latest"><img src="https://img.shields.io/badge/Add%20to-Chrome-f0448b?style=flat-square&logo=googlechrome&logoColor=white" alt="Add to Chrome" height="34"></a>
  <a href="https://github.com/zodlx216/zod-download-manager/releases/latest"><img src="https://img.shields.io/badge/Add%20to-Firefox-f0448b?style=flat-square&logo=firefoxbrowser&logoColor=white" alt="Add to Firefox" height="34"></a><br>
  <sub>The Chrome extension also works in Edge, Brave, Opera, and Vivaldi (<a href="#browser-extensions">how to install</a>).</sub>
</p>

<p align="center">
  Windows (x64) · Linux (Ubuntu, Debian, Mint, Pop!_OS, Fedora, RHEL, openSUSE, Arch &amp; more; x86_64) · Android (APK, 7.0–15) · macOS (from source)<br>
  Liquid Glass UI (Light &amp; Dark Mode) · English (LTR) &amp; Arabic (RTL) · Rust + Python + JS + Kotlin + Java + C/C++ · no ads, no trial, no sign-up
</p>

<p align="center">
  <a href="https://github.com/zodlx216/zod-download-manager/releases/latest"><img src="https://img.shields.io/github/v/release/zodlx216/zod-download-manager?logo=github" alt="Latest release"></a>
  <a href="https://github.com/zodlx216/zod-download-manager/releases"><img src="https://img.shields.io/github/downloads/zodlx216/zod-download-manager/total?logo=github" alt="Downloads"></a>
  <a href="https://github.com/zodlx216/zod-download-manager/actions/workflows/ci-release.yml"><img src="https://img.shields.io/github/actions/workflow/status/zodlx216/zod-download-manager/ci-release.yml?logo=github&label=ci" alt="CI"></a>
  <a href="https://github.com/zodlx216/zod-download-manager/stargazers"><img src="https://img.shields.io/github/stars/zodlx216/zod-download-manager?logo=github" alt="GitHub stars"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/zodlx216/zod-download-manager" alt="MIT license"></a>
</p>

| 🚀 [Download](#download) | ⚡ [Why switch from IDM](#why-switch-from-idm) | 📱 [Android](#on-android) | 🧩 [Browser extensions](#browser-extensions) | 🛠️ [Build from source](#build-from-source) |
| --- | --- | --- | --- | --- |

---

## Why switch from IDM?

**Modern multi-segment speed, Liquid Glass Light & Dark UI, built-in automation and safety checks, cross-platform + Android support — and it costs nothing.**

| | ZOD Download Manager 3.0 | IDM |
| --- | --- | --- |
| **Price** | **Free, forever** | Paid, after a 30-day trial |
| **Ads, nag screens, sign-up** | **None** | Registration required |
| **Open source** | **Yes (MIT)** | No |
| **Platforms** | **Windows, Linux (`.deb`, `.rpm`, `.tar.gz`), Android (`.apk`), macOS** | Windows only |
| **Acceleration engine** | **Up to 32 connections + dynamic work-stealing + Rust native core** | Multi-segment HTTP (Windows-only engine) |
| **Multi-mirror failover** | **Built-in** (parallel mirrors & `.metalink` / `.meta4`) | Not built in |
| **Gaming & call bandwidth mode** | **Built-in adaptive throttling** (auto-detects Zoom, Discord, Teams, OBS, Steam…) | Manual speed limit only |
| **Notifications** | **Non-blocking toasts, OS notifications, audio chime & Telegram/Discord webhooks** | Classic Windows modal popups |
| **Protocols & media** | **HTTP/HTTPS, FTP/FTPS, SOCKS5/HTTP proxy, HLS (`.m3u8`), MPEG-DASH (`.mpd`), BitTorrent / Magnet** | HTTP/HTTPS, FTP, HLS/DASH (no BitTorrent/Magnet) |
| **Browser DevTools import** | **One-click `Copy as cURL` importer** (Bash & Windows CMD) | Manual site-login / header setup |
| **Safety & integrity** | **MD5 / SHA-1 / SHA-256 / SHA-512 auto-check + Safety Shield** (Defender / ClamAV + optional VirusTotal v3) | External antivirus executable hook only |
| **Automation rules** | **`IF → THEN` rules engine** (auto-move, Zip-Slip safe extract, priority, defer, webhook) | Basic category folder rules |
| **Mobile & Remote** | **Native Android APK + Built-in PIN-protected Mobile PWA** over local Wi-Fi | Not available |
| **Languages & UI** | **Liquid Glass UI (Light & Dark Mode), animated splash screen, floating tabs, English (`LTR`) & Arabic (`RTL`)** | Legacy Windows UI |
| **Plugins** | **Open Python plugin system** (`plugins/*.py`) | Closed |

Beyond splitting downloads across up to 32 concurrent byte-range connections, ZDM uses **dynamic work-stealing** so fast threads split remaining chunks from slower ones, **instant multi-mirror failover** when a server stalls or returns `503`, **SQLite WAL** crash-safe checkpoints, and a **native Rust core (`zdm-core`)** for high-speed streaming hashing and atomic file publishing.

---

## Download

<p align="center">
  <a href="https://github.com/zodlx216/zod-download-manager/releases/latest"><img src="https://img.shields.io/badge/Download%20for-Windows-803cff?style=flat-square&logo=data%3Aimage%2Fsvg%2Bxml%3Bbase64%2CPHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCAyNCAyNCIgZmlsbD0id2hpdGUiPjxwYXRoIGQ9Ik0yIDMuNWw4LjUtMS4ydjguMkgyek0xMS41IDIuMkwyMiAuOHY5LjdIMTEuNXpNMiAxMS41aDguNXY4LjJMMiAxOC41ek0xMS41IDExLjVIMjJ2OS43bC0xMC41LTEuNHoiLz48L3N2Zz4%3D" alt="Download for Windows" height="34"></a>
  <a href="https://github.com/zodlx216/zod-download-manager/releases/latest"><img src="https://img.shields.io/badge/Download%20for-Linux-803cff?style=flat-square&logo=linux&logoColor=white" alt="Download for Linux" height="34"></a>
  <a href="https://github.com/zodlx216/zod-download-manager/releases/latest/download/ZDM-Android-3.0.0.apk"><img src="https://img.shields.io/badge/Download%20for-Android-803cff?style=flat-square&logo=android&logoColor=white" alt="Download for Android" height="34"></a>
  <a href="#on-macos"><img src="https://img.shields.io/badge/Build%20for-macOS-803cff?style=flat-square&logo=apple&logoColor=white" alt="Build for macOS" height="34"></a>
</p>

### Windows

On the [latest release page](https://github.com/zodlx216/zod-download-manager/releases/latest), pick the file you need:

| File | Choose it when |
| --- | --- |
| **[`ZDM-Setup-3.0.0.exe`](https://github.com/zodlx216/zod-download-manager/releases/latest/download/ZDM-Setup-3.0.0.exe)** | **Recommended for Windows (zero prerequisites).** Bundles a standalone **Python 3.12.8 Embeddable** runtime (no Python install needed), native **Win32 + WebView2** desktop window (`zdm-desktop.exe` + `WebView2Loader.dll`), Liquid Glass Light/Dark UI, Rust `zdm-core.exe`, `ZDM.exe`, plugins, and Chrome/Firefox extensions, and registers Native Messaging for Chrome, Edge, and Firefox automatically. |
| **[`ZDM-Android-3.0.0.apk`](https://github.com/zodlx216/zod-download-manager/releases/latest/download/ZDM-Android-3.0.0.apk)** | Native **Android 7.0–15** app with Liquid Glass UI, animated logo splash screen, 5 bottom tabs, Light & Dark mode, multi-segment HTTP/HTTPS downloader, Share-sheet support, and Desktop PC Wi-Fi Remote sync. |
| [`zdm-chrome-extension-3.0.0.zip`](https://github.com/zodlx216/zod-download-manager/releases/latest/download/zdm-chrome-extension-3.0.0.zip) | You want to load the browser extension in Google Chrome, Edge, Brave, Opera, or Vivaldi. |
| [`zdm-firefox-extension-3.0.0.xpi`](https://github.com/zodlx216/zod-download-manager/releases/latest/download/zdm-firefox-extension-3.0.0.xpi) | You want to load the browser extension in Mozilla Firefox. |
| [`zod-download-manager-v3.zip`](https://github.com/zodlx216/zod-download-manager/releases/latest/download/zod-download-manager-v3.zip) | You want the complete source code (Rust, Python, JS, Kotlin, Java/Android, C/C++, installers, and tests). |
| [`SHA256SUMS.txt`](https://github.com/zodlx216/zod-download-manager/releases/latest/download/SHA256SUMS.txt) | You want to verify SHA-256 checksums for any downloaded package. |

> [!NOTE]
> Windows may display *"Windows protected your PC"* (SmartScreen) the first time you run `ZDM-Setup-3.0.0.exe` because this release is not code-signed. Click **More info**, then **Run anyway**.

### On Android

Install **[`ZDM-Android-3.0.0.apk`](https://github.com/zodlx216/zod-download-manager/releases/latest/download/ZDM-Android-3.0.0.apk)** directly on any Android 7.0+ (`minSdk 24`, `targetSdk 35`) phone or tablet:

* **Liquid Glass UI with Animated Splash Screen:** Displays the ZDM logo on launch before revealing a frosted glass interface with **Light Mode & Dark Mode** (automatically syncing Android's system status bar & navigation bar) and **Arabic (RTL) / English (LTR)** switching.
* **5 Floating Bottom Tabs:** `Downloads`, `Add` (single links, batch `[01-10]` patterns, and `Copy as cURL` URL extraction), `Active` (with live SVG speed graph), `PC Sync` (control Desktop ZDM over Wi-Fi), and `Settings`.
* **Native Multi-Segment Engine & Share Sheet:** Downloads files directly on your phone with up to 16 connections, Pause/Resume, SHA-256 calculation, completion notifications, and Android **Share → ZOD Download Manager** support.

### On Linux

ZDM ships native `x86_64` packages tested on Ubuntu 24.04 featuring a **native standalone GTK 3 + WebKit2GTK desktop window** (`zdm-desktop`, with automatic browser fallback on minimal systems), Liquid Glass Light & Dark UI, desktop menu entries, icons, an optional `systemd --user` background service, and automatic Native Messaging registration for Chrome, Chromium, Edge, Brave, and Firefox.

| File | For |
| --- | --- |
| **[`zdm_3.0.0_amd64.deb`](https://github.com/zodlx216/zod-download-manager/releases/latest/download/zdm_3.0.0_amd64.deb)** | Zorin OS, Ubuntu, Debian, Linux Mint, Pop!_OS, Kali: `sudo apt install ./zdm_3.0.0_amd64.deb` (includes the signed APT repository and GPG key for automatic updates) |
| **[`zdm-3.0.0-1.x86_64.rpm`](https://github.com/zodlx216/zod-download-manager/releases/latest/download/zdm-3.0.0-1.x86_64.rpm)** | Fedora, RHEL, Rocky Linux, AlmaLinux, openSUSE: `sudo dnf install ./zdm-3.0.0-1.x86_64.rpm` (or `sudo zypper install ./zdm-3.0.0-1.x86_64.rpm`) |
| **[`zdm-3.0.0-linux-x86_64.tar.gz`](https://github.com/zodlx216/zod-download-manager/releases/latest/download/zdm-3.0.0-linux-x86_64.tar.gz)** | Any Linux distribution (Arch, Manjaro, Gentoo, or rootless install): extract and run `./zdm start`, or run `./install-user.sh` to install under `~/.local` with desktop menu icon, systemd service, and user-level browser Native Messaging hosts. |

**Recommended on Zorin OS / Ubuntu / Debian — Install from the official GPG-signed APT repository** (enables automatic updates via `apt upgrade` and Software Updater):

```bash
curl -fsSL https://zodlx216.github.io/zod-download-manager/apt/zod-download-manager.gpg | sudo tee /usr/share/keyrings/zod-download-manager.gpg >/dev/null
echo "deb [arch=amd64 signed-by=/usr/share/keyrings/zod-download-manager.gpg] https://zodlx216.github.io/zod-download-manager/apt stable main" | sudo tee /etc/apt/sources.list.d/zod-download-manager.list >/dev/null
sudo apt update && sudo apt install zdm
```

Start ZDM from your application menu or terminal:

```bash
zdm start
```

Optional background daemon via `systemd`:

```bash
systemctl --user enable --now zdm
```

### On macOS

Prebuilt macOS `.dmg` bundles are not shipped yet. Install from source on macOS with Rust, Python 3.10+, Node.js, and a C compiler installed:

```bash
git clone https://github.com/zodlx216/zod-download-manager.git
cd zod-download-manager
bash scripts/install.sh
zdm start
```

### With Docker (Server / NAS)

Run ZDM headless on a home server or NAS with its PIN-protected Remote PWA exposed on port `8765`:

```bash
docker compose up -d
# Open http://<your-server-ip>:8765/remote (change ZDM_LAN_PIN in docker-compose.yml first)
```

---

## Browser extensions

ZDM ships dedicated **Manifest V3** extensions for Chromium browsers and Mozilla Firefox with zero-config **Native Messaging** (`com.zod.zdm`), automatic download interception, site cookie & referer forwarding, batch page link grabbing, right-click context menus, live toolbar speed/progress popup in **English (LTR)** and **Arabic (RTL)**, and an optional localhost token fallback mode.

| Browser | Package / Directory | Fixed Extension ID | How to install |
| --- | --- | --- | --- |
| **Chrome, Edge, Brave, Opera, Vivaldi** | `zdm-chrome-extension-3.0.0.zip` (`extensions/chrome/`) | `eklonbebhejplcekplamhlkkjbljbigo` | Unzip the archive, open `chrome://extensions` (or `edge://extensions`), enable **Developer mode**, click **Load unpacked**, and select the extracted folder. |
| **Mozilla Firefox** | `zdm-firefox-extension-3.0.0.xpi` (`extensions/firefox/`) | `zdm-connector@zod-software.local` | Open `about:debugging#/runtime/this-firefox` → **Load Temporary Add-on…** and choose the `.xpi` (or `extensions/firefox/manifest.json`). On Firefox Developer Edition / ESR / Nightly (with `xpinstall.signatures.required=false`), install permanently via `about:addons` → gear icon → **Install Add-on From File…**. |

Both Windows (`ZDM-Setup-3.0.0.exe`) and Linux (`.deb`, `.rpm`, and `.tar.gz`'s `./install-user.sh`) register the Native Messaging host automatically using the fixed IDs above, so the extension connects directly as **Connected (Native Host ✓)** with no manual configuration.

---

## Features

### High-speed download engine
* **Multi-segment acceleration & dynamic work-stealing:** Splits files across up to 32 concurrent byte-range connections and dynamically redistributes remaining ranges from slower threads to idle ones.
* **Multi-mirror & Metalink failover:** Accepts backup mirror URLs and `.metalink` / `.meta4` feeds, failing over immediately if a mirror drops or returns `503`.
* **Crash-safe resume & link refresh:** Stores segment state in SQLite (`WAL` mode) with `ETag` and `Last-Modified` validation. If a temporary download URL expires (`403`), use **Refresh Link** to resume with a fresh URL without losing downloaded bytes.
* **Pre-flight disk space check:** Verifies available free space before starting large downloads.

### Protocols & importers
* **`Copy as cURL` importer:** Paste any `Copy as cURL` command from Chrome, Edge, or Firefox DevTools (Bash or Windows CMD format) to import URLs, cookies, tokens, and headers automatically.
* **Batch URL pattern builder:** Expand sequential links such as `https://cdn.example.com/file_[01-24].pdf` or `[1-10:2]_[a-d]` with live preview.
* **Streaming media & torrents:** Built-in `HLS (.m3u8)` and `MPEG-DASH (.mpd)` downloaders (uses `ffmpeg` when installed for remuxing and optional `yt-dlp`), `FTP`/`FTPS` with resume, `SOCKS5`/`HTTP` proxy support, and `.torrent` / `magnet:` support via BEP-19 WebSeeds or optional `aria2c`.

### Security, automation & bandwidth control
* **Integrity verification:** Auto-detects `MD5`, `SHA-1`, `SHA-256`, and `SHA-512` checksums and verifies completed files via the native Rust core.
* **Safety Shield:** Scans completed files with Windows Defender or ClamAV when installed, plus optional VirusTotal v3 SHA-256 hash lookup.
* **Automation Rules (`IF → THEN`):** Match downloads by file extension, domain, or minimum size to auto-move files, safely extract `.zip` archives (with Zip-Slip traversal protection), adjust priority, defer, or notify Telegram/Discord webhooks.
* **Smart deduplication:** Detects duplicate links already in your queue or history before re-downloading.
* **Adaptive Gaming & Call Mode:** Manual toggle or automatic throttling when watched apps (`Zoom`, `Discord`, `Teams`, `OBS`, `Steam`, `CS2`, `Valorant`, etc.) are active.
* **Scheduler & post-queue actions:** Define active download time windows (including overnight windows like `23:00–06:00`) with independent speed caps and optional post-queue `Sleep` or `Shutdown`.

### Interface, remote & desktop companion
* **Bilingual Web UI:** Dark interface with instant **English (`LTR`)** and **Arabic (`RTL`)** switching, live SVG speed graph, per-segment progress bars, drag-and-drop URLs / `.txt` link lists, native OS folder picker, and clipboard link detection.
* **Mobile PWA Remote:** Enable PIN-protected LAN Remote to add, pause, resume, and monitor downloads from a phone browser on your local network.
* **Kotlin Desktop Companion (`desktop-kotlin/`):** System tray monitor, clipboard quick-add, and draggable floating drop basket.
* **Analytics & export:** 30-day download statistics dashboard with one-click `CSV` and `JSON` history export.

---

## Command-line interface & shortcuts

### CLI (`zdm`)

```bash
zdm start [--no-window]      # Start ZDM (or print local URL in headless mode)
zdm add <url> [folder]       # Queue a download from the terminal
zdm status                   # Print live JSON state and active engine
zdm clear                    # Clear completed entries from history (keeps files)
zdm show                     # Open or refocus the ZDM window
zdm stop                     # Gracefully shut down ZDM
```

### Keyboard shortcuts

| Shortcut | Action |
| --- | --- |
| `Ctrl + N` / `Cmd + N` | Open **Add URL** dialog (auto-fills clipboard link) |
| `Ctrl + A` / `Cmd + A` | Select all visible downloads |
| `Ctrl + Click` / `Cmd + Click` | Multi-select individual downloads |
| `Double-Click` | Open completed file (with executable/safety warning) |
| `Delete` | Remove selected downloads |
| `Escape` | Clear current selection |

---

## Plugins

Drop any `.py` file with a `register()` function into `plugins/` to add custom link resolvers, mirror discovery, or header injection without recompiling:

```python
def can_handle(url: str) -> bool:
    return url.startswith("https://example-host.com/share/")

def resolve(url: str) -> dict:
    return {
        "url": url.replace("/share/", "/direct/"),
        "headers": {"Referer": "https://example-host.com/"},
        "mirrors": [],
    }

def register() -> dict:
    return {
        "name": "Example Host Resolver",
        "version": "1.0",
        "description": "Resolves Example Host share links to direct downloads.",
        "can_handle": can_handle,
        "resolve": resolve,
    }
```

Two plugins ship enabled out of the box: `plugins/github_raw_plugin.py` and `plugins/dropbox_direct_plugin.py`.

---

## Architecture

ZDM uses a polyglot architecture where each component is written in the language best suited to its role:

```mermaid
flowchart LR
    UI["Web UI (JS / HTML / CSS)\nEnglish LTR & Arabic RTL"] -->|X-Token REST| PY
    EXT["Chrome & Firefox Extensions (MV3)\n+ Native Messaging Host"] -->|stdio JSON| PY
    KT["Desktop Tray & Drop Basket\n(Kotlin / JVM)"] -->|REST / LAN PIN| PY
    CLI["CLI & Installers\n(Bash / PowerShell / NSIS / Inno / RPM / DEB)"] --> PY
    C["Native Launcher\n(C / Win32 & POSIX)"] --> PY
    PY["Orchestrator & Protocol Engine\n(Python 3 + SQLite WAL)"] -->|JSON IPC| RS["Native Core Engine\n(Rust zdm-core)"]
    PY --> PLUG["Plugin System\n(plugins/*.py)"]
```

| Layer | Language | Directory | Responsibility |
| --- | --- | --- | --- |
| **Native Core** | Rust | `core-rust/` | Zero-dependency streaming `SHA-256` & `MD5`, filename sanitization, segment planning, atomic publishing, HTTP/1.1 engine & `Condvar` rate limiter |
| **Backend & Protocols** | Python 3 | `backend-python/` | Local HTTP API server, HTTPS/TLS, dynamic work-stealing, multi-mirror failover, FTP/FTPS, SOCKS5, HLS/DASH, Torrent, Safety Shield, Rules & Scheduler |
| **Persistence** | SQL (SQLite) | `backend-python/schema.sql` | Crash-safe WAL database for downloads, segments, settings, automation rules & daily analytics |
| **Web Interface** | JavaScript / HTML / CSS | `frontend-web/` | Modular UI with English LTR / Arabic RTL switching, live SVG speed graph & per-segment visualizer |
| **Browser Extensions** | JavaScript (MV3) + Python | `extensions/`, `native-messaging/` | Chrome & Firefox extensions, shared pure helpers, unit tests & stdio Native Messaging host |
| **Native Desktop Window** | C / C++ | `desktop-native/` | Standalone desktop GUI window without an external browser: GTK 3 + WebKit2GTK on Linux (`zdm-desktop`) and Win32 + Dark Titlebar + Edge WebView2 on Windows (`zdm-desktop.exe`) |
| **Desktop Companion** | Kotlin (JVM / Gradle KTS) | `desktop-kotlin/` | System tray monitor, clipboard quick-add & floating drop basket |
| **Native Launcher** | C | `native-c/` | Zero-console Windows launcher (`ZDM.exe` preferring bundled `python-embed\pythonw.exe`) & Unix launcher (`zdm-launcher`) |
| **Packaging & CI** | NSIS, Inno Setup, RPM, DEB, Bash, PowerShell, YAML | `installer/`, `scripts/`, `.github/` | Windows `.exe` installers, Linux `.deb` / `.rpm` / `.tar.gz` builders, extension packager & CI workflow |

---

## Security & privacy

* **Local-only API:** Binds exclusively to `127.0.0.1` on an ephemeral port, checks the HTTP `Host` header against DNS rebinding, enforces constant-time `X-Token` authentication (`hmac.compare_digest`), and restricts CORS preflight responses strictly to `chrome-extension://` and `moz-extension://` origins.
* **Zero telemetry:** No analytics, crash reports, or usage tracking leave your machine. History and stats stay locally in SQLite (`zdm.sqlite3`).
* **Hardened I/O & networking:** Blocks `HTTPS → HTTP` redirect downgrades, validates TLS certificates, sanitizes filenames against path traversal and Windows reserved device names (`CON`, `NUL`, `COM1`…), prevents Zip-Slip archive extraction attacks, and enforces single-instance locking at the OS level.

---

## Build from source

Prerequisites: **Rust (`cargo`)**, **Python 3.10+**, **Node.js 22+**, and **GCC** (plus `rpmbuild` for `.rpm`, `dpkg-deb` for `.deb`, and `mingw-w64` + `makensis` for cross-compiling Windows builds on Linux).

```bash
# Build Rust core + C launcher, run all Rust, Python, JS & extension tests, and package extensions
bash scripts/build.sh

# Build browser extensions only (.zip for Chrome, .xpi for Firefox)
bash scripts/build-extensions.sh

# Build Linux packages (.deb, .rpm, .tar.gz)
bash scripts/build-linux-packages.sh

# Cross-compile Windows binaries (ZDM.exe, zdm-core.exe) & NSIS ZDM-Setup-3.0.0.exe from Linux
bash scripts/build-windows-cross.sh
```

On native Windows (with optional embedded Python runtime & Inno Setup 6):

```powershell
.\scripts\build-windows.ps1 -BundlePython
```
