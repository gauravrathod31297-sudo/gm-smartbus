#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
KIND="${1:-}"
case "$KIND" in
  client_admin) APP_NAME='GM SmartBus Client Admin'; PACKAGE='gm-smartbus-client-admin';;
  super_admin) APP_NAME='GM SmartBus Super Admin'; PACKAGE='gm-smartbus-super-admin';;
  *) echo "Usage: $0 client_admin|super_admin" >&2; exit 2;;
esac
VERSION='0.1.5'
BUNDLE="$ROOT/apps/$KIND/build/linux/x64/release/bundle"
[[ -x "$BUNDLE/gm_smartbus_$KIND" ]] || { echo "Build the Linux release first" >&2; exit 1; }
STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT
APP_DIR="$STAGE/opt/gm-smartbus/$KIND"
mkdir -p "$APP_DIR" "$STAGE/usr/bin" "$STAGE/usr/share/applications" "$STAGE/usr/share/icons/hicolor/192x192/apps" "$STAGE/DEBIAN" "$ROOT/dist"
cp -a "$BUNDLE/." "$APP_DIR/"
icon="$ROOT/assets/${KIND/_/-}-512.png"
[[ -f "$icon" ]] || { echo "Generate the native admin icons first" >&2; exit 1; }
magick "$icon" -resize 192x192 "$STAGE/usr/share/icons/hicolor/192x192/apps/$PACKAGE.png"
cat > "$STAGE/usr/bin/$PACKAGE" <<LAUNCHER
#!/usr/bin/env bash
cd /opt/gm-smartbus/$KIND
exec ./gm_smartbus_$KIND "\$@"
LAUNCHER
chmod 755 "$STAGE/usr/bin/$PACKAGE"
cat > "$STAGE/usr/share/applications/$PACKAGE.desktop" <<DESKTOP
[Desktop Entry]
Version=1.0
Type=Application
Name=$APP_NAME
Exec=$PACKAGE
Icon=$PACKAGE
Categories=Office;Network;
Terminal=false
StartupNotify=true
DESKTOP
cat > "$STAGE/DEBIAN/control" <<CONTROL
Package: $PACKAGE
Version: $VERSION
Section: office
Priority: optional
Architecture: amd64
Maintainer: GM SmartBus <maintainer@example.com>
Depends: libgtk-3-0t64, libsecret-1-0
Description: Native GM SmartBus administration console
 $APP_NAME for company or platform operations.
CONTROL
dpkg-deb --build --root-owner-group "$STAGE" "$ROOT/dist/$PACKAGE-linux-$VERSION-amd64.deb"
