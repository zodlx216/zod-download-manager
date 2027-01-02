#!/usr/bin/env bash
# Builds all 3 Linux distribution packages for ZOD Download Manager 3.0:
#   1) Debian/Ubuntu/Mint/Pop!_OS:  dist/linux/zdm_3.0.0_amd64.deb
#   2) Fedora/RHEL/Rocky/openSUSE:  dist/linux/zdm-3.0.0-1.x86_64.rpm
#   3) Universal Portable Linux:    dist/linux/zdm-3.0.0-linux-x86_64.tar.gz
set -euo pipefail

VERSION="3.0.0"
ARCH_DEB="amd64"
ARCH_RPM="x86_64"

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DIST_LINUX="$ROOT_DIR/dist/linux"
STAGE="$DIST_LINUX/stage"

echo "==> [1/5] Building native Linux Rust core (zdm-core), C launcher (zdm-launcher) & native desktop GUI (zdm-desktop)..."
mkdir -p "$ROOT_DIR/bin"
(
  cd "$ROOT_DIR/core-rust"
  cargo build --release
)
cp "$ROOT_DIR/core-rust/target/release/zdm-core" "$ROOT_DIR/bin/zdm-core"
gcc -O2 -Wall -Wextra -Werror "$ROOT_DIR/native-c/zdm_launcher.c" -o "$ROOT_DIR/bin/zdm-launcher"
gcc -O2 -Wall -Wextra "$ROOT_DIR/desktop-native/zdm_desktop_linux.c" -o "$ROOT_DIR/bin/zdm-desktop" \
  $(pkg-config --cflags --libs gtk+-3.0 webkit2gtk-4.1)
chmod +x "$ROOT_DIR/bin/zdm-core" "$ROOT_DIR/bin/zdm-launcher" "$ROOT_DIR/bin/zdm-desktop" \
         "$ROOT_DIR/scripts/zdm-cli.sh" "$ROOT_DIR/native-messaging/zdm_native_host.py"

echo "==> [2/5] Preparing FHS Linux root staging tree..."
bash "$ROOT_DIR/scripts/build-extensions.sh"
rm -rf "$DIST_LINUX"
mkdir -p \
  "$STAGE/opt/zdm" \
  "$STAGE/usr/bin" \
  "$STAGE/usr/share/applications" \
  "$STAGE/usr/share/icons/hicolor/256x256/apps" \
  "$STAGE/usr/lib/systemd/user" \
  "$STAGE/usr/lib/mozilla/native-messaging-hosts" \
  "$STAGE/etc/opt/chrome/native-messaging-hosts" \
  "$STAGE/etc/chromium/native-messaging-hosts" \
  "$STAGE/etc/opt/edge/native-messaging-hosts"

cp -R "$ROOT_DIR/bin" "$ROOT_DIR/backend-python" "$ROOT_DIR/frontend-web" "$ROOT_DIR/plugins" \
      "$ROOT_DIR/extensions" "$ROOT_DIR/extension-js" "$ROOT_DIR/native-messaging" "$ROOT_DIR/assets" "$ROOT_DIR/scripts" \
      "$ROOT_DIR/README.md" "$STAGE/opt/zdm/"
rm -f "$STAGE/opt/zdm/bin/zdm-desktop.exe" "$STAGE/opt/zdm/bin/zdm-core.exe" "$STAGE/opt/zdm/bin/WebView2Loader.dll"
rm -rf "$STAGE/opt/zdm/backend-python/__pycache__"

ln -sf /opt/zdm/scripts/zdm-cli.sh "$STAGE/usr/bin/zdm"
ln -sf /opt/zdm/bin/zdm-core "$STAGE/usr/bin/zdm-core"
ln -sf /opt/zdm/bin/zdm-desktop "$STAGE/usr/bin/zdm-desktop"
cp "$ROOT_DIR/installer/linux/zdm.desktop" "$STAGE/usr/share/applications/zdm.desktop"
cp "$ROOT_DIR/assets/logo.png" "$STAGE/usr/share/icons/hicolor/256x256/apps/zdm.png"
cp "$ROOT_DIR/installer/linux/zdm.service" "$STAGE/usr/lib/systemd/user/zdm.service"

for nm_dir in \
  "$STAGE/etc/opt/chrome/native-messaging-hosts" \
  "$STAGE/etc/chromium/native-messaging-hosts" \
  "$STAGE/etc/opt/edge/native-messaging-hosts"; do
  cp "$ROOT_DIR/installer/linux/com.zod.zdm.linux.json" "$nm_dir/com.zod.zdm.json"
done
cp "$ROOT_DIR/installer/linux/com.zod.zdm.firefox.linux.json" "$STAGE/usr/lib/mozilla/native-messaging-hosts/com.zod.zdm.json"

echo "==> [3/5] Building Debian/Ubuntu package (.deb)..."
DEB_ROOT="$DIST_LINUX/deb-build"
mkdir -p \
  "$DEB_ROOT/DEBIAN" \
  "$DEB_ROOT/etc/apt/sources.list.d" \
  "$DEB_ROOT/usr/share/keyrings" \
  "$DEB_ROOT/usr/share/metainfo"
