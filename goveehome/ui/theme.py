"""Colour themes, light/dark and the glass look.

A theme is an accent colour plus two colours that tint the window. The CSS
is generated here so the same theme works on every libadwaita version: up to
1.5 it uses @define-color, from 1.6 on the CSS variables.
"""

from __future__ import annotations

from dataclasses import dataclass

from gi.repository import Adw, Gdk, Gtk

RGB = tuple[int, int, int]


@dataclass(frozen=True)
class Theme:
    name: str
    accent: str | None        # accent in light mode, None = the system's
    accent_dark: str | None   # accent in dark mode (lighter, so it reads on dark)
    tint: str                 # colour mixed into the backgrounds
    glow: str                 # second background colour for the glass look
    deep: bool = False        # darker dark mode (OLED screens)


THEMES: dict[str, Theme] = {
    "classic": Theme("Classic", None, None, "#808080", "#3584e4"),
    "graphite": Theme("Graphite", "#3f6fc4", "#7ea6ee", "#5d6b7e", "#4f7fd6"),
    "ocean": Theme("Ocean", "#0b78ad", "#42b4e6", "#0f5d78", "#17a497"),
    "forest": Theme("Forest", "#2a8553", "#58c48b", "#2f5b43", "#8e9c35"),
    "ember": Theme("Ember", "#c4521f", "#f2915a", "#7a3d22", "#d29a2e"),
    "rose": Theme("Rose", "#b93e64", "#ee80a0", "#6c3046", "#cf7347"),
    "sand": Theme("Sand", "#93652a", "#dcaa66", "#6b5a45", "#b98d4e"),
    "midnight": Theme("Midnight", "#3462c9", "#82a8ff", "#16203a", "#3150a8", deep=True),
}
DEFAULT_THEME = "ocean"

SCHEMES = {"system": "Follow the system", "light": "Light", "dark": "Dark"}


# colour helpers ----------------------------------------------------------------

def hex_rgb(value: str) -> RGB:
    value = value.lstrip("#")
    return int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16)


def mix(a: RGB, b: RGB, amount: float) -> RGB:
    return tuple(int(round(x + (y - x) * amount)) for x, y in zip(a, b))


def css_hex(c: RGB) -> str:
    return "#{:02x}{:02x}{:02x}".format(*c)


def rgba(c: RGB, alpha: float) -> str:
    return f"rgba({c[0]},{c[1]},{c[2]},{alpha:.3f})"


def luminance(c: RGB) -> float:
    def lin(v):
        v /= 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = (lin(v) for v in c)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def text_on(c: RGB) -> RGB:
    """White or near-black, whichever reads better on c."""
    return (255, 255, 255) if luminance(c) < 0.42 else (20, 20, 24)


# palettes ------------------------------------------------------------------------

def palette(theme: Theme, dark: bool) -> dict[str, RGB]:
    """Surface and accent colours for one theme and mode."""
    tint = hex_rgb(theme.tint)
    if dark:
        if theme.deep:
            base = {"window": (14, 15, 18), "view": (10, 11, 13), "sidebar": (20, 22, 27),
                    "header": (14, 15, 18), "popover": (30, 32, 38)}
            amount = 0.22
        else:
            base = {"window": (24, 26, 32), "view": (19, 21, 26), "sidebar": (30, 33, 41),
                    "header": (24, 26, 32), "popover": (40, 43, 52)}
            amount = 0.20
    else:
        base = {"window": (245, 247, 250), "view": (255, 255, 255), "sidebar": (233, 237, 243),
                "header": (245, 247, 250), "popover": (255, 255, 255)}
        amount = 0.09
    if theme.accent is None:       # classic: libadwaita's own greys
        amount = 0.0
        if dark:
            base = {"window": (34, 34, 38), "view": (29, 29, 32), "sidebar": (46, 46, 50),
                    "header": (34, 34, 38), "popover": (54, 54, 58)}
        else:
            base = {"window": (250, 250, 251), "view": (255, 255, 255), "sidebar": (235, 235, 237),
                    "header": (250, 250, 251), "popover": (255, 255, 255)}
    out = {name: mix(rgb, tint, amount if name != "view" else amount * 0.5) for name, rgb in base.items()}
    if theme.accent:
        accent = hex_rgb(theme.accent_dark if dark else theme.accent)
        bg = hex_rgb(theme.accent) if not dark else mix(hex_rgb(theme.accent), accent, 0.35)
        out["accent"] = accent          # for text and icons
        out["accent_bg"] = bg           # for buttons and switches
        out["accent_fg"] = text_on(bg)
    return out


def _tokens(pal: dict[str, RGB], dark: bool) -> dict[str, str]:
    tokens = {
        "window_bg_color": css_hex(pal["window"]),
        "view_bg_color": css_hex(pal["view"]),
        "headerbar_bg_color": css_hex(pal["header"]),
        "headerbar_backdrop_color": css_hex(pal["window"]),
        "sidebar_bg_color": css_hex(pal["sidebar"]),
        "sidebar_backdrop_color": css_hex(mix(pal["sidebar"], pal["window"], 0.5)),
        "secondary_sidebar_bg_color": css_hex(mix(pal["sidebar"], pal["window"], 0.5)),
        "popover_bg_color": css_hex(pal["popover"]),
        "dialog_bg_color": css_hex(pal["popover"] if dark else pal["window"]),
    }
    if "accent" in pal:
        tokens.update({
            "accent_color": css_hex(pal["accent"]),
            "accent_bg_color": css_hex(pal["accent_bg"]),
            "accent_fg_color": css_hex(pal["accent_fg"]),
        })
    return tokens


