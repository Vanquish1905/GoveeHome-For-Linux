import subprocess
from pathlib import Path

import pytest

from goveehome import GITHUB_REPO, platform, updater
import json
import urllib.error

from test_updater import NEW, OLD, _tarball, base_routes, github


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


def test_windows_prefers_a_newer_setup():
    current = updater.Installed("windows", "1.8.9", OLD)
    info = updater.check(current, github({"/releases/latest": RELEASE}))
    assert info.available and info.version == "9.9.9"
    assert info.download.endswith("GoveeHome-Setup-9.9.9.exe")
    assert info.changes == ["Works on Windows", "Faster screen sync"]


def test_windows_without_release_updates_from_main():
    current = updater.Installed("windows", "1.0.0", OLD)
    routes = {"/releases/latest": urllib.error.HTTPError("u", 404, "nf", {}, None),
              "/compare/": {"status": "ahead", "ahead_by": 1,
                            "commits": [{"commit": {"message": "Fix music"}}]},
              **base_routes("1.0.1")}
    info = updater.check(current, github(routes))
    assert info.available and info.download == "" and info.commit == NEW
    assert info.changes == ["Fix music"]


def test_windows_old_release_is_ignored():
    current = updater.Installed("windows", "9.9.9", NEW)
    routes = {"/releases/latest": RELEASE, **base_routes("9.9.9")}
    assert not updater.check(current, github(routes)).available


def test_windows_code_update_goes_to_local_folder(monkeypatch, tmp_path):
    monkeypatch.setattr(updater, "backup_settings", lambda *a, **k: None)
    target = tmp_path / "GoveeHome" / "app"
    target.mkdir(parents=True)
    (target / "old.txt").write_text("old")
    current = updater.Installed("windows", "1.0.0", OLD, target)
    data = _tarball({"install.sh": "#!/bin/sh\n",
                     "goveehome/__init__.py": '__version__ = "1.0.1"\n',
                     "goveehome/cli.py": "def main():\n    return 0\n"})
    info = updater.UpdateInfo(version="1.0.1", commit=NEW, available=True)
    lines = []
    updater.apply(current, info, log_line=lines.append,
                  opener=github({"codeload.github.com/" + GITHUB_REPO + "/tar.gz/" + NEW: data}))
    assert (target / "goveehome" / "cli.py").exists()
    assert not (target / "old.txt").exists()
    assert json.loads((target / "installed.json").read_text()) == {"commit": NEW, "version": "1.0.1"}
    assert not target.with_name("app.new").exists() and not target.with_name("app.old").exists()
    assert updater.pending_installer is None


def test_windows_broken_code_is_not_used(monkeypatch, tmp_path):
    monkeypatch.setattr(updater, "backup_settings", lambda *a, **k: None)
    target = tmp_path / "app"
    target.mkdir()
    (target / "keep.txt").write_text("keep")
    current = updater.Installed("windows", "1.0.0", OLD, target)
    data = _tarball({"install.sh": "", "goveehome/__init__.py": "def broken(:\n"})
    info = updater.UpdateInfo(version="1.0.1", commit=NEW, available=True)
    with pytest.raises(updater.UpdateError, match="compile"):
        updater.apply(current, info, log_line=lambda s: None,
                      opener=github({"codeload.github.com/" + GITHUB_REPO + "/tar.gz/" + NEW: data}))
    assert (target / "keep.txt").exists()


def test_windows_release_without_setup():
    rel = dict(RELEASE, assets=[])
    current = updater.Installed("windows", "1.0", NEW)
    info = updater.check(current, github({"/releases/latest": rel, **base_routes("1.0")}))
    assert not info.available


def test_bundle_prefers_updated_code(tmp_path, monkeypatch):
    import runpy
    import sys
    prefix = tmp_path / "Program Files" / "GoveeHome"
    (prefix / "app" / "goveehome").mkdir(parents=True)
    (prefix / "app" / "goveehome" / "__init__.py").write_text('__version__ = "1.8.11"\n')
    local = tmp_path / "Local"
    updated = local / "GoveeHome" / "app"
    (updated / "goveehome").mkdir(parents=True)
    (updated / "installed.json").write_text("{}")
    script = Path(__file__).parent.parent / "packaging" / "windows" / "sitecustomize.py"
    original = list(sys.path)

    def run(version):
        (updated / "goveehome" / "__init__.py").write_text(f'__version__ = "{version}"\n')
        monkeypatch.setattr(sys, "prefix", str(prefix))
        monkeypatch.setattr(sys, "path", ["x", *original])
        monkeypatch.setenv("LOCALAPPDATA", str(local))
        runpy.run_path(str(script))
        return sys.path[0] == str(updated)
    assert run("1.8.12")
    assert run("1.8.11")
    assert not run("1.8.10")      # a newer installer wins over an older update


def test_windows_apply_downloads_setup(monkeypatch, tmp_path):
    monkeypatch.setattr(updater.tempfile, "gettempdir", lambda: str(tmp_path))
    monkeypatch.setattr(updater, "backup_settings", lambda *a, **k: None, raising=False)
    current = updater.Installed("windows", "1.8.9", OLD)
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
    current = updater.Installed("windows", "1.8.9", OLD)
    opener = github({"/releases/latest": RELEASE, "GoveeHome-Setup-9.9.9.exe": b"<html>"})
    info = updater.check(current, opener)
    with pytest.raises(updater.UpdateError):
        updater.apply(current, info, log_line=lambda s: None, opener=opener)