cp -a "$STAGE/"* "$DEB_ROOT/"
install -m 0644 "$ROOT_DIR/installer/linux/apt/zod-download-manager.list" \
  "$DEB_ROOT/etc/apt/sources.list.d/zod-download-manager.list"
install -m 0644 "$ROOT_DIR/installer/linux/apt/zod-download-manager.gpg" \
  "$DEB_ROOT/usr/share/keyrings/zod-download-manager.gpg"
install -m 0644 "$ROOT_DIR/installer/linux/com.zod.zdm.metainfo.xml" \
  "$DEB_ROOT/usr/share/metainfo/com.zod.zdm.metainfo.xml"
INSTALLED_KB="$(du -sk "$DEB_ROOT/opt" "$DEB_ROOT/usr" "$DEB_ROOT/etc" | awk '{s+=$1} END {print s}')"

cat > "$DEB_ROOT/DEBIAN/control" <<EOF
Package: zdm
Version: ${VERSION}
Section: net
Priority: optional
Architecture: ${ARCH_DEB}
Installed-Size: ${INSTALLED_KB}
Depends: python3 (>= 3.10), curl, xdg-utils
Recommends: libwebkit2gtk-4.1-0, libgtk-3-0, ffmpeg, aria2
Homepage: https://github.com/zodlx216/zod-download-manager
Maintainer: ZOD Software <support@zod-software.local>
Description: ZOD Download Manager - High-speed polyglot download manager
 Next-generation multi-segment, multi-protocol download manager featuring
 a native Rust core, standalone GTK3/WebKit2GTK desktop window, dynamic
 work-stealing, multi-mirror failover, Safety Shield, Automation Rules,
 Gaming Mode, and English/Arabic UI.
EOF

cat > "$DEB_ROOT/DEBIAN/postinst" <<'EOF'
#!/bin/sh
set -e
command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database /usr/share/applications >/dev/null 2>&1 || true
command -v gtk-update-icon-cache >/dev/null 2>&1 && gtk-update-icon-cache -f -t /usr/share/icons/hicolor >/dev/null 2>&1 || true
exit 0
EOF

cat > "$DEB_ROOT/DEBIAN/postrm" <<'EOF'
#!/bin/sh
set -e
command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database /usr/share/applications >/dev/null 2>&1 || true
command -v gtk-update-icon-cache >/dev/null 2>&1 && gtk-update-icon-cache -f -t /usr/share/icons/hicolor >/dev/null 2>&1 || true
exit 0
EOF

chmod 0755 "$DEB_ROOT/DEBIAN/postinst" "$DEB_ROOT/DEBIAN/postrm"
dpkg-deb --root-owner-group --build "$DEB_ROOT" "$DIST_LINUX/zdm_${VERSION}_${ARCH_DEB}.deb"

echo "==> [4/5] Building Fedora/RHEL/openSUSE package (.rpm)..."
RPM_TOP="$DIST_LINUX/rpmbuild"
mkdir -p "$RPM_TOP"/{BUILD,RPMS,SOURCES,SPECS,SRPMS}
cp -a "$STAGE" "$RPM_TOP/SOURCES/stage"
cp "$ROOT_DIR/installer/linux/zdm.spec" "$RPM_TOP/SPECS/zdm.spec"
rpmbuild --define "_topdir $RPM_TOP" -bb "$RPM_TOP/SPECS/zdm.spec"
cp "$RPM_TOP/RPMS/${ARCH_RPM}/zdm-${VERSION}-1.${ARCH_RPM}.rpm" "$DIST_LINUX/zdm-${VERSION}-1.${ARCH_RPM}.rpm"

echo "==> [5/5] Building universal portable archive (.tar.gz)..."
TAR_DIR="$DIST_LINUX/zdm-${VERSION}-linux-${ARCH_RPM}"
mkdir -p "$TAR_DIR"
cp -R "$STAGE/opt/zdm/"* "$TAR_DIR/"
cp "$ROOT_DIR/installer/linux/zdm.desktop" "$TAR_DIR/zdm.desktop"
cp "$ROOT_DIR/installer/linux/zdm.service" "$TAR_DIR/zdm.service"
cp "$ROOT_DIR/installer/linux/install-tarball.sh" "$TAR_DIR/install-user.sh"
chmod +x "$TAR_DIR/install-user.sh"
ln -sf scripts/zdm-cli.sh "$TAR_DIR/zdm"

tar -C "$DIST_LINUX" -czf "$DIST_LINUX/zdm-${VERSION}-linux-${ARCH_RPM}.tar.gz" "zdm-${VERSION}-linux-${ARCH_RPM}"

rm -rf "$STAGE" "$DEB_ROOT" "$RPM_TOP" "$TAR_DIR"
ls -lh "$DIST_LINUX"
