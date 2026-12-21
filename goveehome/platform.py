"""What differs between Linux, Windows and macOS.

* where settings are kept
* how the app starts with the computer
* opening a folder in the file manager
"""

from __future__ import annotations

import logging
import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

from goveehome import APP_ID

log = logging.getLogger(__name__)

WINDOWS = sys.platform == "win32"
MACOS = sys.platform == "darwin"
LINUX = not (WINDOWS or MACOS)

NAME = "Windows" if WINDOWS else "macOS" if MACOS else "Linux"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_VALUE = "GoveeHome"


def frozen() -> bool:
    """Running from the Windows installer or the macOS app bundle."""
    return bool(getattr(sys, "frozen", False) or os.environ.get("GOVEEHOME_BUNDLE"))


def flatpak() -> bool:
    """Running as a Flatpak."""
    return LINUX and (bool(os.environ.get("FLATPAK_ID")) or os.path.exists("/.flatpak-info"))


def _host_config() -> Path:
    # Inside a Flatpak XDG_CONFIG_HOME points into ~/.var/app; settings and the
    # autostart entry go to the real ~/.config (the Flatpak is allowed to), so a
    # Flatpak and a normal install share the same lights and presets.
    if flatpak():
        return Path.home() / ".config"
    return Path(os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config"))


def config_base() -> Path:
    if WINDOWS:
        return Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming") / "GoveeHome"
    if MACOS:
        return Path.home() / "Library" / "Application Support" / "GoveeHome"
    return _host_config() / "goveehome"


def app_overlay() -> Path:
    """Windows: where updates of the app code go (the install folder needs admin rights)."""
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    return Path(base) / "GoveeHome" / "app"


# starting with the computer ------------------------------------------------------------

def launch_command() -> list[str]:
    """The command that starts the app, the same after every update."""
    if flatpak():
        return ["flatpak", "run", APP_ID]
    bundle = os.environ.get("GOVEEHOME_BUNDLE")
    if bundle and Path(bundle).exists():
        return [bundle]                        # GoveeHome.exe or the .app's launcher
    if getattr(sys, "frozen", False):
        return [sys.executable]                # the macOS app
    exe = shutil.which("goveehome")
    if exe:
        return [os.path.abspath(exe)]
    python = sys.executable
    if WINDOWS and python.lower().endswith("python.exe"):
        python = python[:-10] + "pythonw.exe"  # no console window
    return [python, "-m", "goveehome"]


def linux_autostart_file() -> Path:
    return _host_config() / "autostart" / f"{APP_ID}.desktop"


def mac_agent_file() -> Path:
    return Path.home() / "Library" / "LaunchAgents" / f"{APP_ID}.plist"


def linux_autostart_entry(command: list[str] | None = None) -> str:
    exe = " ".join(shlex.quote(c) for c in (command or launch_command()))
    return ("[Desktop Entry]\nType=Application\nName=GoveeHome\n"
            "Comment=Govee lights, started with the computer\n"
            f"Exec={exe} --background\nIcon={APP_ID}\nTerminal=false\nNoDisplay=true\n"
            "X-GNOME-Autostart-enabled=true\nX-GNOME-Autostart-Delay=3\n"
            "X-KDE-autostart-after=panel\n")


def mac_agent(command: list[str] | None = None) -> str:
    from xml.sax.saxutils import escape
    args = "".join(f"\n        <string>{escape(a)}</string>" for a in [*(command or launch_command()), "--background"])
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>{APP_ID}</string>
    <key>ProgramArguments</key>
    <array>{args}
    </array>
    <key>RunAtLoad</key>
    <true/>
    <key>ProcessType</key>
    <string>Interactive</string>
</dict>
</plist>
"""


def windows_run_value(command: list[str] | None = None) -> str:
    return subprocess.list2cmdline([*(command or launch_command()), "--background"])


def _write_if_changed(path: Path, text: str) -> None:
    if path.exists() and path.read_text() == text:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def set_autostart(enabled: bool) -> None:
    """Start the app (without a window) when the user logs in, or stop doing that."""
    try:
        if WINDOWS:
            import winreg
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
                if enabled:
                    winreg.SetValueEx(key, RUN_VALUE, 0, winreg.REG_SZ, windows_run_value())
                else:
                    try:
                        winreg.DeleteValue(key, RUN_VALUE)
                    except FileNotFoundError:
                        pass
        elif MACOS:
            path = mac_agent_file()
            if enabled:
                _write_if_changed(path, mac_agent())
            else:
                path.unlink(missing_ok=True)
        else:
            path = linux_autostart_file()
            if enabled:
                _write_if_changed(path, linux_autostart_entry())
            else:
                path.unlink(missing_ok=True)
    except OSError as exc:
        log.warning("Couldn't change starting with the computer: %s", exc)


def autostart_enabled() -> bool:
    if WINDOWS:
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
                winreg.QueryValueEx(key, RUN_VALUE)
            return True
        except OSError:
            return False
    return (mac_agent_file() if MACOS else linux_autostart_file()).exists()


def open_folder(path: Path) -> None:
    path = Path(path)
    try:
        if WINDOWS:
            os.startfile(str(path))  # noqa: S606 - opening a folder the app owns
        elif MACOS:
            subprocess.Popen(["open", str(path)])
        else:
            subprocess.Popen(["xdg-open", str(path)])
    except OSError as exc:
        log.warning("Couldn't open %s: %s", path, exc)
