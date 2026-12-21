"""Settings stored as JSON in $XDG_CONFIG_HOME/goveehome/config.json."""

from __future__ import annotations

import copy
import json
import logging
import os
import shutil
import threading
import time
from pathlib import Path

log = logging.getLogger(__name__)

CONFIG_VERSION = 7
KEEP_BACKUPS = 15

DEFAULTS: dict = {
    "version": CONFIG_VERSION,
    "cloud_api_key": "",
    "extra_hosts": [],            # IPs to scan directly when multicast is blocked
    "blocked_devices": [],        # lights that are never shown or sent anything (a neighbour's)
    "bluetooth": False,
    "rescan_interval": 30,        # seconds, 0 disables background rescans
    "devices": {},                # device id -> cached Device.to_cache()
    "device_settings": {},        # device id -> per device overrides, see device_settings()
    "gamma": 2.0,                 # LED gamma used by all light shows, 1.0 = off
    "sync": {
        "style": "grid",          # "grid": screen parts, "classic": one colour + brightness per light, "zones"
        "grid_detail": True,      # grid style: True = 50 parts (10 x 5), False = 9 parts (3 x 3)
        "classic_mode": "dominant",  # classic style: "average" or "dominant"
        "colour_strength": 3,     # classic style: 0 = colours as on screen ... 4 = full colour
        "intensity": 2,           # classic style: 1 = 50 %, 2 = 100 %, 3 = 200 %, 4 = max
        "smooth": True,           # classic style: smooth transitions
        "skip_panel": 0.035,      # classic style: share of the screen bottom left out (taskbar / panel)
        "backend": "auto",
        "fps": 30,
        "smoothing": 0.04,        # seconds, 0 = instant
        "saturation": 1.15,
        "brightness": 1.0,
        "mode": "vivid",          # see sync.colors.MODES
        "edge_depth": 0.25,       # fraction of the screen used for edge zones
        "monitor": 1,             # X11 only: 0 = all monitors, 1.. = one monitor
        "black_level": 8,         # colours darker than this are sent as black
        "letterbox": True,        # ignore black bars of films
        "follow_video": True,     # fit the zones onto a video playing in a window
        "auto_boost": True,       # bring back colour when the capture is washed out
        "vividness": 4.0,         # 1 = colours as on screen, higher = purer light colours
        "channel_order": [0, 1, 2],  # fixes captures with swapped colour channels (see capture.calibrate)
        "restore_on_stop": True,
    },
    "music": {
        "mode": "spectrum",
        "feel": "flowing",        # "flowing": colours glide with the music, "jumpy": flashes and jumps on beats
        "palette": "rainbow",
        "colors": ["#ff0050", "#00b4ff", "#ffd200"],   # for the "custom" palette
        "sensitivity": 1.0,
        "brightness": 1.0,
        "fps": 40,
    },
    "effects": {
        "effect": "rainbow",
        "speed": 1.0,
        "brightness": 1.0,
        "color_a": "#ff5a00",
        "color_b": "#0050ff",
        "color_c": "#ff008c",
        "size": 0.3,              # width of moving parts (meteor, scanner, waves)
        "reverse": False,
        "fps": 30,
    },
    "groups": [],                 # [{"id": ..., "name": ..., "members": [device ids]}]
    "favorite_colors": [],        # ["#rrggbb", ...]
    "segment_presets": [],        # [{"name": ..., "colours": ["#rrggbb", ...]}]
    "animations": [],             # see goveehome.paintings
    "schedules": [],              # see goveehome.schedules
    "appearance": {
        "scheme": "system",       # "system", "light" or "dark"
        "theme": "ocean",         # see goveehome/ui/theme.py
        "theme_chosen": False,    # picked by the user (not just the default)
        "glass": True,            # see-through panels and soft colour in the background
    },
    "background": {
        "keep_running": True,     # keep a running light show going when the window closes
        "autostart": False,
        "resume_show": False,     # start the last light show again on launch
        "last_show": "",
        "resume_once": "",        # light show to start again after a restart for an update
    },
    "power": {
        "off_on_sleep": False,
        "on_on_wake": False,
    },
    "updates": {
        "auto_check": True,       # look for a new version on GitHub once a day
        "last_check": 0,
        "skipped": "",            # commit the user chose to skip
    },
    "portal_restore_token": "",
    "app_version": "",            # the version that saved this file, a backup is made when it changes
}

