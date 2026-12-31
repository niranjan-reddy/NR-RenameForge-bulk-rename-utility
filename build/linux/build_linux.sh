#!/bin/sh
set -eu

ROOT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd)
PYTHON=${PYTHON:-python3}
VERSION=1.0.0
cd "$ROOT_DIR"
command -v dpkg-deb >/dev/null 2>&1 || {
    printf '%s\n' "dpkg-deb is required to build the Debian package." >&2
    exit 1
}
"$PYTHON" build/make_icon.py
"$PYTHON" -m PyInstaller --noconfirm --clean \
    --distpath "$ROOT_DIR/dist" \
    --workpath "$ROOT_DIR/build/pyinstaller/linux" \
    "$ROOT_DIR/build/linux/RenameForge-linux.spec"

DIST_DIR="$ROOT_DIR/dist"
APP_DIR="$DIST_DIR/RenameForge"
if [ ! -x "$APP_DIR/RenameForge" ]; then
    printf '%s\n' "PyInstaller did not produce the expected onedir executable." >&2
    exit 1
fi

STAGING_DIR=$(mktemp -d "$DIST_DIR/renameforge-deb.XXXXXX")
trap 'rm -rf "$STAGING_DIR"' EXIT HUP INT TERM
mkdir -p \
    "$STAGING_DIR/DEBIAN" \
    "$STAGING_DIR/usr/bin" \
    "$STAGING_DIR/usr/lib/renameforge" \
    "$STAGING_DIR/usr/share/applications" \
    "$STAGING_DIR/usr/share/doc/renameforge" \
    "$STAGING_DIR/usr/share/icons/hicolor/256x256/apps"
cp -a "$APP_DIR/." "$STAGING_DIR/usr/lib/renameforge/"
ln -s ../lib/renameforge/RenameForge "$STAGING_DIR/usr/bin/renameforge"
install -m 0644 "$ROOT_DIR/build/linux/renameforge.desktop" \
    "$STAGING_DIR/usr/share/applications/renameforge.desktop"
install -m 0644 "$ROOT_DIR/EULA.md" "$ROOT_DIR/LICENSE" \
    "$STAGING_DIR/usr/share/doc/renameforge/"
install -m 0644 "$ROOT_DIR/build/linux/renameforge.png" \
    "$STAGING_DIR/usr/share/icons/hicolor/256x256/apps/renameforge.png"

ARCHITECTURE=$(dpkg --print-architecture)
sed "s/^Architecture: all$/Architecture: $ARCHITECTURE/" \
    "$ROOT_DIR/build/linux/control" > "$STAGING_DIR/DEBIAN/control"
DEB_PATH="$DIST_DIR/RenameForge-${VERSION}-${ARCHITECTURE}.deb"
dpkg-deb --root-owner-group --build "$STAGING_DIR" "$DEB_PATH"
tar -C "$DIST_DIR" -czf "$DIST_DIR/RenameForge-${VERSION}-linux.tar.gz" \
    RenameForge \
    -C "$ROOT_DIR" build/linux/renameforge.desktop \
    build/linux/renameforge.png LICENSE EULA.md
printf 'Created %s and %s\n' "$DEB_PATH" \
    "$DIST_DIR/RenameForge-${VERSION}-linux.tar.gz"