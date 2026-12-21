#!/usr/bin/env python3
"""Build the Windows installer (GoveeHome-Setup-<version>.exe) on Linux.

GTK 4, libadwaita and Python come from the MSYS2 UCRT64 packages, the
same ones the GTK project recommends for Windows. They are downloaded,
unpacked into one folder together with GoveeHome and a small starter
exe, and NSIS turns that folder into the installer.

Needs: python3, curl, zstd, tar, x86_64-w64-mingw32-gcc and -windres,
makensis, glib-compile-schemas, rsvg-convert and icotool.
On Ubuntu/Debian:

    sudo apt install gcc-mingw-w64-x86-64 binutils-mingw-w64-x86-64 nsis \
        zstd libglib2.0-bin librsvg2-bin icoutils python3-pip

Run from the repository folder:

    python3 packaging/windows/build.py

The result lands in dist/.
"""

import argparse
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
MIRROR = "https://repo.msys2.org/mingw/ucrt64/"
PREFIX = "mingw-w64-ucrt-x86_64-"

# What the app needs; everything these depend on comes along.
WANTED = [
    "gtk4", "libadwaita", "python", "python-gobject", "python-cairo",
    "python-numpy", "python-pillow", "python-cffi", "librsvg",
    "gdk-pixbuf2", "adwaita-icon-theme", "hicolor-icon-theme",
]
# Pulled in by dependencies but not needed at run time.
SKIP = {
    "gcc", "binutils", "crt-git", "headers-git", "windows-default-manifest",
    "winpthreads-git", "pkgconf", "python-setuptools", "python-pip",
    "tcl", "tk", "gettext-tools", "gobject-introspection", "python-mako",
    "python-markdown", "meson", "ninja", "cmake",
}
# Single files from packages that are too big to take whole (their other
# dependencies are already in the bundle).
PARTS = {
    # music sync: records what the speakers play (WASAPI loopback)
    "gst-plugins-bad": ["lib/gstreamer-1.0/libgstwasapi2.dll", "lib/gstreamer-1.0/libgstwasapi.dll"],
}
# Pure Python packages from PyPI.
PIP = ["mss", "soundcard", "certifi"]


def log(*text):
    print("==>", *text, flush=True)


def fetch(url, dest):
    dest = Path(dest)
    if dest.exists() and dest.stat().st_size:
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    with urllib.request.urlopen(url, timeout=120) as reply, open(tmp, "wb") as out:
        shutil.copyfileobj(reply, out)
    tmp.replace(dest)
    return dest


def read_db(path):
    """Package name -> {filename, depends, provides, sha256} from ucrt64.db."""
    packages = {}
    data = subprocess.run(["zstd", "-dc", str(path)], check=True, capture_output=True).stdout
    with tarfile.open(fileobj=io.BytesIO(data)) as tar:
        for member in tar.getmembers():
            if not member.name.endswith("/desc"):
                continue
            text = tar.extractfile(member).read().decode()
            fields, key = {}, None
            for line in text.splitlines():
                if line.startswith("%") and line.endswith("%"):
                    key = line.strip("%")
                    fields[key] = []
                elif line and key:
                    fields[key].append(line)
            name = fields["NAME"][0]
            packages[name] = {
                "filename": fields["FILENAME"][0],
                "sha256": (fields.get("SHA256SUM") or [""])[0],
                "depends": [_bare(d) for d in fields.get("DEPENDS", [])],
                "provides": [_bare(p) for p in fields.get("PROVIDES", [])],
            }
    return packages


def _bare(dep):
    return re.split(r"[<>=]", dep, maxsplit=1)[0]


def resolve(packages):
    provided = {}
    for name, info in packages.items():
        for alias in info["provides"]:
            provided.setdefault(alias, name)
    todo = [PREFIX + name for name in WANTED]
    seen = set()
    while todo:
        name = todo.pop()
        name = name if name in packages else provided.get(name, name)
        if name in seen:
            continue
        if name not in packages:
            raise SystemExit(f"package not found in the MSYS2 index: {name}")
        if name.removeprefix(PREFIX) in SKIP and name.removeprefix(PREFIX) not in WANTED:
            continue
        seen.add(name)
        todo.extend(packages[name]["depends"])
    return sorted(seen)


