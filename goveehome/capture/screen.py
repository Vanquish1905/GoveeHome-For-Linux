"""Screen capture on Windows and macOS (and as a fallback anywhere): the `mss` package.

Windows: GDI, needs nothing extra. macOS: the first start asks for permission
under System Settings -> Privacy & Security -> Screen & System Audio Recording.
"""

from __future__ import annotations

from goveehome.capture.x11 import MssCapture, _has_mss


def available() -> bool:
    return _has_mss()


def monitors() -> list[dict]:
    """[{index, width, height, left, top}]; index 0 is all monitors together."""
    if not _has_mss():
        return []
    import mss
    try:
        with mss.mss() as sct:
            return [{"index": i, **dict(m)} for i, m in enumerate(sct.monitors)]
    except Exception:
        return []


class ScreenCapture(MssCapture):
    id = "screen"
    label = "Screen"
