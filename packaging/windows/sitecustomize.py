"""Start-up tweaks for the Python inside the Windows build of GoveeHome."""

import os
import re
import sys

# Python 3.8+ no longer looks for DLLs on PATH; point it at bin\.
_bin = os.path.join(sys.prefix, "bin")
if hasattr(os, "add_dll_directory") and os.path.isdir(_bin):
    os.add_dll_directory(_bin)

# Certificates for HTTPS (cloud API key, updates).
_ca = os.path.join(sys.prefix, "etc", "ssl", "certs", "ca-bundle.crt")
if os.path.isfile(_ca) and os.path.getsize(_ca):
    os.environ.setdefault("SSL_CERT_FILE", _ca)


# Updates of the app code land in %LOCALAPPDATA%\GoveeHome\app (the install
# folder needs admin rights). Use them while they are at least as new as the
# copy that came with the installer.
def _version(folder):
    try:
        with open(os.path.join(folder, "goveehome", "__init__.py"), encoding="utf-8") as f:
            match = re.search(r'__version__\s*=\s*"([^"]+)"', f.read())
    except OSError:
        return None
    return tuple(int(x) for x in re.findall(r"\d+", match.group(1))[:4]) if match else None


_local = os.environ.get("LOCALAPPDATA")
if _local:
    _updated = os.path.join(_local, "GoveeHome", "app")
    if os.path.isfile(os.path.join(_updated, "installed.json")):
        _new, _shipped = _version(_updated), _version(os.path.join(sys.prefix, "app"))
        if _new and _shipped and _new >= _shipped:
            sys.path.insert(0, _updated)
