#!/usr/bin/env bash
# Rootless user installer for the portable ZDM Linux .tar.gz package (no compiler required).
set -euo pipefail

SRC_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
INSTALL_DIR="${HOME}/.local/share/zdm"
BIN_DIR="${HOME}/.local/bin"
DESKTOP_DIR="${HOME}/.local/share/applications"
ICON_DIR="${HOME}/.local/share/icons/hicolor/256x256/apps"
SYSTEMD_DIR="${HOME}/.config/systemd/user"

mkdir -p "$INSTALL_DIR" "$BIN_DIR" "$DESKTOP_DIR" "$ICON_DIR" "$SYSTEMD_DIR" "${HOME}/.mozilla/native-messaging-hosts"
cp -R "$SRC_DIR/bin" "$SRC_DIR/backend-python" "$SRC_DIR/frontend-web" "$SRC_DIR/plugins" \
      "$SRC_DIR/extensions" "$SRC_DIR/extension-js" "$SRC_DIR/native-messaging" "$SRC_DIR/assets" "$SRC_DIR/scripts" \
      "$INSTALL_DIR/"

chmod +x "$INSTALL_DIR/bin/zdm-core" "$INSTALL_DIR/bin/zdm-launcher" \
         "$INSTALL_DIR/scripts/zdm-cli.sh" "$INSTALL_DIR/native-messaging/zdm_native_host.py"
[[ -f "$INSTALL_DIR/bin/zdm-desktop" ]] && chmod +x "$INSTALL_DIR/bin/zdm-desktop"

ln -sf "$INSTALL_DIR/scripts/zdm-cli.sh" "$BIN_DIR/zdm"
ln -sf "$INSTALL_DIR/bin/zdm-core" "$BIN_DIR/zdm-core"
[[ -f "$INSTALL_DIR/bin/zdm-desktop" ]] && ln -sf "$INSTALL_DIR/bin/zdm-desktop" "$BIN_DIR/zdm-desktop"
cp "$INSTALL_DIR/assets/logo.png" "$ICON_DIR/zdm.png"

sed "s|Exec=/usr/bin/zdm start|Exec=${BIN_DIR}/zdm start|g" "$SRC_DIR/zdm.desktop" > "$DESKTOP_DIR/zdm.desktop"
sed "s|ExecStart=/usr/bin/zdm start --no-window|ExecStart=${BIN_DIR}/zdm start --no-window|g" "$SRC_DIR/zdm.service" > "$SYSTEMD_DIR/zdm.service"

cat > "${HOME}/.mozilla/native-messaging-hosts/com.zod.zdm.json" <<EOF
{
  "name": "com.zod.zdm",
  "description": "ZOD Download Manager Native Messaging Host (Firefox Linux)",
  "path": "${INSTALL_DIR}/native-messaging/zdm_native_host.py",
  "type": "stdio",
  "allowed_extensions": [
    "zdm-connector@zod-software.local"
  ]
}
EOF

for nm_dir in \
  "${HOME}/.config/google-chrome/NativeMessagingHosts" \
  "${HOME}/.config/chromium/NativeMessagingHosts" \
  "${HOME}/.config/microsoft-edge/NativeMessagingHosts" \
  "${HOME}/.config/BraveSoftware/Brave-Browser/NativeMessagingHosts"; do
  mkdir -p "$nm_dir"
  cat > "${nm_dir}/com.zod.zdm.json" <<EOF
{
  "name": "com.zod.zdm",
  "description": "ZOD Download Manager Native Messaging Host (Chromium Linux)",
  "path": "${INSTALL_DIR}/native-messaging/zdm_native_host.py",
  "type": "stdio",
  "allowed_origins": [
    "chrome-extension://eklonbebhejplcekplamhlkkjbljbigo/"
  ]
}
EOF
done

echo "ZOD Download Manager 3.0 installed to $INSTALL_DIR"
echo "Run: ${BIN_DIR}/zdm start"
echo "Optional background daemon: systemctl --user enable --now zdm"
