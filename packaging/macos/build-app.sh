#!/bin/sh
# Builds GoveeHome.app and GoveeHome-<version>.dmg.
#
# The app uses GTK 4 and libadwaita from Homebrew, it does not carry its own
# copy. Install them once:
#
#   brew install python gtk4 libadwaita pygobject3 adwaita-icon-theme numpy pillow
#
# Run from the repository folder: sh packaging/macos/build-app.sh
# The .dmg is made with hdiutil, so that part only works on a Mac.
set -eu

ROOT=$(cd "$(dirname "$0")/../.." && pwd)
VERSION=$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$ROOT/goveehome/__init__.py")
OUT="$ROOT/dist"
APP="$OUT/GoveeHome.app"

rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources/app"
cp -R "$ROOT/goveehome" "$APP/Contents/Resources/app/"
find "$APP" -name __pycache__ -type d -prune -exec rm -rf {} +

cat > "$APP/Contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>CFBundleName</key><string>GoveeHome</string>
    <key>CFBundleDisplayName</key><string>GoveeHome</string>
    <key>CFBundleIdentifier</key><string>io.github.vanquish1905.GoveeHome</string>
    <key>CFBundleVersion</key><string>$VERSION</string>
    <key>CFBundleShortVersionString</key><string>$VERSION</string>
    <key>CFBundleExecutable</key><string>GoveeHome</string>
    <key>CFBundleIconFile</key><string>GoveeHome</string>
    <key>CFBundlePackageType</key><string>APPL</string>
    <key>LSMinimumSystemVersion</key><string>12.0</string>
    <key>NSHighResolutionCapable</key><true/>
    <key>NSMicrophoneUsageDescription</key><string>Music sync listens to the sound to light your lamps to the beat.</string>
    <key>NSLocalNetworkUsageDescription</key><string>GoveeHome finds and controls your Govee lights on the local network.</string>
    <key>NSBluetoothAlwaysUsageDescription</key><string>GoveeHome can control Govee lights over Bluetooth.</string>
</dict>
</plist>
PLIST

cat > "$APP/Contents/MacOS/GoveeHome" <<'RUN'
#!/bin/sh
# Starts GoveeHome with the Python and GTK from Homebrew.
HERE=$(cd "$(dirname "$0")" && pwd)
for prefix in /opt/homebrew /usr/local; do
    if [ -x "$prefix/bin/python3" ] && "$prefix/bin/python3" -c "import gi" 2>/dev/null; then
        export PATH="$prefix/bin:$PATH"
        export XDG_DATA_DIRS="$prefix/share${XDG_DATA_DIRS:+:$XDG_DATA_DIRS}"
        export PYTHONPATH="$HERE/../Resources/app"
        export GOVEEHOME_BUNDLE="$HERE/GoveeHome"
        exec "$prefix/bin/python3" -m goveehome "$@"
    fi
done
osascript -e 'display dialog "GoveeHome needs GTK from Homebrew. Open Terminal and run:\n\nbrew install python gtk4 libadwaita pygobject3 adwaita-icon-theme numpy pillow" with title "GoveeHome" buttons {"OK"} default button 1 with icon caution'
exit 1
RUN
chmod +x "$APP/Contents/MacOS/GoveeHome"

# Icon
if command -v rsvg-convert >/dev/null && command -v iconutil >/dev/null; then
    SET="$OUT/GoveeHome.iconset"
    rm -rf "$SET" && mkdir -p "$SET"
    SVG="$ROOT/data/icons/io.github.vanquish1905.GoveeHome.svg"
    for s in 16 32 128 256 512; do
        rsvg-convert -w $s -h $s -o "$SET/icon_${s}x${s}.png" "$SVG"
        rsvg-convert -w $((s * 2)) -h $((s * 2)) -o "$SET/icon_${s}x${s}@2x.png" "$SVG"
    done
    iconutil -c icns -o "$APP/Contents/Resources/GoveeHome.icns" "$SET"
    rm -rf "$SET"
fi

echo "built $APP"

if command -v hdiutil >/dev/null; then
    DMG="$OUT/GoveeHome-$VERSION.dmg"
    rm -f "$DMG"
    STAGE="$OUT/dmg"
    rm -rf "$STAGE" && mkdir -p "$STAGE"
    cp -R "$APP" "$STAGE/"
    ln -s /Applications "$STAGE/Applications"
    hdiutil create -volname "GoveeHome $VERSION" -srcfolder "$STAGE" -ov -format UDZO "$DMG"
    rm -rf "$STAGE"
    echo "built $DMG"
fi
