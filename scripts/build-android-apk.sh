#!/usr/bin/env bash
# Compiles, aligns, signs, and verifies ZDM-Android-3.0.0.apk using the official Android SDK Build Tools.
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SDK="${ANDROID_HOME:-${ANDROID_SDK_ROOT:-/opt/android-sdk}}"
BT="$(ls -d "$SDK"/build-tools/* 2>/dev/null | sort -V | tail -n 1)"
PLATFORM_JAR="$(ls -d "$SDK"/platforms/android-*/android.jar 2>/dev/null | sort -V | tail -n 1)"

if [[ -z "$BT" || -z "$PLATFORM_JAR" ]]; then
  echo "Android SDK build-tools or platform android.jar not found under $SDK" >&2
  exit 1
fi
echo "==> Using Android SDK: build-tools=$(basename "$BT"), platform=$(basename "$(dirname "$PLATFORM_JAR")")"

APP_DIR="$ROOT_DIR/android/app/src/main"
BUILD_DIR="$ROOT_DIR/dist/android/build"
OUT_APK="$ROOT_DIR/dist/android/ZDM-Android-3.0.0.apk"
KEYSTORE="$ROOT_DIR/dist/android/zdm-release.jks"

rm -rf "$BUILD_DIR"
mkdir -p "$BUILD_DIR"/{res_flat,gen,obj,dex} "$ROOT_DIR/dist/android"

echo "==> [1/6] Syncing Android launcher icons & logo into Android assets..."
if python3 -c "import PIL" >/dev/null 2>&1; then
  python3 - "$ROOT_DIR/assets/logo.png" "$APP_DIR" <<'PY'
import sys
from pathlib import Path
from PIL import Image

logo = Path(sys.argv[1])
app_dir = Path(sys.argv[2])
im = Image.open(logo).convert("RGBA")

www_dir = app_dir / "assets/www"
www_dir.mkdir(parents=True, exist_ok=True)
im.resize((256, 256), Image.Resampling.LANCZOS).save(www_dir / "logo.png", format="PNG", optimize=True)

densities = {
    "mipmap-mdpi": 48,
    "mipmap-hdpi": 72,
    "mipmap-xhdpi": 96,
    "mipmap-xxhdpi": 144,
    "mipmap-xxxhdpi": 192,
}
for folder, sz in densities.items():
    d = app_dir / "res" / folder
    d.mkdir(parents=True, exist_ok=True)
    resized = im.resize((sz, sz), Image.Resampling.LANCZOS)
    resized.save(d / "ic_launcher.png", format="PNG", optimize=True)
    resized.save(d / "ic_launcher_round.png", format="PNG", optimize=True)
print("[ZDM Android] Generated all mipmap icons and assets/www/logo.png")
PY
else
  echo "[ZDM Android] Using pre-generated mipmap icons & assets/www/logo.png"
fi

echo "==> [2/6] Compiling Android resources with aapt2..."
"$BT/aapt2" compile --dir "$APP_DIR/res" -o "$BUILD_DIR/res_compiled.zip"
"$BT/aapt2" link \
  -I "$PLATFORM_JAR" \
  --manifest "$APP_DIR/AndroidManifest.xml" \
  -A "$APP_DIR/assets" \
  --java "$BUILD_DIR/gen" \
  -o "$BUILD_DIR/unsigned.apk" \
  "$BUILD_DIR/res_compiled.zip"

echo "==> [3/6] Compiling Java sources (API 35, target Java 11 bytecode)..."
javac --release 11 \
  -classpath "$PLATFORM_JAR" \
  -d "$BUILD_DIR/obj" \
  "$BUILD_DIR/gen/com/zod/zdm/R.java" \
  "$APP_DIR/java/com/zod/zdm/ZdmDownloadEngine.java" \
  "$APP_DIR/java/com/zod/zdm/MainActivity.java"

echo "==> [4/6] Converting bytecode to Dalvik DEX via d8..."
"$BT/d8" \
  --min-api 24 \
  --lib "$PLATFORM_JAR" \
  --output "$BUILD_DIR/dex" \
  $(find "$BUILD_DIR/obj" -name "*.class")

echo "==> [5/6] Packaging classes.dex & running zipalign..."
python3 - "$BUILD_DIR/unsigned.apk" "$BUILD_DIR/dex/classes.dex" <<'PY'
import sys, zipfile
with zipfile.ZipFile(sys.argv[1], "a", zipfile.ZIP_DEFLATED) as zf:
    zf.write(sys.argv[2], "classes.dex")
PY
"$BT/zipalign" -f -p 4 "$BUILD_DIR/unsigned.apk" "$BUILD_DIR/aligned.apk"

echo "==> [6/6] Signing APK (V2/V3 signature) & verifying..."
if [[ ! -f "$KEYSTORE" ]]; then
  keytool -genkeypair -v \
    -keystore "$KEYSTORE" \
    -storepass zdm300pass \
    -keypass zdm300pass \
    -alias zdm \
    -keyalg RSA -keysize 2048 -validity 10000 \
    -dname "CN=ZOD Download Manager, O=ZOD Software, L=Tunis, C=TN" >/dev/null 2>&1
fi
"$BT/apksigner" sign \
  --ks "$KEYSTORE" \
  --ks-pass pass:zdm300pass \
  --key-pass pass:zdm300pass \
  --ks-key-alias zdm \
  --out "$OUT_APK" \
  "$BUILD_DIR/aligned.apk"

"$BT/apksigner" verify --verbose "$OUT_APK"
"$BT/aapt2" dump badging "$OUT_APK" | sed -n '1,12p'
ls -lh "$OUT_APK"
