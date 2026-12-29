#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BIN_DIR="$ROOT_DIR/bin"
mkdir -p "$BIN_DIR"

echo "==> [1/5] Building Rust native core (zdm-core)..."
(
  cd "$ROOT_DIR/core-rust"
  cargo test
  cargo build --release
)
cp "$ROOT_DIR/core-rust/target/release/zdm-core" "$BIN_DIR/zdm-core"
chmod +x "$BIN_DIR/zdm-core"

echo "==> [2/5] Compiling C native launcher & standalone desktop GUI..."
gcc -O2 -Wall -Wextra -Werror "$ROOT_DIR/native-c/zdm_launcher.c" -o "$BIN_DIR/zdm-launcher"
if command -v pkg-config >/dev/null 2>&1 && pkg-config --exists gtk+-3.0 webkit2gtk-4.1; then
  gcc -O2 -Wall -Wextra "$ROOT_DIR/desktop-native/zdm_desktop_linux.c" -o "$BIN_DIR/zdm-desktop" \
    $(pkg-config --cflags --libs gtk+-3.0 webkit2gtk-4.1)
  chmod +x "$BIN_DIR/zdm-desktop"
fi

echo "==> [3/5] Running Python backend & Rust-bridge integration tests..."
python3 -m py_compile "$ROOT_DIR/native-messaging/zdm_native_host.py"
(
  cd "$ROOT_DIR/backend-python"
  ZDM_CORE_BIN="$BIN_DIR/zdm-core" python3 -m unittest discover -v -p "test_*.py"
)

echo "==> [4/5] Running JavaScript syntax checks, Node unit tests & Browser Extensions build..."
node --check "$ROOT_DIR/frontend-web/js/i18n.js"
node --check "$ROOT_DIR/frontend-web/js/format.js"
node --check "$ROOT_DIR/frontend-web/js/api.js"
node --check "$ROOT_DIR/frontend-web/js/app.js"
node "$ROOT_DIR/frontend-web/test_format.mjs"
bash "$ROOT_DIR/scripts/build-extensions.sh"

echo "==> [5/5] Checking Kotlin companion (optional Gradle build)..."
if command -v gradle >/dev/null 2>&1; then
  if [[ "${BUILD_KOTLIN:-0}" == "1" ]]; then
    (cd "$ROOT_DIR/desktop-kotlin" && gradle build --no-daemon)
  elif (cd "$ROOT_DIR/desktop-kotlin" && gradle build --offline --no-daemon >/dev/null 2>&1); then
    echo "    Kotlin companion JAR built successfully (offline cache)."
  else
    echo "    Kotlin Gradle cache not warm (run BUILD_KOTLIN=1 bash scripts/build.sh when online)."
  fi
else
  echo "    gradle not installed in this environment; skipping Kotlin JAR build."
fi

echo "Build & tests completed successfully. Binaries placed in: $BIN_DIR"
