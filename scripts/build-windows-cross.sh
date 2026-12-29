#!/usr/bin/env bash
# Cross-compiles standalone zero-prerequisite ZDM 3.0 for Windows from Linux:
#   - Rust native core (bin/zdm-core.exe)
#   - Native Win32 + WebView2 standalone desktop GUI (bin/zdm-desktop.exe + bin/WebView2Loader.dll)
#   - Native Win32 zero-console launcher (ZDM.exe + embedded icon)
#   - Official Python 3.12.8 Embeddable runtime (python-embed/, zero prerequisites!)
#   - NSIS bilingual setup wizard (dist/installer/ZDM-Setup-3.0.0.exe)
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DIST_WIN="$ROOT_DIR/dist/windows"
DIST_INST="$ROOT_DIR/dist/installer"
VENDOR_WIN="$ROOT_DIR/vendor/windows"
PY_VER="3.12.8"
PY_ZIP="$VENDOR_WIN/python-${PY_VER}-embed-amd64.zip"
WV2_NUPKG="$VENDOR_WIN/Microsoft.Web.WebView2.nupkg"
WV2_SDK="$VENDOR_WIN/webview2-sdk"

mkdir -p "$VENDOR_WIN" "$WV2_SDK"
rm -rf "$DIST_WIN" "$DIST_INST"
mkdir -p "$DIST_WIN/bin" "$DIST_WIN/python-embed" "$DIST_INST"

if [[ ! -f "$PY_ZIP" ]]; then
  echo "==> Downloading official Python ${PY_VER} Embeddable (amd64)..."
  curl -fsSL -o "$PY_ZIP" "https://www.python.org/ftp/python/${PY_VER}/python-${PY_VER}-embed-amd64.zip"
fi

if [[ ! -f "$WV2_SDK/WebView2.h" || ! -f "$WV2_SDK/WebView2Loader.dll" ]]; then
  if [[ ! -f "$WV2_NUPKG" ]]; then
    echo "==> Downloading Microsoft.Web.WebView2 SDK..."
    WV2_VER="$(curl -fsSL https://api.nuget.org/v3-flatcontainer/microsoft.web.webview2/index.json | jq -r '.versions | map(select(contains("-") | not)) | last')"
    curl -fsSL -o "$WV2_NUPKG" "https://api.nuget.org/v3-flatcontainer/microsoft.web.webview2/${WV2_VER}/microsoft.web.webview2.${WV2_VER}.nupkg"
  fi
  python3 - "$WV2_NUPKG" "$WV2_SDK" <<'PY'
import sys, zipfile
from pathlib import Path
out = Path(sys.argv[2])
with zipfile.ZipFile(sys.argv[1]) as zf:
    (out / "WebView2.h").write_bytes(zf.read("build/native/include/WebView2.h"))
    (out / "WebView2Loader.dll").write_bytes(zf.read("build/native/x64/WebView2Loader.dll"))
PY
fi

echo "==> [1/6] Cross-compiling Rust zdm-core.exe (x86_64-pc-windows-gnu)..."
(
  cd "$ROOT_DIR/core-rust"
  CARGO_TARGET_X86_64_PC_WINDOWS_GNU_LINKER=x86_64-w64-mingw32-gcc \
    cargo build --release --target x86_64-pc-windows-gnu
)
cp "$ROOT_DIR/core-rust/target/x86_64-pc-windows-gnu/release/zdm-core.exe" "$DIST_WIN/bin/zdm-core.exe"

echo "==> [2/6] Cross-compiling Windows C GUI launcher (ZDM.exe + embedded icon)..."
x86_64-w64-mingw32-windres -I "$ROOT_DIR/assets" "$ROOT_DIR/assets/zdm.rc" -O coff -o "$DIST_WIN/zdm_res.o"
x86_64-w64-mingw32-gcc -O2 -s -mwindows -Wall -Wextra \
  "$ROOT_DIR/native-c/zdm_launcher.c" "$DIST_WIN/zdm_res.o" \
  -o "$DIST_WIN/ZDM.exe"

echo "==> [3/6] Cross-compiling Windows native standalone desktop GUI (bin/zdm-desktop.exe + WebView2Loader.dll)..."
x86_64-w64-mingw32-g++ -O2 -s -mwindows -municode -std=c++17 -Wall -Wextra \
  -static-libgcc -static-libstdc++ \
  -I "$ROOT_DIR/desktop-native/mingw-compat" -isystem "$WV2_SDK" \
  "$ROOT_DIR/desktop-native/zdm_desktop_win.cpp" "$DIST_WIN/zdm_res.o" \
  -o "$DIST_WIN/bin/zdm-desktop.exe" -lole32 -lshell32 -lgdi32 -luser32 -luuid
cp "$WV2_SDK/WebView2Loader.dll" "$DIST_WIN/bin/WebView2Loader.dll"
rm -f "$DIST_WIN/zdm_res.o"

echo "==> [4/6] Unpacking & configuring standalone Python ${PY_VER} Embeddable (zero prerequisites)..."
python3 - "$PY_ZIP" "$DIST_WIN/python-embed" <<'PY'
import sys, zipfile
from pathlib import Path
dest = Path(sys.argv[2])
with zipfile.ZipFile(sys.argv[1]) as zf:
    zf.extractall(dest)
for pth in dest.glob("python*._pth"):
    pth.write_text("python312.zip\n.\n..\\backend-python\n..\\plugins\nimport site\n", encoding="utf-8")
print(f"[ZDM] Configured embedded Python runtime in {dest}")
PY

echo "==> [5/6] Staging Python backend, Web UI, plugins, extensions (Chrome & Firefox), Native Messaging, and assets..."
bash "$ROOT_DIR/scripts/build-extensions.sh"
cp -R "$ROOT_DIR/backend-python" "$DIST_WIN/"
rm -rf "$DIST_WIN/backend-python/__pycache__"
cp -R "$ROOT_DIR/frontend-web" "$DIST_WIN/"
cp -R "$ROOT_DIR/plugins" "$DIST_WIN/"
cp -R "$ROOT_DIR/extensions" "$DIST_WIN/"
cp -R "$ROOT_DIR/extension-js" "$DIST_WIN/"
cp -R "$ROOT_DIR/native-messaging" "$DIST_WIN/"
cp -R "$ROOT_DIR/assets" "$DIST_WIN/"

echo "==> [6/6] Compiling standalone Windows Setup Installer (ZDM-Setup-3.0.0.exe) via NSIS..."
makensis -V2 "$ROOT_DIR/installer/nsis/zdm.nsi"
ls -lh "$DIST_WIN/ZDM.exe" "$DIST_WIN/bin/zdm-core.exe" "$DIST_WIN/bin/zdm-desktop.exe" "$DIST_WIN/bin/WebView2Loader.dll" "$DIST_INST/ZDM-Setup-3.0.0.exe"