DEVICE_DEFAULTS: dict = {
    "name": "",
    "sync": True,                 # take part in screen sync
    "music": True,                # take part in music sync
    "effects": True,              # take part in effects
    "segments": None,             # None = model default
    "streaming": None,            # None = model default
    "layout": None,               # None = model default
    "reverse": False,
    "gradient": True,
    "gains": [1.0, 1.0, 1.0],     # white balance for light shows
    "segment_colours": None,      # ["#rrggbb" or None per segment], last painted segment colours
}


def _migrate(raw: dict) -> dict:
    if raw.get("version", 1) < 2 and isinstance(raw.get("sync"), dict):
        # 1.0 used a per-frame smoothing factor and sent colours without gamma;
        # its tuning values don't carry over, keep only the structural ones.
        old = raw["sync"]
        raw["sync"] = {k: old[k] for k in ("backend", "restore_on_stop") if k in old}
    if raw.get("version", 1) < 3 and isinstance(raw.get("sync"), dict):
        # 1.3 averaged zones exactly and only looked at a thin strip at the
        # screen edges, which turns lights white on ordinary desktops
        if raw["sync"].get("mode") in (None, "accurate"):
            raw["sync"]["mode"] = "vivid"
        if raw["sync"].get("edge_depth", 0.15) <= 0.15:
            raw["sync"]["edge_depth"] = 0.25
    if raw.get("version", 1) < 5 and isinstance(raw.get("sync"), dict):
        # 1.8.2 makes the GoveeScreen style the default screen sync
        raw["sync"]["style"] = "classic"
    if raw.get("version", 1) < 6 and isinstance(raw.get("sync"), dict):
        # 1.8.3: screen averages are pale, lights showed them as white
        if raw["sync"].get("classic_mode", "average") == "average":
            raw["sync"]["classic_mode"] = "dominant"
    if raw.get("version", 1) < 7 and isinstance(raw.get("sync"), dict):
        # 1.8.4: the 9-part style becomes the default
        raw["sync"]["style"] = "grid"
    raw["version"] = CONFIG_VERSION
    return raw


def config_dir() -> Path:
    """~/.config/goveehome, %APPDATA%\\GoveeHome or ~/Library/Application Support/GoveeHome."""
    from goveehome.platform import config_base
    return config_base()


def _merge(defaults: dict, values: dict) -> dict:
    out = copy.deepcopy(defaults)
    for key, value in (values or {}).items():
        if isinstance(out.get(key), dict) and isinstance(value, dict) and key not in ("devices", "device_settings"):
            out[key] = _merge(out[key], value)
        else:
            out[key] = value
    return out


