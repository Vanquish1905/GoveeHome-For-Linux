#!/bin/sh
# Builds dist/GoveeHome-<version>.flatpak, a single file that installs with
#   flatpak install --user GoveeHome-<version>.flatpak
# or a double click in GNOME Software / KDE Discover.
#
# Needs flatpak and flatpak-builder. The GNOME runtime comes from Flathub:
#   flatpak remote-add --user --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo
#   flatpak install --user flathub org.gnome.Sdk//51 org.gnome.Platform//51
set -eu

ROOT=$(cd "$(dirname "$0")/../.." && pwd)
APP=io.github.vanquish1905.GoveeHome
VERSION=$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$ROOT/goveehome/__init__.py")
WORK="$ROOT/build/flatpak"
OUT="$ROOT/dist/GoveeHome-$VERSION.flatpak"

mkdir -p "$WORK" "$ROOT/dist"
cd "$ROOT"
flatpak-builder --user --force-clean --disable-rofiles-fuse \
    --state-dir="$WORK/state" --repo="$WORK/repo" \
    "$WORK/app" "packaging/flatpak/$APP.yml"
flatpak build-bundle --runtime-repo=https://dl.flathub.org/repo/flathub.flatpakrepo \
    "$WORK/repo" "$OUT" "$APP"
echo "built $OUT ($(du -h "$OUT" | cut -f1))"
