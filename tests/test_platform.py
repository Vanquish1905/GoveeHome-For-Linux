import subprocess
from pathlib import Path

import pytest

from goveehome import platform, updater
from test_updater import github


def test_config_base_linux(monkeypatch, tmp_path):
    monkeypatch.setattr(platform, "WINDOWS", False)
    monkeypatch.setattr(platform, "MACOS", False)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    assert platform.config_base() == tmp_path / "goveehome"


def test_config_base_windows(monkeypatch, tmp_path):
    monkeypatch.setattr(platform, "WINDOWS", True)
    monkeypatch.setenv("APPDATA", str(tmp_path))
    assert platform.config_base() == tmp_path / "GoveeHome"


def test_config_base_macos(monkeypatch, tmp_path):
    monkeypatch.setattr(platform, "WINDOWS", False)
    monkeypatch.setattr(platform, "MACOS", True)
    monkeypatch.setenv("HOME", str(tmp_path))
    assert platform.config_base() == tmp_path / "Library" / "Application Support" / "GoveeHome"


def test_bundle_is_the_launch_command(monkeypatch, tmp_path):
    exe = tmp_path / "GoveeHome.exe"
    exe.write_bytes(b"MZ")
    monkeypatch.setenv("GOVEEHOME_BUNDLE", str(exe))
    assert platform.frozen()
    assert platform.launch_command() == [str(exe)]


def test_autostart_texts():
    cmd = ["C:\\Program Files\\GoveeHome\\GoveeHome.exe"]
    assert platform.windows_run_value(cmd) == '"C:\\Program Files\\GoveeHome\\GoveeHome.exe" --background'
    plist = platform.mac_agent(["/Applications/GoveeHome & Co.app/x"])
    assert "<string>/Applications/GoveeHome &amp; Co.app/x</string>" in plist
    assert "<string>--background</string>" in plist and "<key>RunAtLoad</key>" in plist
    entry = platform.linux_autostart_entry(["/usr/bin/goveehome"])
    assert "Exec=/usr/bin/goveehome --background" in entry


def test_autostart_macos_file(monkeypatch, tmp_path):
    monkeypatch.setattr(platform, "WINDOWS", False)
    monkeypatch.setattr(platform, "MACOS", True)
    monkeypatch.setenv("HOME", str(tmp_path))
    platform.set_autostart(True)
    assert platform.autostart_enabled()
    assert platform.mac_agent_file().read_text().startswith("<?xml")
    platform.set_autostart(False)
    assert not platform.autostart_enabled()


RELEASE = {
    "tag_name": "v9.9.9",
    "published_at": "2026-12-20T10:00:00Z",
    "body": "## Changes\n- Works on Windows\n- Faster screen sync\n",
    "assets": [
        {"name": "GoveeHome-Setup-9.9.9.exe.sha256", "browser_download_url": "https://x/sum"},
        {"name": "GoveeHome-Setup-9.9.9.exe", "browser_download_url": "https://x/GoveeHome-Setup-9.9.9.exe"},
    ],
}


def test_windows_release_check():
    current = updater.Installed("windows", "1.8.9", "")
    info = updater.check(current, github({"/releases/latest": RELEASE}))
    assert info.available and info.version == "9.9.9"
    assert info.download.endswith("GoveeHome-Setup-9.9.9.exe")
    assert info.changes == ["Works on Windows", "Faster screen sync"]
    assert not updater.check(updater.Installed("windows", "9.9.9", ""),
                             github({"/releases/latest": RELEASE})).available


def test_windows_release_without_setup():
    rel = dict(RELEASE, assets=[])
    info = updater.check(updater.Installed("windows", "1.0", ""), github({"/releases/latest": rel}))
    assert not info.available


def test_windows_apply_downloads_setup(monkeypatch, tmp_path):
    monkeypatch.setattr(updater.tempfile, "gettempdir", lambda: str(tmp_path))
    monkeypatch.setattr(updater, "backup_settings", lambda *a, **k: None, raising=False)
    current = updater.Installed("windows", "1.8.9", "")
    opener = github({"/releases/latest": RELEASE, "GoveeHome-Setup-9.9.9.exe": b"MZ fake setup"})
    info = updater.check(current, opener)
    updater.apply(current, info, log_line=lambda s: None, opener=opener)
    assert updater.pending_installer == tmp_path / "GoveeHome-Setup-9.9.9.exe"
    assert updater.pending_installer.read_bytes() == b"MZ fake setup"

    started = []
    monkeypatch.setattr(updater.subprocess, "Popen", lambda cmd, **kw: started.append(cmd))
    assert updater.run_pending_installer()
    assert started == [[str(tmp_path / "GoveeHome-Setup-9.9.9.exe"), "/S", "/LAUNCH"]]
    updater.pending_installer = None


def test_windows_apply_rejects_non_exe(monkeypatch, tmp_path):
    monkeypatch.setattr(updater.tempfile, "gettempdir", lambda: str(tmp_path))
    current = updater.Installed("windows", "1.8.9", "")
    opener = github({"/releases/latest": RELEASE, "GoveeHome-Setup-9.9.9.exe": b"<html>"})
    info = updater.check(current, opener)
    with pytest.raises(updater.UpdateError):
        updater.apply(current, info, log_line=lambda s: None, opener=opener)
