#!/bin/sh
# Builds dist/GoveeHome-<version>-macOS-<arch>.dmg: GoveeHome.app with its own
# Python, GTK and libadwaita, nothing else to install.
#
# Run on a Mac with Homebrew, from the repository folder:
#   brew install python gtk4 libadwaita pygobject3 adwaita-icon-theme librsvg
#   sh packaging/macos/build-app.sh
set -eu

ROOT=$(cd "$(dirname "$0")/../.." && pwd)
VERSION=$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$ROOT/goveehome/__init__.py")
ARCH=$(uname -m)
[ "$ARCH" = "x86_64" ] && ARCH=intel
[ "$ARCH" = "arm64" ] && ARCH=apple-silicon
BREW=$(brew --prefix)
WORK="$ROOT/build/macos"
OUT="$ROOT/dist"
mkdir -p "$WORK" "$OUT"

# Python with Homebrew's PyGObject, plus the packages from PyPI
"$BREW/bin/python3" -m venv --system-site-packages "$WORK/venv"
PY="$WORK/venv/bin/python"
"$PY" -m pip install --quiet --upgrade pip
"$PY" -m pip install --quiet pyinstaller numpy pillow mss soundcard bleak certifi

# Icon
SET="$WORK/GoveeHome.iconset"
rm -rf "$SET" && mkdir -p "$SET"
SVG="$ROOT/data/icons/io.github.vanquish1905.GoveeHome.svg"
for s in 16 32 128 256 512; do
    rsvg-convert -w $s -h $s -o "$SET/icon_${s}x${s}.png" "$SVG"
    rsvg-convert -w $((s * 2)) -h $((s * 2)) -o "$SET/icon_${s}x${s}@2x.png" "$SVG"
done
iconutil -c icns -o "$WORK/GoveeHome.icns" "$SET"

# The app
cd "$ROOT"
"$PY" -m PyInstaller --noconfirm --clean --distpath "$WORK/dist" --workpath "$WORK/pyi" \
    packaging/macos/GoveeHome.spec
APP="$WORK/dist/GoveeHome.app"

# Quick check that it starts
"$APP/Contents/MacOS/GoveeHome" --version

# The disk image, with a link to Applications to drag it onto
STAGE="$WORK/dmg"
rm -rf "$STAGE" && mkdir -p "$STAGE"
cp -R "$APP" "$STAGE/"
ln -s /Applications "$STAGE/Applications"
DMG="$OUT/GoveeHome-$VERSION-macOS-$ARCH.dmg"
rm -f "$DMG"
hdiutil create -volname "GoveeHome $VERSION" -srcfolder "$STAGE" -ov -format UDZO "$DMG"
echo "built $DMG"
