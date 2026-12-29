%global debug_package %{nil}
%global __brp_python_bytecompile %{nil}
%global _build_id_links none

Name:           zdm
Version:        3.0.0
Release:        1
Summary:        ZOD Download Manager - High-speed polyglot multi-segment download manager
License:        MIT
URL:            https://github.com/zodlx216/zod-download-manager
BuildArch:      x86_64
Requires:       python3 >= 3.10, curl, xdg-utils

%description
ZOD Download Manager (ZDM) is a modern, lightweight, multi-segment and
multi-protocol download manager combining a native Rust core engine with
Python/SQLite orchestration, an English/Arabic RTL web UI, Safety Shield
scanning, Automation Rules, Adaptive Gaming Mode, and Browser Auto-Capture.

%install
rm -rf %{buildroot}
mkdir -p %{buildroot}
cp -a %{_sourcedir}/stage/* %{buildroot}/

%files
/opt/zdm
/usr/bin/zdm
/usr/bin/zdm-core
/usr/bin/zdm-desktop
/usr/share/applications/zdm.desktop
/usr/share/icons/hicolor/256x256/apps/zdm.png
/usr/lib/systemd/user/zdm.service
/usr/lib/mozilla/native-messaging-hosts/com.zod.zdm.json
%config(noreplace) /etc/opt/chrome/native-messaging-hosts/com.zod.zdm.json
%config(noreplace) /etc/chromium/native-messaging-hosts/com.zod.zdm.json
%config(noreplace) /etc/opt/edge/native-messaging-hosts/com.zod.zdm.json

%post
command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database /usr/share/applications >/dev/null 2>&1 || true
command -v gtk-update-icon-cache >/dev/null 2>&1 && gtk-update-icon-cache -f -t /usr/share/icons/hicolor >/dev/null 2>&1 || true

%postun
command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database /usr/share/applications >/dev/null 2>&1 || true
command -v gtk-update-icon-cache >/dev/null 2>&1 && gtk-update-icon-cache -f -t /usr/share/icons/hicolor >/dev/null 2>&1 || true
