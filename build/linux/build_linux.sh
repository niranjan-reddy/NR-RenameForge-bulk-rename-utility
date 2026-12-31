#!/bin/sh
set -eu

ROOT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd)
PYTHON=${PYTHON:-python3}
cd "$ROOT_DIR"
command -v dpkg-deb >/dev/null 2>&1 || {
    printf '%s\n' "dpkg-deb is required to build the Debian package." >&2
    exit 1
}
"$PYTHON" -m PyInstaller --noconfirm --clean "$ROOT_DIR/RenameForge.spec"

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
    "$STAGING_DIR/usr/share/doc/renameforge"
cp -a "$APP_DIR/." "$STAGING_DIR/usr/lib/renameforge/"
ln -s ../lib/renameforge/RenameForge "$STAGING_DIR/usr/bin/renameforge"
install -m 0644 "$ROOT_DIR/build/linux/renameforge.desktop" \
    "$STAGING_DIR/usr/share/applications/renameforge.desktop"
install -m 0644 "$ROOT_DIR/EULA.md" "$ROOT_DIR/LICENSE" \
    "$STAGING_DIR/usr/share/doc/renameforge/"

ARCHITECTURE=$(dpkg --print-architecture)
sed "s/^Architecture: all$/Architecture: $ARCHITECTURE/" \
    "$ROOT_DIR/build/linux/control" > "$STAGING_DIR/DEBIAN/control"
DEB_PATH="$DIST_DIR/RenameForge-0.1.0-${ARCHITECTURE}.deb"
dpkg-deb --root-owner-group --build "$STAGING_DIR" "$DEB_PATH"
tar -C "$DIST_DIR" -czf "$DIST_DIR/RenameForge-0.1.0-linux.tar.gz" \
    RenameForge \
    -C "$ROOT_DIR" build/linux/renameforge.desktop LICENSE EULA.md
printf 'Created %s and %s\n' "$DEB_PATH" \
    "$DIST_DIR/RenameForge-0.1.0-linux.tar.gz"