def unpack(archive, stage, only=None):
    zstd = subprocess.run(["zstd", "-dc", str(archive)], check=True, capture_output=True).stdout
    links = []
    with tarfile.open(fileobj=io.BytesIO(zstd)) as tar:
        for member in tar.getmembers():
            if not member.name.startswith("ucrt64/"):
                continue
            member.name = member.name[len("ucrt64/"):]
            if not member.name:
                continue
            if only is not None and member.name not in only:
                continue
            if member.issym() or member.islnk():
                links.append(member)
                continue
            tar.extract(member, stage, filter="data")
    # Windows has no symbolic links to speak of: copy what they point to.
    for member in links:
        dest = stage / member.name
        target = (dest.parent / member.linkname) if member.issym() else \
            stage / member.linkname.removeprefix("ucrt64/")
        if target.is_file() and not dest.exists():
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(target, dest)


def trim(stage, pyver):
    """Remove what a user never needs, to keep the installer small."""
    drop = ["include", "share/doc", "share/man", "share/info", "share/gtk-doc",
            "share/aclocal", "share/pkgconfig", "lib/pkgconfig", "lib/cmake",
            "share/gettext", "share/gir-1.0", "share/vala", "share/bash-completion",
            "share/zsh", "share/thumbnailers", "share/installed-tests", "etc/ssl/man",
            f"lib/python{pyver}/test", f"lib/python{pyver}/idlelib",
            f"lib/python{pyver}/tkinter", f"lib/python{pyver}/turtledemo",
            f"lib/python{pyver}/ensurepip", f"lib/python{pyver}/site-packages/numpy/tests"]
    for rel in drop:
        shutil.rmtree(stage / rel, ignore_errors=True)
    for path in list(stage.rglob("*")):
        if path.is_file() and path.suffix in (".a", ".la", ".h", ".pdb"):
            path.unlink()
        elif path.is_dir() and path.name in ("__pycache__", "tests") and "python" in str(path):
            shutil.rmtree(path, ignore_errors=True)
    for pyd in (stage / "lib" / f"python{pyver}" / "lib-dynload").glob("_tkinter*"):
        pyd.unlink()
    # Translations: keep only GTK's and libadwaita's.
    locale = stage / "share" / "locale"
    if locale.is_dir():
        for mo in locale.rglob("*.mo"):
            if not re.match(r"(gtk40|libadwaita)", mo.name):
                mo.unlink()
    # Command line tools that are not used.
    for exe in (stage / "bin").glob("*.exe"):
        if exe.name not in ("gdk-pixbuf-query-loaders.exe", "gspawn-win64-helper.exe",
                            "gspawn-win64-helper-console.exe", "gdbus.exe"):
            exe.unlink()


def make_icon(work):
    png_dir = work / "icon"
    png_dir.mkdir(parents=True, exist_ok=True)
    svg = REPO / "data" / "icons" / "io.github.vanquish1905.GoveeHome.svg"
    pngs = []
    for size in (16, 24, 32, 48, 64, 128, 256):
        png = png_dir / f"{size}.png"
        subprocess.run(["rsvg-convert", "-w", str(size), "-h", str(size), "-o", str(png), str(svg)], check=True)
        pngs.append(str(png))
    ico = work / "goveehome.ico"
    subprocess.run(["icotool", "-c", "-o", str(ico), *pngs], check=True)
    return ico