class Config:
    def __init__(self, path: Path | None = None):
        self.path = path or (config_dir() / "config.json")
        self._lock = threading.RLock()
        self.data: dict = copy.deepcopy(DEFAULTS)
        self.load()

    @property
    def backup_dir(self) -> Path:
        return self.path.parent / "backups"

    def load(self) -> None:
        from goveehome import __version__
        with self._lock:
            raw = self._read(self.path)
            if raw is None:
                # never start over silently: keep the damaged file and use the newest backup
                if self.path.exists():
                    broken = self.path.with_name(f"config.broken-{time.strftime('%Y%m%d-%H%M%S')}.json")
                    shutil.copy2(self.path, broken)
                    log.warning("Settings file %s is damaged, kept it as %s", self.path, broken.name)
                raw = self._newest_backup() or {}
            new_version = bool(raw) and raw.get("app_version") != __version__
            if new_version:
                # first start of a new (or older) version: keep a copy from before
                self.backup(f"before-{__version__}")
            self.data = _merge(DEFAULTS, _migrate(raw))
            self.data["app_version"] = __version__
            if new_version:
                try:
                    self.save()      # once per version, not on every start
                except OSError as exc:
                    log.warning("Couldn't save the settings: %s", exc)

    @staticmethod
    def _read(path: Path) -> dict | None:
        """The stored settings, {} when there are none yet, None when the file is damaged."""
        try:
            raw = json.loads(path.read_text())
        except FileNotFoundError:
            return {}
        except (OSError, ValueError) as exc:
            log.warning("Unreadable settings %s: %s", path, exc)
            return None
        return raw if isinstance(raw, dict) else None

    def backups(self) -> list[Path]:
        """Saved copies, newest first."""
        try:
            files = [p for p in self.backup_dir.glob("config-*.json") if p.is_file()]
        except OSError:
            return []
        return sorted(files, key=lambda p: p.stat().st_mtime, reverse=True)

    def _newest_backup(self) -> dict | None:
        for path in self.backups():
            raw = self._read(path)
            if raw:
                log.warning("Using the settings backup %s", path.name)
                return raw
        return None

    def backup(self, reason: str = "manual") -> Path | None:
        """Copy the settings file into backups/, keeping the newest KEEP_BACKUPS copies."""
        with self._lock:
            if not self.path.exists():
                return None
            try:
                self.backup_dir.mkdir(parents=True, exist_ok=True)
                os.chmod(self.backup_dir, 0o700)
                safe = "".join(c if c.isalnum() or c in ".-_" else "-" for c in reason)[:40]
                dest = self.backup_dir / f"config-{time.strftime('%Y%m%d-%H%M%S')}-{safe}.json"
                shutil.copy2(self.path, dest)
                os.chmod(dest, 0o600)
                for old in self.backups()[KEEP_BACKUPS:]:
                    old.unlink(missing_ok=True)
                return dest
            except OSError as exc:
                log.warning("Couldn't back up the settings: %s", exc)
                return None

    def restore(self, path: Path) -> None:
        """Replace the settings with a backup (the current ones are backed up first)."""
        raw = self._read(Path(path))
        if not raw:
            raise ValueError("this isn't a GoveeHome settings file")
        with self._lock:
            self.backup("before-restore")
            self.data = _merge(DEFAULTS, _migrate(raw))
            self.save()

    def save(self) -> None:
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            with open(tmp, "w") as fh:
                fh.write(json.dumps(self.data, indent=2, sort_keys=True))
                fh.flush()
                os.fsync(fh.fileno())  # survives a power cut right after saving
            os.chmod(tmp, 0o600)  # holds the API key
            tmp.replace(self.path)

    def __getitem__(self, key):
        return self.data[key]

    def get(self, key, default=None):
        return self.data.get(key, default)

    def set(self, key, value, save: bool = True) -> None:
        with self._lock:
            self.data[key] = value
            if save:
                self.save()

    @property
    def sync(self) -> dict:
        return self.data["sync"]

    def section(self, name: str) -> dict:
        return self.data[name]

    def set_in(self, section: str, key: str, value, save: bool = True) -> None:
        with self._lock:
            self.data[section][key] = value
            if save:
                self.save()

    def set_sync(self, key: str, value, save: bool = True) -> None:
        with self._lock:
            self.data["sync"][key] = value
            if save:
                self.save()

    def device_settings(self, device_id: str) -> dict:
        stored = self.data["device_settings"].get(device_id, {})
        return copy.deepcopy({**DEVICE_DEFAULTS, **stored})

    def update_device_settings(self, device_id: str, save: bool = True, **changes) -> None:
        with self._lock:
            entry = self.data["device_settings"].setdefault(device_id, {})
            entry.update(changes)
            if save:
                self.save()
