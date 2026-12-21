import numpy as np
import pytest

from goveehome.sync.engine import SourceError
from goveehome.sync.music import FirstWorkingCapture

gi = pytest.importorskip("gi")


def test_every_theme_makes_valid_css():
    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Gtk
    from goveehome.ui import theme
    errors = []
    for theme_id in theme.THEMES:
        for dark in (False, True):
            for glass in (False, True):
                provider = Gtk.CssProvider()
                provider.connect("parsing-error", lambda _p, _s, err: errors.append(err.message))
                css = theme.build_css(theme_id, dark, glass)
                try:
                    provider.load_from_string(css)
                except AttributeError:
                    provider.load_from_data(css, -1)
    assert errors == []


def test_accent_text_is_readable():
    from goveehome.ui import theme
    for t in theme.THEMES.values():
        if not t.accent:
            continue
        for dark in (False, True):
            pal = theme.palette(t, dark)
            bg, fg = pal["accent_bg"], pal["accent_fg"]
            l1, l2 = sorted((theme.luminance(bg), theme.luminance(fg)), reverse=True)
            assert (l1 + 0.05) / (l2 + 0.05) >= 3.0, (t.name, dark)


def test_style_sheet_parses():
    gi.require_version("Gtk", "4.0")
    from pathlib import Path
    from gi.repository import Gtk
    errors = []
    provider = Gtk.CssProvider()
    provider.connect("parsing-error", lambda _p, _s, err: errors.append(err.message))
    provider.load_from_path(str(Path(__file__).parent.parent / "goveehome" / "ui" / "style.css"))
    assert errors == []


class Fails:
    label = "x"

    def __init__(self, message):
        self.message = message

    def open(self):
        raise SourceError(self.message)


class Works:
    label = "Speakers"

    def open(self):
        pass

    def read(self):
        return np.ones(4, dtype=np.float32)

    def close(self):
        self.closed = True


def test_first_working_capture_falls_back():
    capture = FirstWorkingCapture([lambda: Fails("no wasapi"), Works])
    capture.open()
    assert capture.label == "Speakers"
    assert capture.read().sum() == 4


def test_first_working_capture_reports_every_failure():
    capture = FirstWorkingCapture([lambda: Fails("first"), lambda: Fails("second")])
    with pytest.raises(SourceError, match="first / second"):
        capture.open()
