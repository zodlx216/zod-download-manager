#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VERSION="3.0.0"
SHARED="$ROOT/extensions/shared"
CHROME_DIR="$ROOT/extensions/chrome"
FIREFOX_DIR="$ROOT/extensions/firefox"
OUT_DIR="$ROOT/dist/extensions"

echo "[ZDM] Syncing shared extension files into Chrome & Firefox directories..."
for f in helpers.js background.js popup.html popup.css popup.js; do
  cp "$SHARED/$f" "$CHROME_DIR/$f"
  cp "$SHARED/$f" "$FIREFOX_DIR/$f"
done

echo "[ZDM] Syntax-checking JavaScript files..."
node --check "$SHARED/helpers.js"
node --check "$SHARED/background.js"
node --check "$SHARED/popup.js"

echo "[ZDM] Running extension test suite..."
node "$ROOT/extensions/test_extensions.mjs"

echo "[ZDM] Packaging Chrome (.zip) and Firefox (.xpi) extensions..."
mkdir -p "$OUT_DIR"
rm -f "$OUT_DIR/zdm-chrome-extension-${VERSION}.zip" "$OUT_DIR/zdm-firefox-extension-${VERSION}.xpi"

python3 - "$CHROME_DIR" "$OUT_DIR/zdm-chrome-extension-${VERSION}.zip" <<'PY'
import os, sys, zipfile
src, out = sys.argv[1], sys.argv[2]
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
    for root, _, files in os.walk(src):
        for fn in sorted(files):
            full = os.path.join(root, fn)
            rel = os.path.relpath(full, src)
            zf.write(full, rel)
print(f"[ZDM] Built {out}")
PY

python3 - "$FIREFOX_DIR" "$OUT_DIR/zdm-firefox-extension-${VERSION}.xpi" <<'PY'
import os, sys, zipfile
src, out = sys.argv[1], sys.argv[2]
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
    for root, _, files in os.walk(src):
        for fn in sorted(files):
            full = os.path.join(root, fn)
            rel = os.path.relpath(full, src)
            zf.write(full, rel)
print(f"[ZDM] Built {out}")
PY

ls -lh "$OUT_DIR"
