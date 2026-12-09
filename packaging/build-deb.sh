#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
VERSION="${1:-1.0}"
OUT="$ROOT/dist"
PKG="$(mktemp -d)/health-connect"
trap 'rm -rf "$(dirname "$PKG")"' EXIT

mkdir -p "$PKG/DEBIAN" "$PKG/opt/health-connect" "$PKG/usr/bin" "$PKG/usr/share/applications" \
         "$PKG/usr/share/icons/hicolor/256x256/apps" "$PKG/usr/lib/systemd/user"

cp -r "$ROOT/desktop/healthconnect" "$ROOT/desktop/static" "$PKG/opt/health-connect/"
find "$PKG/opt/health-connect" -name __pycache__ -prune -exec rm -rf {} +
cp "$ROOT/desktop/healthconnect/icons/br.local.HealthConnect.png" "$PKG/usr/share/icons/hicolor/256x256/apps/"

for cmd in app ingest; do
  name="health-connect"; [ "$cmd" = ingest ] && name="health-connect-ingest"
  cat > "$PKG/usr/bin/$name" <<SH
#!/bin/sh
export HEALTH_CONNECT_HOME="\${XDG_DATA_HOME:-\$HOME/.local/share}/health-connect"
cd /opt/health-connect
exec python3 -m healthconnect.$cmd "\$@"
SH
  chmod 755 "$PKG/usr/bin/$name"
done

cat > "$PKG/usr/share/applications/br.local.HealthConnect.desktop" <<'DESK'
[Desktop Entry]
Type=Application
Name=Health Connect
Comment=Dados do relógio recebidos do celular pela rede Wi-Fi
Exec=health-connect
Icon=br.local.HealthConnect
Terminal=false
Categories=Utility;
StartupWMClass=br.local.HealthConnect
DESK

cat > "$PKG/usr/lib/systemd/user/health-connect-ingest.service" <<'UNIT'
[Unit]
Description=Health Connect: recebe os dados enviados pelo celular na rede local
After=network-online.target avahi-daemon.service

[Service]
ExecStart=/usr/bin/health-connect-ingest
Restart=on-failure
RestartSec=10

[Install]
WantedBy=default.target
UNIT

cat > "$PKG/DEBIAN/control" <<CTRL
Package: health-connect
Version: $VERSION
Section: utils
Priority: optional
Architecture: all
Depends: python3 (>= 3.11), python3-gi, gir1.2-gtk-4.0, gir1.2-adw-1, openssl, avahi-daemon, avahi-utils, iproute2
Maintainer: gustavojoner <gustavojoner@users.noreply.github.com>
Homepage: https://github.com/gustavojoner/health-connect
Description: Dados do relógio do Health Connect no computador
 Recebe pela rede Wi-Fi local os dados que o app Android Health Connect PC
 lê do Health Connect (passos, frequência cardíaca, sono, oxigênio e
 exercícios) e mostra os gráficos num app GTK. Sem nuvem.
CTRL

cat > "$PKG/DEBIAN/postinst" <<'POST'
#!/bin/sh
set -e
if [ "$1" = configure ]; then
  systemctl --global enable health-connect-ingest.service >/dev/null 2>&1 || true
  gtk-update-icon-cache -q /usr/share/icons/hicolor >/dev/null 2>&1 || true
  update-desktop-database -q /usr/share/applications >/dev/null 2>&1 || true
fi
POST

cat > "$PKG/DEBIAN/prerm" <<'PRE'
#!/bin/sh
set -e
if [ "$1" = remove ]; then
  systemctl --global disable health-connect-ingest.service >/dev/null 2>&1 || true
fi
PRE
chmod 755 "$PKG/DEBIAN/postinst" "$PKG/DEBIAN/prerm"

find "$PKG" -type d -exec chmod 755 {} +
find "$PKG/opt" "$PKG/usr/share" "$PKG/usr/lib" -type f -exec chmod 644 {} +

mkdir -p "$OUT"
dpkg-deb --root-owner-group -Zxz --build "$PKG" "$OUT/health-connect_${VERSION}_all.deb" >/dev/null
echo "$OUT/health-connect_${VERSION}_all.deb"
