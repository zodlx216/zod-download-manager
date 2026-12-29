#!/usr/bin/env bash
# Install ZOD Download Manager (Polyglot Edition) for the current Linux/macOS user.
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
INSTALL_DIR="${HOME}/.local/share/zdm"
BIN_LINK="${HOME}/.local/bin/zdm"

"$ROOT_DIR/scripts/build.sh"

mkdir -p "$INSTALL_DIR" "${HOME}/.local/bin"
cp -R "$ROOT_DIR/bin" "$ROOT_DIR/backend-python" "$ROOT_DIR/frontend-web" "$ROOT_DIR/assets" "$ROOT_DIR/scripts" "$ROOT_DIR/native-messaging" "$ROOT_DIR/extensions" "$ROOT_DIR/extension-js" "$ROOT_DIR/plugins" "$INSTALL_DIR/"
chmod +x "$INSTALL_DIR/scripts/zdm-cli.sh" "$INSTALL_DIR/native-messaging/zdm_native_host.py"
ln -sf "$INSTALL_DIR/scripts/zdm-cli.sh" "$BIN_LINK"

if [[ "$(uname -s)" == "Linux" ]]; then
  DESKTOP_DIR="${HOME}/.local/share/applications"
  mkdir -p "$DESKTOP_DIR" "${HOME}/.mozilla/native-messaging-hosts"
  cat > "$DESKTOP_DIR/zdm.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=ZOD Download Manager
Comment=High-speed multi-segment download manager
Exec=${BIN_LINK} start
Icon=${INSTALL_DIR}/assets/logo.png
Terminal=false
Categories=Network;FileTransfer;
EOF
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
fi

echo "Installed ZOD Download Manager to $INSTALL_DIR"
echo "Run: zdm start"
