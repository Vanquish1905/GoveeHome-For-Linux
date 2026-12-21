from __future__ import annotations

import ipaddress
import threading

from gi.repository import Adw, GLib, Gtk

from goveehome.protocol import ble
from goveehome.protocol.cloud import CloudError


class PreferencesWindow(Adw.PreferencesWindow):
    def __init__(self, window):
        super().__init__(transient_for=window, modal=True, search_enabled=False)
        self.set_default_size(700, 680)
        self.add_css_class("goveehome")
        self.app = window.app
        self.config = self.app.config
        self.manager = self.app.manager

        self.add(self._appearance_page())

        page = Adw.PreferencesPage(title="General", icon_name="preferences-system-symbolic")
        page.add(self._background_group())
        page.add(self._updates_group())
        page.add(self._backup_group())
        page.add(self._power_group())
        page.add(self._cloud_group())
        page.add(self._lan_group())
        page.add(self._ble_group())
        page.add(self._blocked_group())
        self.add(page)

    # appearance -------------------------------------------------------------------
    def _appearance_page(self):
        from goveehome.ui.theme import SCHEMES, THEMES, DEFAULT_THEME
        appearance = self.app.appearance
        settings = appearance.settings
        page = Adw.PreferencesPage(title="Appearance", icon_name="applications-graphics-symbolic")

        group = Adw.PreferencesGroup(title="Style")
        row = Adw.ActionRow(title="Light or dark")
        box = Gtk.Box(valign=Gtk.Align.CENTER)
        box.add_css_class("linked")
        first = None
        for key, label in SCHEMES.items():
            btn = Gtk.ToggleButton(label="System" if key == "system" else label,
                                   active=settings.get("scheme", "system") == key)
            if key == "system":
                btn.set_tooltip_text(label)
            if first is None:
                first = btn
            else:
                btn.set_group(first)
            btn.connect("toggled", lambda b, k=key: b.get_active() and appearance.change(scheme=k))
            box.append(btn)
        row.add_suffix(box)
        group.add(row)

        glass = Adw.SwitchRow(title="Glass effects",
                              subtitle="See-through panels and a soft colour behind them",
                              active=bool(settings.get("glass", True)))
        glass.connect("notify::active", lambda r, _p: (appearance.change(glass=r.get_active()),
                                                        self._theme_flow.queue_draw_all()))
        group.add(glass)
        page.add(group)

        group = Adw.PreferencesGroup(title="Theme")
        flow = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, homogeneous=True,
                           max_children_per_line=4, min_children_per_line=2,
                           column_spacing=10, row_spacing=10)
        self._theme_flow = flow
        flow.queue_draw_all = lambda: [b.preview.queue_draw() for b in self._theme_buttons]
        self._theme_buttons = []
        current = settings.get("theme", DEFAULT_THEME)
        lead = None
        for key, theme in THEMES.items():
            btn = Gtk.ToggleButton(active=key == current)
            btn.add_css_class("flat")
            btn.add_css_class("theme-card")
            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            btn.preview = ThemePreview(key, appearance)
            card.append(btn.preview)
            card.append(Gtk.Label(label=theme.name))
            btn.set_child(card)
            if lead is None:
                lead = btn
            else:
                btn.set_group(lead)
            btn.connect("toggled", lambda b, k=key: b.get_active() and appearance.change(theme=k, theme_chosen=True))
            flow.append(btn)
            self._theme_buttons.append(btn)
        group.add(flow)
        page.add(group)
        return page

    def _switch(self, group, section, key, title, subtitle=None, on_change=None):
        row = Adw.SwitchRow(title=title, subtitle=subtitle,
                            active=bool(self.config.section(section).get(key)))

        def changed(r, _p):
            self.config.set_in(section, key, r.get_active())
            if on_change:
                on_change(r.get_active())
        row.connect("notify::active", changed)
        group.add(row)
        return row

    def _updates_group(self):
        from goveehome import updater
        current = updater.installed()
        group = Adw.PreferencesGroup(title="Updates")
        how = {"installer": "installed with install.sh",
               "checkout": "running from a git checkout",
               "windows": "installed with the Windows setup",
               "flatpak": "installed as a Flatpak",
               "mac": "the macOS app",
               "other": "installed by a package manager"}.get(current.mode, current.mode)
        version = f"{current.version}" + (f" ({current.short_commit})" if current.short_commit else "")
        row = Adw.ActionRow(title=f"Version {version}", subtitle=how.capitalize())
        btn = Gtk.Button(label="Check now", valign=Gtk.Align.CENTER)
        btn.add_css_class("flat")
        btn.connect("clicked", lambda *_: self.app.show_updates())
        row.add_suffix(btn)
        group.add(row)
        self._switch(group, "updates", "auto_check", "Look for updates automatically",
                     "Once a day, on GitHub")
        return group

    def _background_group(self):
        group = Adw.PreferencesGroup(title="Startup and background")
        self._switch(group, "background", "autostart", "Start with the computer",
                     "Starts without a window as soon as you're logged in (with automatic login, "
                     "right when the PC boots). Open GoveeHome from the app menu to see it.",
                     on_change=self.app.change_autostart)
        self._switch(group, "background", "resume_show", "Continue the last light show on start")
        self._switch(group, "background", "keep_running", "Keep running when the window is closed",
                     "Light shows and schedules go on. Open GoveeHome again to get the window back")
        return group

    def _backup_group(self):
        group = Adw.PreferencesGroup(
            title="Your settings",
            description="Settings, lights, groups, presets, animations and schedules are kept in "
                        f"{self._short(self.config.path.parent)}. Updates never delete them, and a "
                        "copy is saved before every update and on the first start of a new version.")
        backups = self.config.backups()
        self.backup_row = Adw.ActionRow(title="Backups")
        self._update_backup_row()
        now = Gtk.Button(label="Back up now", valign=Gtk.Align.CENTER)
        now.add_css_class("flat")
        now.connect("clicked", self._backup_now)
        folder = Gtk.Button(icon_name="folder-open-symbolic", valign=Gtk.Align.CENTER,
                            tooltip_text="Open the backups folder")
        folder.add_css_class("flat")
        folder.connect("clicked", self._open_backups)
        self.backup_row.add_suffix(now)
        self.backup_row.add_suffix(folder)
        group.add(self.backup_row)

        restore = Adw.ActionRow(title="Restore a backup",
                                subtitle="Your current settings are backed up first. GoveeHome restarts.")
        rb = Gtk.Button(label="Restore…", valign=Gtk.Align.CENTER, sensitive=bool(backups))
        rb.add_css_class("flat")
        rb.connect("clicked", self._restore)
        self.restore_button = rb
        restore.add_suffix(rb)
        group.add(restore)
        return group

    @staticmethod
    def _short(path) -> str:
        import os
        home = os.path.expanduser("~")
        text = str(path)
        return "~" + text[len(home):] if text.startswith(home) else text

    def _update_backup_row(self):
        backups = self.config.backups()
        if backups:
            import time
            newest = time.strftime("%d %b %Y, %H:%M", time.localtime(backups[0].stat().st_mtime))
            self.backup_row.set_subtitle(f"{len(backups)} saved, newest from {newest}")
        else:
            self.backup_row.set_subtitle("None yet")

    def _backup_now(self, *_):
        self.config.save()
        dest = self.config.backup("manual")
        self._update_backup_row()
        self.restore_button.set_sensitive(bool(self.config.backups()))
        self.add_toast(Adw.Toast.new("Settings backed up" if dest else "Couldn't make a backup"))

    def _open_backups(self, *_):
        from gi.repository import Gio
        self.config.backup_dir.mkdir(parents=True, exist_ok=True)
        launcher = Gtk.FileLauncher.new(Gio.File.new_for_path(str(self.config.backup_dir)))
        launcher.launch(self, None, None)

    def _restore(self, *_):
        from gi.repository import Gio
        dialog = Gtk.FileDialog(title="Restore settings", modal=True)
        dialog.set_initial_folder(Gio.File.new_for_path(str(self.config.backup_dir)))
        json_filter = Gtk.FileFilter(name="Settings backups (JSON)")
        json_filter.add_pattern("*.json")
        filters = Gio.ListStore.new(Gtk.FileFilter)
        filters.append(json_filter)
        dialog.set_filters(filters)

        def done(d, result):
            try:
                gfile = d.open_finish(result)
            except GLib.Error:
                return
            try:
                self.config.restore(gfile.get_path())
            except (OSError, ValueError) as exc:
                self.add_toast(Adw.Toast.new(f"Couldn't restore: {exc}"))
                return
            self.app.set_autostart(bool(self.config.section("background").get("autostart")))
            self.close()
            self.app.restart()
        dialog.open(self, None, done)

    def _power_group(self):
        group = Adw.PreferencesGroup(title="Follow the computer")
        self._switch(group, "power", "off_on_sleep", "Turn lights off when the computer sleeps or shuts down")
        self._switch(group, "power", "on_on_wake", "Turn them back on when it wakes up",
                     "Also resumes a light show that was running")
        return group

    def _cloud_group(self):
        group = Adw.PreferencesGroup(
            title="Govee account",
            description="Optional. An API key adds lights that have no LAN control, your own "
                        "light names and scenes. Request one in the Govee Home phone app under "
                        "Profile → Settings → Apply for API Key; it arrives by e-mail.")
        self.key_row = Adw.PasswordEntryRow(title="API key", show_apply_button=True)
        self.key_row.set_text(self.config.get("cloud_api_key", ""))
        self.key_row.connect("apply", self._apply_key)
        group.add(self.key_row)
        return group

    def _lan_group(self):
        group = Adw.PreferencesGroup(
            title="Local network",
            description="Lights are found automatically. If your router blocks multicast, list "
                        "their IP addresses here.")
        self.hosts_row = Adw.EntryRow(title="Extra addresses, comma separated", show_apply_button=True)
        self.hosts_row.set_text(", ".join(self.config.get("extra_hosts", [])))
        self.hosts_row.connect("apply", self._apply_hosts)
        group.add(self.hosts_row)

        rescan = Adw.SpinRow.new_with_range(0, 600, 5)
        rescan.set_title("Search again every")
        rescan.set_subtitle("Seconds, 0 turns it off. Applies after a restart.")
        rescan.set_value(int(self.config.get("rescan_interval", 30)))
        rescan.connect("notify::value", lambda r, _p: self.config.set("rescan_interval", int(r.get_value())))
        group.add(rescan)

        if self.manager.lan.error:
            warn = Adw.ActionRow(title="LAN control is not working", subtitle=self.manager.lan.error)
            warn.add_prefix(Gtk.Image(icon_name="dialog-warning-symbolic"))
            group.add(warn)
        return group

    def _blocked_group(self):
        self.blocked_group = Adw.PreferencesGroup(
            title="Blocked lights",
            description="Lights that aren't yours. They are hidden and this computer never sends "
                        "them anything. Block a light on its page.")
        self._blocked_rows = []
        self._fill_blocked()
        return self.blocked_group

    def _fill_blocked(self):
        for row in self._blocked_rows:
            self.blocked_group.remove(row)
        self._blocked_rows = []
        entries = self.manager.blocked()
        if not entries:
            row = Adw.ActionRow(title="No blocked lights")
            row.add_css_class("placeholder-row")
            self.blocked_group.add(row)
            self._blocked_rows.append(row)
            return
        for entry in entries:
            details = " · ".join(x for x in (entry.get("sku"), entry.get("ip") or entry.get("ble_address"),
                                             entry.get("id")) if x)
            row = Adw.ActionRow(title=GLib.markup_escape_text(entry.get("name") or entry.get("id", "?")),
                                subtitle=GLib.markup_escape_text(details))
            btn = Gtk.Button(label="Unblock", valign=Gtk.Align.CENTER)
            btn.connect("clicked", self._unblock, entry.get("id"))
            row.add_suffix(btn)
            self.blocked_group.add(row)
            self._blocked_rows.append(row)

    def _unblock(self, _button, device_id):
        self.manager.unblock(device_id)
        self._fill_blocked()

    def _ble_group(self):
        has_bleak = ble.available()
        group = Adw.PreferencesGroup(
            title="Bluetooth",
            description=None if has_bleak else _ble_missing())
        row = Adw.SwitchRow(title="Look for Bluetooth lights", active=bool(self.config.get("bluetooth")),
                            sensitive=has_bleak)
        row.connect("notify::active", self._toggle_ble)
        group.add(row)

        scan = Adw.ActionRow(title="Scan now", subtitle="Takes a few seconds")
        self.scan_button = Gtk.Button(label="Scan", valign=Gtk.Align.CENTER, sensitive=has_bleak)
        self.scan_button.add_css_class("flat")
        self.scan_button.connect("clicked", self._scan_ble)
        scan.add_suffix(self.scan_button)
        group.add(scan)
        return group

    # handlers -----------------------------------------------------------------
    def _apply_key(self, row):
        key = row.get_text().strip()
        if not key:
            self.manager.set_api_key("")
            self.add_toast(Adw.Toast.new("API key removed"))
            return
        row.set_sensitive(False)

        def work():
            try:
                count = self.manager.test_api_key(key)
                GLib.idle_add(done, None, count)
            except CloudError as exc:
                GLib.idle_add(done, str(exc), 0)

        def done(error, count):
            row.set_sensitive(True)
            if error:
                self.add_toast(Adw.Toast.new(error))
            else:
                self.manager.set_api_key(key)
                self.manager.discover()
                self.add_toast(Adw.Toast.new(f"Key accepted, {count} device(s) on the account"))
            return GLib.SOURCE_REMOVE

        threading.Thread(target=work, daemon=True).start()

    def _apply_hosts(self, row):
        hosts, bad = [], []
        for part in row.get_text().replace(";", ",").split(","):
            part = part.strip()
            if not part:
                continue
            try:
                ipaddress.IPv4Address(part)
                hosts.append(part)
            except ValueError:
                bad.append(part)
        if bad:
            self.add_toast(Adw.Toast.new(f"Not an IPv4 address: {', '.join(bad)}"))
            return
        self.config.set("extra_hosts", hosts)
        self.manager.discover()
        self.add_toast(Adw.Toast.new("Saved"))

    def _toggle_ble(self, row, _pspec):
        self.config.set("bluetooth", row.get_active())
        if row.get_active() and not self.manager.ble.start():
            self.add_toast(Adw.Toast.new("Bluetooth support is not available"))

    def _scan_ble(self, button):
        button.set_sensitive(False)
        button.set_label("Scanning…")

        def work():
            try:
                self.manager.ble.start()
                self.manager._discover_ble()
            finally:
                GLib.idle_add(finish)

        def finish():
            button.set_sensitive(True)
            button.set_label("Scan")
            return GLib.SOURCE_REMOVE

        threading.Thread(target=work, daemon=True).start()


