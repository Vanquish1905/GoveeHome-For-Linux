"""Writes python-deps.json: the Python packages the Flatpak needs, as wheels
from PyPI with their checksums (a Flatpak build has no network access).

Run it when the GNOME runtime's Python changes or to take newer packages:
    python3 packaging/flatpak/update-deps.py
"""

import json
import sys
import urllib.request
from pathlib import Path

PYTHON = "cp314"           # the Python of org.gnome.Platform 51
ARCHES = ["x86_64", "aarch64"]
PACKAGES = ["numpy", "pillow", "mss", "bleak", "dbus-fast"]


def wheels(name: str) -> list[dict]:
    with urllib.request.urlopen(f"https://pypi.org/pypi/{name}/json", timeout=30) as resp:
        data = json.load(resp)
    files = data["releases"][data["info"]["version"]]
    pure = [f for f in files if f["filename"].endswith("-none-any.whl")]
    if pure:
        return [{"type": "file", "url": pure[0]["url"], "sha256": pure[0]["digests"]["sha256"]}]
    out = []
    for arch in ARCHES:
        match = [f for f in files if f["filename"].endswith(".whl") and f"-{PYTHON}-{PYTHON}-" in f["filename"]
                 and "manylinux" in f["filename"] and arch in f["filename"]]
        if not match:
            sys.exit(f"no {PYTHON} {arch} wheel for {name}")
        out.append({"type": "file", "url": match[0]["url"], "sha256": match[0]["digests"]["sha256"],
                    "only-arches": [arch]})
    return out


def main() -> None:
    sources = [s for name in PACKAGES for s in wheels(name)]
    module = {
        "name": "python-deps",
        "buildsystem": "simple",
        "build-commands": [
            "pip3 install --no-index --no-deps --find-links=. --prefix=${FLATPAK_DEST} "
            + " ".join(PACKAGES)
        ],
        "sources": sources,
    }
    out = Path(__file__).with_name("python-deps.json")
    out.write_text(json.dumps(module, indent=2) + "\n")
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