def _uses_variables() -> bool:
    return (Adw.get_major_version(), Adw.get_minor_version()) >= (1, 6)


def build_css(theme_id: str, dark: bool, glass: bool) -> str:
    theme = THEMES.get(theme_id) or THEMES[DEFAULT_THEME]
    pal = palette(theme, dark)
    tokens = _tokens(pal, dark)
    if _uses_variables():
        body = "".join(f"  --{name.replace('_', '-')}: {value};\n" for name, value in tokens.items())
        css = [f":root {{\n{body}}}\n"]
    else:
        css = [f"@define-color {name} {value};\n" for name, value in tokens.items()]

    accent = pal.get("accent_bg", (53, 132, 228))
    accent_text = pal.get("accent", accent)
    css.append(f"""
.goveehome .navigation-sidebar > row:selected {{
  background-color: {rgba(accent, 0.20 if dark else 0.14)};
}}
.goveehome .navigation-sidebar > row:selected:hover {{
  background-color: {rgba(accent, 0.26 if dark else 0.19)};
}}
.goveehome .navigation-sidebar > row:selected > box > image {{
  color: {css_hex(accent_text)};
}}
""")
    if glass:
        css.append(_glass_css(theme, pal, dark))
    return "".join(css)


def _glass_css(theme: Theme, pal: dict[str, RGB], dark: bool) -> str:
    glow = hex_rgb(theme.glow)
    accent = pal.get("accent_bg", hex_rgb(theme.glow))
    win = pal["window"]
    if dark:
        card = rgba(mix((255, 255, 255), accent, 0.35), 0.065)
        edge, top = rgba((255, 255, 255), 0.09), rgba((255, 255, 255), 0.08)
        shade = "0 1px 2px rgba(0,0,0,0.25), 0 6px 16px rgba(0,0,0,0.10)"
        side, head = rgba(pal["sidebar"], 0.50), rgba(win, 0.30)
        g1, g2 = (0.42, 0.30) if theme.deep else (0.34, 0.26)
    else:
        card = rgba(mix((255, 255, 255), accent, 0.04), 0.70)
        edge, top = rgba((255, 255, 255), 0.95), rgba((255, 255, 255), 0.9)
        shade = "0 1px 2px rgba(0,0,0,0.05), 0 6px 18px rgba(20,30,50,0.06)"
        side, head = rgba(pal["sidebar"], 0.50), rgba(win, 0.40)
        g1, g2 = 0.26, 0.18
    return f"""
window.goveehome.background {{
  background-image:
    radial-gradient(circle farthest-side at 8% 0%, {rgba(glow, g1)}, transparent),
    radial-gradient(circle farthest-side at 100% 100%, {rgba(accent, g2)}, transparent),
    radial-gradient(circle farthest-side at 100% 0%, {rgba(accent, g2 * 0.45)}, transparent);
}}
.goveehome .sidebar-pane,
.goveehome .sidebar-pane headerbar {{
  background-color: {side};
}}
.goveehome .sidebar-pane {{
  box-shadow: inset -1px 0 {edge};
}}
.goveehome headerbar {{
  background-color: {head};
  box-shadow: none;
}}
.goveehome .boxed-list,
.goveehome .card,
.goveehome .glass-panel {{
  background-color: {card};
  border: 1px solid {edge};
  box-shadow: inset 0 1px {top}, {shade};
}}
.goveehome .boxed-list > row {{
  background-color: transparent;
}}
.goveehome .boxed-list > row:hover {{
  background-color: {rgba((255, 255, 255) if dark else (0, 0, 0), 0.03)};
}}
.goveehome popover > contents {{
  box-shadow: 0 1px 2px rgba(0,0,0,0.2), 0 12px 32px rgba(0,0,0,0.25);
}}
"""


class Appearance:
    """Applies the user's choice and keeps it applied when the system switches mode."""

    def __init__(self, config):
        self.config = config
        self.provider = Gtk.CssProvider()
        self.manager = Adw.StyleManager.get_default()
        display = Gdk.Display.get_default()
        if display is not None:
            Gtk.StyleContext.add_provider_for_display(display, self.provider,
                                                      Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1)
        self.manager.connect("notify::dark", lambda *_: self._load_css())

    @property
    def settings(self) -> dict:
        return self.config.section("appearance")

    def apply(self) -> None:
        if not self.settings.get("theme_chosen") and self.settings.get("theme") == "graphite":
            # 1.8.11 started everyone on Graphite; move those who never picked one
            self.config.set_in("appearance", "theme", DEFAULT_THEME, save=False)
        scheme = self.settings.get("scheme", "system")
        self.manager.set_color_scheme({
            "light": Adw.ColorScheme.FORCE_LIGHT,
            "dark": Adw.ColorScheme.FORCE_DARK,
        }.get(scheme, Adw.ColorScheme.DEFAULT))
        self._load_css()

    def _load_css(self) -> None:
        css = build_css(self.settings.get("theme", DEFAULT_THEME), self.manager.get_dark(),
                        bool(self.settings.get("glass", True)))
        try:
            self.provider.load_from_string(css)          # GTK 4.12+
        except AttributeError:
            self.provider.load_from_data(css, -1)

    def change(self, **values) -> None:
        for key, value in values.items():
            self.config.set_in("appearance", key, value, save=False)
        self.config.save()
        self.apply()