def _ble_missing() -> str:
    from goveehome import platform
    if platform.WINDOWS:
        return "Bluetooth lights aren't supported in the Windows version yet."
    if platform.MACOS:
        return "Install bleak (python3 -m pip install bleak) to use Bluetooth lights."
    return "Install the python3-bleak package to use Bluetooth lights."


class ThemePreview(Gtk.DrawingArea):
    """A small picture of the window in a theme: sidebar, a card and the accent."""

    def __init__(self, theme_id: str, appearance):
        super().__init__()
        self.theme_id = theme_id
        self.appearance = appearance
        self.set_content_width(112)
        self.set_content_height(70)
        self.set_draw_func(self._draw)
        Adw.StyleManager.get_default().connect("notify::dark", lambda *_: self.queue_draw())

    def _draw(self, _area, cr, width, height):
        import cairo
        from goveehome.ui import theme
        from goveehome.ui.widgets import rounded_rect
        dark = Adw.StyleManager.get_default().get_dark()
        t = theme.THEMES[self.theme_id]
        pal = theme.palette(t, dark)
        glass = bool(self.appearance.settings.get("glass", True))
        accent = pal.get("accent_bg", (53, 132, 228))

        def rgb(c, a=1.0):
            cr.set_source_rgba(c[0] / 255, c[1] / 255, c[2] / 255, a)

        rounded_rect(cr, 0.5, 0.5, width - 1, height - 1, 10)
        cr.save()
        cr.clip_preserve()
        rgb(pal["window"])
        cr.fill()
        if glass:
            glow = theme.hex_rgb(t.glow)
            for cx, cy, c, a in ((0.1, 0.0, glow, 0.35 if dark else 0.25), (1.0, 1.0, accent, 0.25)):
                g = cairo.RadialGradient(cx * width, cy * height, 0, cx * width, cy * height, width * 0.8)
                g.add_color_stop_rgba(0, c[0] / 255, c[1] / 255, c[2] / 255, a)
                g.add_color_stop_rgba(1, c[0] / 255, c[1] / 255, c[2] / 255, 0)
                cr.set_source(g)
                cr.paint()
        # sidebar
        cr.rectangle(0, 0, width * 0.3, height)
        rgb(pal["sidebar"], 0.6 if glass else 1.0)
        cr.fill()
        rounded_rect(cr, 5, 9, width * 0.3 - 10, 7, 3.5)
        rgb(accent, 0.35)
        cr.fill()
        for i in range(2):
            rounded_rect(cr, 7, 22 + i * 10, width * 0.3 - 18, 4, 2)
            rgb((128, 128, 128), 0.35)
            cr.fill()
        # card
        x0 = width * 0.3 + 8
        rounded_rect(cr, x0, 10, width - x0 - 8, height - 20, 6)
        if glass:
            rgb((255, 255, 255), 0.07 if dark else 0.65)
        else:
            rgb(pal["view"] if not dark else tuple(min(255, c + 14) for c in pal["window"]))
        cr.fill()
        rounded_rect(cr, x0 + 7, 18, (width - x0 - 22) * 0.55, 4, 2)
        rgb((128, 128, 128), 0.45)
        cr.fill()
        # accent switch
        sw_w, sw_h = 20, 11
        rounded_rect(cr, width - 16 - sw_w, height - 18 - sw_h, sw_w, sw_h, sw_h / 2)
        rgb(accent)
        cr.fill()
        cr.arc(width - 16 - sw_h / 2, height - 18 - sw_h / 2, sw_h / 2 - 2, 0, 6.2832)
        rgb((255, 255, 255))
        cr.fill()
        cr.restore()
        rounded_rect(cr, 0.5, 0.5, width - 1, height - 1, 10)
        rgb((128, 128, 128), 0.3)
        cr.set_line_width(1)
        cr.stroke()
