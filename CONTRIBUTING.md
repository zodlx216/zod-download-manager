# Contributing to ZOD Download Manager

Thank you for your interest in contributing to **ZOD Download Manager (ZDM)**!

## Repository Layout

| Directory | Language | Purpose |
| --- | --- | --- |
| `core-rust/` | Rust | Native core (`zdm-core`): streaming `SHA-256`/`MD5`, segment planning, sanitization, atomic publishing, HTTP engine & rate limiter |
| `backend-python/` | Python 3.10+ | Local API server, protocol engines, SQLite WAL storage, rules, scheduler, safety shield & unit tests |
| `frontend-web/` | HTML / CSS / JS | Bilingual (`English LTR` & `Arabic RTL`) desktop web UI and format/i18n tests |
| `desktop-native/` | C / C++ | Standalone native desktop windows (GTK 3 + WebKit2GTK on Linux, Win32 + WebView2 on Windows) |
| `desktop-kotlin/` | Kotlin / Gradle | Optional system tray monitor & floating drop basket |
| `extensions/` | JavaScript (MV3) | Shared core + Chrome & Firefox manifests, icons, and Node test suite |
| `native-messaging/` | Python / JSON / Batch | Chrome, Edge, Brave & Firefox stdio Native Messaging host |
| `native-c/` | C | Zero-console Windows launcher (`ZDM.exe`) & Unix launcher |
| `plugins/` | Python | Extensible link-resolver plugins (`register()`) |
| `installer/` & `scripts/` | NSIS, Inno, RPM, DEB, Bash, PowerShell | Cross-platform build, test & packaging scripts |

## Development Setup & Testing

### Prerequisites
- **Rust** (`cargo`)
- **Python 3.10+**
- **Node.js 22+**
- **GCC** (plus `libgtk-3-dev` and `libwebkit2gtk-4.1-dev` on Linux for `zdm-desktop`)

### Run All Tests Locally

```bash
# Build Rust core + C launcher + Linux native GUI, and run all Rust, Python, JS & extension tests
bash scripts/build.sh
```

To run individual test suites:

```bash
# Rust unit tests
(cd core-rust && cargo test)

# Python backend & Rust-bridge integration tests
(cd backend-python && ZDM_CORE_BIN=../bin/zdm-core python3 -m unittest discover -v -p "test_*.py")

# Frontend JS tests
node frontend-web/test_format.mjs

# Chrome & Firefox extension unit & manifest tests
bash scripts/build-extensions.sh
```

## Pull Request Guidelines

1. Fork the repository and create a descriptive feature or bugfix branch from `main`.
2. Keep changes focused and add or update tests covering your change.
3. Ensure `bash scripts/build.sh` passes with zero errors before opening a pull request.
4. Preserve both **English (`LTR`)** and **Arabic (`RTL`)** parity when modifying UI strings or layouts.
5. Never commit build artifacts (`bin/`, `dist/`, `vendor/`, `core-rust/target/`) or secrets.