def build_launchers(work, stage, ico, version, pyver):
    dll = f"libpython{pyver}.dll"
    if not (stage / "bin" / dll).exists():
        raise SystemExit(f"{dll} is missing in the bundle")
    major, minor, patch = (version.split(".") + ["0", "0"])[:3]
    rc = work / "launcher.rc"
    rc.write_text(f"""1 ICON "{ico.name}"
1 VERSIONINFO
FILEVERSION {major},{minor},{patch},0
PRODUCTVERSION {major},{minor},{patch},0
BEGIN
  BLOCK "StringFileInfo"
  BEGIN
    BLOCK "040904B0"
    BEGIN
      VALUE "CompanyName", "vanquish1905"
      VALUE "FileDescription", "GoveeHome"
      VALUE "FileVersion", "{version}"
      VALUE "ProductName", "GoveeHome"
      VALUE "ProductVersion", "{version}"
      VALUE "LegalCopyright", "vanquish1905, EPL-2.0"
    END
  END
  BLOCK "VarFileInfo"
  BEGIN
    VALUE "Translation", 0x409, 1200
  END
END
""")
    res = work / "launcher.res.o"
    subprocess.run(["x86_64-w64-mingw32-windres", "-I", str(work), str(rc), "-O", "coff", "-o", str(res)], check=True)
    for name, kind in (("GoveeHome.exe", "-mwindows"), ("goveehome-cli.exe", "-mconsole")):
        subprocess.run(["x86_64-w64-mingw32-gcc", "-O2", "-municode", kind, f'-DPYTHON_DLL=L"{dll}"',
                        str(HERE / "launcher.c"), str(res), "-o", str(stage / name), "-lshell32", "-s"],
                       check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--cache", default=str(REPO / "build" / "windows-cache"),
                        help="where downloaded packages are kept")
    parser.add_argument("--out", default=str(REPO / "dist"))
    parser.add_argument("--no-installer", action="store_true", help="only build the folder")
    args = parser.parse_args()

    sys.path.insert(0, str(REPO))
    from goveehome import __version__ as version

    cache = Path(args.cache)
    work = REPO / "build" / "windows"
    stage = work / "GoveeHome"
    shutil.rmtree(work, ignore_errors=True)
    stage.mkdir(parents=True)

    log("reading the MSYS2 package index")
    db = fetch(MIRROR + "ucrt64.db", cache / "ucrt64.db")
    packages = read_db(db)
    names = resolve(packages)
    log(f"{len(names)} packages")
    for name in names:
        info = packages[name]
        archive = fetch(MIRROR + info["filename"], cache / info["filename"])
        if info["sha256"] and hashlib.sha256(archive.read_bytes()).hexdigest() != info["sha256"]:
            archive.unlink()
            raise SystemExit(f"checksum mismatch for {info['filename']}, run again")
        unpack(archive, stage)
    for name, files in PARTS.items():
        info = packages[PREFIX + name]
        archive = fetch(MIRROR + info["filename"], cache / info["filename"])
        unpack(archive, stage, only=set(files))
        missing = [f for f in files if not (stage / f).exists()]
        if missing:
            raise SystemExit(f"not found in {name}: {', '.join(missing)}")

    pyver = packages[PREFIX + "python"]["filename"].split("-")[5]
    pyver = ".".join(pyver.split(".")[:2])
    site = stage / "lib" / f"python{pyver}" / "site-packages"

    log("adding", ", ".join(PIP))
    subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "--no-deps", "--no-compile",
                    "--only-binary", ":all:", "--platform", "win_amd64",
                    "--python-version", pyver, "--implementation", "py", "--target", str(site), *PIP], check=True)
    shutil.copy(HERE / "sitecustomize.py", site / "sitecustomize.py")

    # MSYS2 fills the certificate bundles in an install script; use certifi's.
    cacert = next(site.glob("certifi/cacert.pem"))
    for rel in ("etc/ssl/certs/ca-bundle.crt", "etc/ssl/cert.pem",
                "etc/pki/ca-trust/extracted/pem/tls-ca-bundle.pem"):
        dest = stage / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.unlink(missing_ok=True)
        shutil.copy(cacert, dest)

    log("trimming")
    trim(stage, pyver)

    log("compiling settings schemas")
    subprocess.run(["glib-compile-schemas", str(stage / "share" / "glib-2.0" / "schemas")], check=True)

    log("adding GoveeHome", version)
    app = stage / "app"
    shutil.copytree(REPO / "goveehome", app / "goveehome",
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    # which commit this is, so the updater can tell what's new
    try:
        commit = subprocess.run(["git", "-C", str(REPO), "rev-parse", "HEAD"], capture_output=True,
                                text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        commit = ""
    (app / "installed.json").write_text(json.dumps({"commit": commit, "version": version}))
    icons = stage / "share" / "icons" / "hicolor" / "scalable" / "apps"
    icons.mkdir(parents=True, exist_ok=True)
    shutil.copy(REPO / "data" / "icons" / "io.github.vanquish1905.GoveeHome.svg", icons)
    shutil.copy(REPO / "LICENSE", stage / "LICENSE.txt")

    ico = make_icon(work)
    shutil.copy(ico, stage / "goveehome.ico")
    build_launchers(work, stage, ico, version, pyver)

    if args.no_installer:
        log("done:", stage)
        return
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    setup = out / f"GoveeHome-Setup-{version}.exe"
    log("building the installer")
    subprocess.run(["makensis", "-V2", f"-DVERSION={version}", f"-DSTAGE={stage}", f"-DOUTFILE={setup}",
                    f"-DICON={ico}", str(HERE / "installer.nsi")], check=True)
    digest = hashlib.sha256(setup.read_bytes()).hexdigest()
    (out / (setup.name + ".sha256")).write_text(f"{digest}  {setup.name}\n")
    log("done:", setup, f"({setup.stat().st_size // 1048576} MB)")


if __name__ == "__main__":
    main()
