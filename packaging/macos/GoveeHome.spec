# PyInstaller recipe for GoveeHome.app. Run through packaging/macos/build-app.sh.
import re
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

ROOT = Path(SPECPATH).resolve().parent.parent
VERSION = re.search(r'__version__ = "(.*)"', (ROOT / "goveehome" / "__init__.py").read_text()).group(1)
APP_ID = "io.github.vanquish1905.GoveeHome"

a = Analysis(
    [str(ROOT / "packaging" / "macos" / "launch.py")],
    pathex=[str(ROOT)],
    datas=[
        (str(ROOT / "goveehome" / "ui" / "style.css"), "goveehome/ui"),
        (str(ROOT / "goveehome" / "ui" / "icons"), "goveehome/ui/icons"),
    ],
    hiddenimports=collect_submodules("goveehome") + ["mss.darwin"],
    hooksconfig={
        "gi": {
            "module-versions": {"Gtk": "4.0", "Gdk": "4.0", "Gsk": "4.0", "Adw": "1"},
            "icons": ["Adwaita", "hicolor"],
            "themes": [],
            "languages": ["en_US", "en_GB", "de"],
        },
    },
    # GStreamer is only used on Linux; the macOS app records sound with `soundcard`
    excludes=["tkinter", "gi.repository.Gst", "gi.repository.GstApp", "gi.repository.GstVideo",
              "gi.repository.GstAudio", "gi.repository.GstBase", "pytest"],
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="GoveeHome", console=False,
          argv_emulation=False, target_arch=None, codesign_identity=None)
coll = COLLECT(exe, a.binaries, a.datas, name="GoveeHome")
app = BUNDLE(
    coll,
    name="GoveeHome.app",
    icon=str(ROOT / "build" / "macos" / "GoveeHome.icns"),
    bundle_identifier=APP_ID,
    version=VERSION,
    info_plist={
        "CFBundleDisplayName": "GoveeHome",
        "CFBundleShortVersionString": VERSION,
        "CFBundleVersion": VERSION,
        "LSMinimumSystemVersion": "12.0",
        "NSHighResolutionCapable": True,
        "NSMicrophoneUsageDescription": "Music sync listens to the sound to light your lamps to the beat.",
        "NSLocalNetworkUsageDescription": "GoveeHome finds and controls your Govee lights on the local network.",
        "NSBluetoothAlwaysUsageDescription": "GoveeHome can control Govee lights over Bluetooth.",
        "NSScreenCaptureUsageDescription": "Screen sync reads the colours of your screen.",
    },
)
