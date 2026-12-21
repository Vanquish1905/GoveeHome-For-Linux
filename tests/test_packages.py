"""The Flatpak and the macOS app: where things go and how they're updated."""

import urllib.error

import pytest

from goveehome import platform, updater
from test_updater import github

ASSETS = [
    {"name": "GoveeHome-Setup-2.0.0.exe", "browser_download_url": "https://x/GoveeHome-Setup-2.0.0.exe"},
    {"name": "GoveeHome-2.0.0.flatpak", "browser_download_url": "https://x/GoveeHome-2.0.0.flatpak"},
    {"name": "GoveeHome-2.0.0-macOS-apple-silicon.dmg", "browser_download_url": "https://x/GoveeHome-2.0.0.dmg"},
]
RELEASE = {"tag_name": "v2.0.0", "published_at": "2026-12-21T10:00:00Z", "body": "- Faster", "assets": ASSETS}


@pytest.mark.parametrize("mode,suffix", [("flatpak", ".flatpak"), ("mac", ".dmg"), ("windows", ".exe")])
def test_each_install_gets_its_own_package(mode, suffix):
    info = updater.check_release(updater.Installed(mode, "1.0.0"), github({"/releases/latest": RELEASE}))
    assert info.available and info.download.endswith(suffix)


def test_flatpak_checks_releases_not_main():
    current = updater.Installed("flatpak", "1.0.0")
    opener = github({"/releases/latest": RELEASE})
    info = updater.check(current, opener)
    assert info.available and info.version == "2.0.0" and info.changes == ["Faster"]
    assert not any("/commits/" in url for url in opener.seen)


def test_flatpak_without_any_release_is_up_to_date():
    current = updater.Installed("flatpak", "1.0.0")
    info = updater.check(current, github({"/releases/latest": urllib.error.HTTPError("u", 404, "nf", {}, None)}))
    assert not info.available and info.commit == ""


def test_release_without_a_package_for_this_system():
    rel = dict(RELEASE, assets=ASSETS[:1])
    assert not updater.check(updater.Installed("mac", "1.0.0"), github({"/releases/latest": rel})).available


def test_package_is_downloaded_and_opened(monkeypatch, tmp_path):
    monkeypatch.setattr(updater, "backup_settings", lambda *a, **k: None)
    monkeypatch.setattr(updater, "downloads_dir", lambda: tmp_path)
    opened = []
    monkeypatch.setattr(updater.sys, "platform", "darwin")
    monkeypatch.setattr(updater.subprocess, "Popen", lambda cmd: opened.append(cmd))
    info = updater.UpdateInfo("2.0.0", "v2.0.0", available=True, download="https://x/GoveeHome-2.0.0.dmg")
    data = b"x" * (2 * 1024 * 1024)
    updater.apply(updater.Installed("mac", "1.0.0"), info, log_line=lambda s: None,
                  opener=github({"GoveeHome-2.0.0.dmg": data}))
    assert (tmp_path / "GoveeHome-2.0.0.dmg").read_bytes() == data
    assert opened == [["open", str(tmp_path / "GoveeHome-2.0.0.dmg")]]


def test_broken_download_is_not_opened(monkeypatch, tmp_path):
    monkeypatch.setattr(updater, "backup_settings", lambda *a, **k: None)
    monkeypatch.setattr(updater, "downloads_dir", lambda: tmp_path)
    info = updater.UpdateInfo("2.0.0", "v2.0.0", available=True, download="https://x/GoveeHome-2.0.0.flatpak")
    with pytest.raises(updater.UpdateError):
        updater.apply(updater.Installed("flatpak", "1.0.0"), info, log_line=lambda s: None,
                      opener=github({"GoveeHome-2.0.0.flatpak": b"<html>"}))
    assert not list(tmp_path.iterdir())


def test_flatpak_uses_the_real_config_folder(monkeypatch, tmp_path):
    monkeypatch.setattr(platform, "LINUX", True)
    monkeypatch.setenv("FLATPAK_ID", "io.github.vanquish1905.GoveeHome")
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / ".var" / "app" / "x" / "config"))
    monkeypatch.setattr(platform, "WINDOWS", False)
    monkeypatch.setattr(platform, "MACOS", False)
    assert platform.config_base() == tmp_path / ".config" / "goveehome"
    assert platform.linux_autostart_file().parent == tmp_path / ".config" / "autostart"
    assert platform.launch_command() == ["flatpak", "run", "io.github.vanquish1905.GoveeHome"]
    assert "Exec=flatpak run io.github.vanquish1905.GoveeHome --background" in platform.linux_autostart_entry()


def test_flatpak_install_mode(monkeypatch):
    monkeypatch.setattr(platform, "flatpak", lambda: True)
    assert updater.installed().mode == "flatpak"
