#!/usr/bin/env bash
# Builds a GPG-signed static APT repository (ready for GitHub Pages) from one or more .deb packages.
# Usage:
#   APT_GPG_PRIVATE_KEY="..." bash scripts/build-apt-repo.sh [deb_file] [out_dir]
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DEB_FILE="${1:-$ROOT_DIR/dist/linux/zdm_3.0.0_amd64.deb}"
OUT_DIR="${2:-$ROOT_DIR/dist/apt-site}"
APT_DIR="$OUT_DIR/apt"
POOL_DIR="$APT_DIR/pool/main/z/zdm"
DIST_DIR="$APT_DIR/dists/stable"
BIN_DIR="$DIST_DIR/main/binary-amd64"

if [ ! -f "$DEB_FILE" ]; then
  echo "ERROR: .deb package not found: $DEB_FILE" >&2
  exit 1
fi

rm -rf "$OUT_DIR"
mkdir -p "$POOL_DIR" "$BIN_DIR"

cp "$DEB_FILE" "$POOL_DIR/"
cp "$ROOT_DIR/installer/linux/apt/zod-download-manager.gpg" "$APT_DIR/zod-download-manager.gpg"
cp "$ROOT_DIR/installer/linux/apt/zod-download-manager.asc" "$APT_DIR/zod-download-manager.asc"
cp "$ROOT_DIR/assets/logo.png" "$OUT_DIR/logo.png"

# Generate Packages and Packages.gz relative to $APT_DIR
(
  cd "$APT_DIR"
  dpkg-scanpackages --arch amd64 pool/main > "dists/stable/main/binary-amd64/Packages"
  gzip -9c "dists/stable/main/binary-amd64/Packages" > "dists/stable/main/binary-amd64/Packages.gz"
)

# Generate Release metadata file with MD5/SHA1/SHA256/SHA512 checksums
# Write outside $DIST_DIR first so apt-ftparchive does not hash Release itself
TMP_RELEASE="$(mktemp)"
(
  cd "$DIST_DIR"
  apt-ftparchive \
    -o APT::FTPArchive::Release::Origin="ZOD Download Manager" \
    -o APT::FTPArchive::Release::Label="ZOD Download Manager" \
    -o APT::FTPArchive::Release::Suite="stable" \
    -o APT::FTPArchive::Release::Codename="stable" \
    -o APT::FTPArchive::Release::Architectures="amd64" \
    -o APT::FTPArchive::Release::Components="main" \
    -o APT::FTPArchive::Release::Description="Official ZOD Download Manager APT Repository" \
    release . > "$TMP_RELEASE"
)
mv "$TMP_RELEASE" "$DIST_DIR/Release"

# Sign Release -> Release.gpg (detached) and InRelease (clearsigned)
if [ -n "${APT_GPG_PRIVATE_KEY:-}" ]; then
  TMP_GPG="$(mktemp -d)"
  chmod 700 "$TMP_GPG"
  trap 'rm -rf "$TMP_GPG"' EXIT

  printf '%s\n' "$APT_GPG_PRIVATE_KEY" | GNUPGHOME="$TMP_GPG" gpg --batch --import
  KEY_FPR="$(GNUPGHOME="$TMP_GPG" gpg --list-secret-keys --with-colons | awk -F: '/^fpr:/ {print $10; exit}')"

  GNUPGHOME="$TMP_GPG" gpg --batch --yes --digest-algo SHA512 --default-key "$KEY_FPR" \
    -abs -o "$DIST_DIR/Release.gpg" "$DIST_DIR/Release"
  GNUPGHOME="$TMP_GPG" gpg --batch --yes --digest-algo SHA512 --default-key "$KEY_FPR" \
    --clearsign -o "$DIST_DIR/InRelease" "$DIST_DIR/Release"

  # Verify signatures immediately against the committed public key
  GNUPGHOME="$TMP_GPG" gpg --no-default-keyring --keyring "$APT_DIR/zod-download-manager.gpg" \
    --verify "$DIST_DIR/Release.gpg" "$DIST_DIR/Release"
  GNUPGHOME="$TMP_GPG" gpg --no-default-keyring --keyring "$APT_DIR/zod-download-manager.gpg" \
    --verify "$DIST_DIR/InRelease"
  echo "==> Signed and verified APT Release + InRelease with key $KEY_FPR"
else
  echo "WARNING: APT_GPG_PRIVATE_KEY is not set; skipping Release signing." >&2
fi

# Prevent Jekyll from stripping dotfiles or interfering with GitHub Pages
touch "$OUT_DIR/.nojekyll"

# Landing page with copy-paste one-line APT setup for Zorin OS / Ubuntu / Debian
cat > "$OUT_DIR/index.html" <<'EOF'
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <title>ZOD Download Manager — Official APT Repository</title>
  <style>
    body{margin:0;padding:36px 20px;font:15px/1.6 system-ui,-apple-system,Segoe UI,Roboto,sans-serif;background:#0c0718;color:#f3efff}
    .wrap{max-width:760px;margin:auto;background:rgba(255,255,255,.06);border:1px solid rgba(255,255,255,.14);border-radius:18px;padding:28px;backdrop-filter:blur(16px)}
    .hdr{display:flex;align-items:center;gap:14px;margin-bottom:14px}
    .hdr img{width:54px;height:54px;object-fit:contain}
    h1{margin:0;font-size:24px}
    p{color:#cfc5e8}
    pre{background:#120b24;border:1px solid rgba(255,255,255,.12);border-radius:12px;padding:14px 16px;overflow-x:auto;color:#b8f3ff;font-size:13px}
    a{color:#c084fc}
  </style>
</head>
<body>
  <div class="wrap">
    <div class="hdr">
      <img src="logo.png" alt="ZOD Download Manager">
      <div>
        <h1>ZOD Download Manager — Official APT Repository</h1>
        <small>Zorin OS · Ubuntu · Debian · Linux Mint · Pop!_OS (amd64)</small>
      </div>
    </div>
    <p>Install ZOD Download Manager and receive automatic updates via <code>apt upgrade</code> and Software Updater:</p>
    <pre>curl -fsSL https://zodlx216.github.io/zod-download-manager/apt/zod-download-manager.gpg | sudo tee /usr/share/keyrings/zod-download-manager.gpg &gt;/dev/null
echo "deb [arch=amd64 signed-by=/usr/share/keyrings/zod-download-manager.gpg] https://zodlx216.github.io/zod-download-manager/apt stable main" | sudo tee /etc/apt/sources.list.d/zod-download-manager.list &gt;/dev/null
sudo apt update &amp;&amp; sudo apt install zdm</pre>
    <p>Project home &amp; all downloads: <a href="https://github.com/zodlx216/zod-download-manager">github.com/zodlx216/zod-download-manager</a></p>
  </div>
</body>
</html>
EOF

echo "==> Built APT repository in $OUT_DIR"
find "$OUT_DIR" -maxdepth 5 -type f | sort
