"""Fenster „Aktualisierungen“ – Aufbau nach G-Helper Updates.cs: je Bereich eine Tabelle mit
Name, installierter und neuester Version und farbigem Status (grün aktuell, rot neu).
Alle Prüfungen laufen parallel; jede Zeile zeigt „Wird geprüft …“, bis ihr Ergebnis da ist."""
import gi

gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, Gtk  # noqa: E402

from . import hardware as hw  # noqa: E402
from . import updates  # noqa: E402
from .config import VERSION  # noqa: E402
from .i18n import _  # noqa: E402
from .widgets import SmallButton, label, section_header  # noqa: E402

KERNEL_PACKAGES = ("kernel", "kernel-default", "linux", "linux-generic")
COLUMN_WIDTHS = (240, 170, 170, 90)          # gleiche Spalten in allen Bereichen


class Table(Gtk.Grid):
    """Zeilen: Name | Installiert | Neueste | Status | Knopf."""

    def __init__(self):
        super().__init__(column_spacing=14, row_spacing=6, margin_start=6, margin_end=6, margin_bottom=8)
        self.rows = 0
        for col, text in enumerate((_("Name"), _("Installiert"), _("Neueste"), _("Status"))):
            head = label(text, "gh-dim-label")
            head.set_hexpand(col == 0)
            if COLUMN_WIDTHS[col]:
                head.set_size_request(COLUMN_WIDTHS[col], -1)
            self.attach(head, col, 0, 1, 1)
        spacer = Gtk.Box()
        spacer.set_size_request(90, -1)             # Platz für den Knopf, auch wenn keiner da ist
        self.attach(spacer, 4, 0, 1, 1)

    def clear(self):
        while self.rows:
            self.remove_row(self.rows)
            self.rows -= 1

    def add(self, name, installed="", latest="", status="checking", button=None, tooltip=None):
        self.rows += 1
        r = self.rows
        n = label(name, hexpand=True, wrap=True)
        n.set_size_request(COLUMN_WIDTHS[0], -1)
        if tooltip:
            n.set_tooltip_text(tooltip)
        self.attach(n, 0, r, 1, 1)
        for col, text in ((1, installed), (2, latest)):
            cell = label(text or "–", wrap=True)
            cell.set_size_request(COLUMN_WIDTHS[col], -1)
            self.attach(cell, col, r, 1, 1)
        text, css = {
            "checking": (_("Wird geprüft …"), "gh-dim-label"),
            "ok": (_("Aktuell"), "gh-status-ok"),
            "new": (_("Neu"), "gh-status-new"),
            "windows": (_("Nur Windows"), "gh-dim-label"),
            "offline": (_("Nicht erreichbar"), "gh-dim-label"),
        }[status]
        self.attach(label(text, css), 3, r, 1, 1)
        if button:
            self.attach(button, 4, r, 1, 1)


class UpdatesWindow(Gtk.Window):
    def __init__(self, app, on_app_update_found):
        bios, model = updates.bios_and_model()
        title = _("Aktualisierungen") + (f" – {model} {bios}" if model else "")
        super().__init__(title=title, transient_for=app.window, modal=False, default_width=780,
                         application=app)
        self.add_css_class("avocontrol")
        self.app, self.on_app_update_found = app, on_app_update_found
        hb = Gtk.HeaderBar(show_title_buttons=True, decoration_layout=":close")
        hb.set_title_widget(Gtk.Box())
        hb.pack_start(label(title, "title"))
        self.refresh_btn = SmallButton(_("Erneut prüfen"), "updates", tiny=True)
        self.refresh_btn.connect("clicked", lambda *_a: self.check())
        hb.pack_end(self.refresh_btn)
        self.set_titlebar(hb)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, margin_start=10, margin_end=10,
                      margin_top=6, margin_bottom=10)
        box.add_css_class("gh-root")
        self.sections = {}
        for key, icon_name, text in (("app", "updates", "Avocontrol"),
                                     ("asus", "cpu", _("BIOS und Firmware (ASUS)")),
                                     ("system", "settings", _("Linux-System")),
                                     ("fwupd", "battery", _("Geräte-Firmware (fwupd)"))):
            head, _title, right = section_header(icon_name, text)
            table = Table()
            box.append(head)
            box.append(table)
            self.sections[key] = (table, right)
        self.set_child(box)
        self.check()

    # ------------------------------------------------------------------ Prüfen
    def check(self):
        for table, right in self.sections.values():
            table.clear()
            while right.get_first_child():
                right.remove(right.get_first_child())
        self.sections["app"][0].add("Avocontrol", VERSION)
        self.sections["asus"][0].add("BIOS")
        self.sections["system"][0].add(_("Kernel und ASUS-Dienste"))
        self.sections["fwupd"][0].add(_("Firmware"))
        hw.run_async(updates.latest_release, self._show_app)
        hw.run_async(updates.asus_updates, self._show_asus)
        hw.run_async(lambda: (hw.versions(), hw.check_updates()), self._show_system)
        hw.run_async(updates.firmware_updates, self._show_fwupd)

    def _show_app(self, rel):
        table, _right = self.sections["app"]
        table.clear()
        if isinstance(rel, Exception) or rel is None:
            table.add("Avocontrol", VERSION, "", "offline")
            return
        latest = rel["tag"].lstrip("v")
        if updates.is_newer(rel["tag"]):
            btn = SmallButton(_("Installieren"), tiny=True, main=True)
            btn.set_tooltip_text(_("Lädt die neue Version direkt herunter und installiert sie. "
                                   "Deine Einstellungen bleiben erhalten."))
            btn.connect("clicked", lambda *_a: self.app.install_update(rel))
            table.add("Avocontrol", VERSION, latest, "new", btn)
            self.on_app_update_found(True)
        else:
            table.add("Avocontrol", VERSION, latest, "ok")
            self.on_app_update_found(False)

    def _show_asus(self, res):
        table, _right = self.sections["asus"]
        table.clear()
        if isinstance(res, Exception) or res is None:
            table.add("BIOS", "", "", "offline")
            return
        bios = res["bios"]
        if bios is None:
            table.add("BIOS", res["installed"], "", "offline")
        elif bios["new"]:
            btn = SmallButton(_("Laden"), tiny=True, main=True)
            btn.connect("clicked", lambda *_a: self._download_bios(bios))
            table.add("BIOS", res["installed"], bios["latest"], "new", btn, tooltip=bios.get("date"))
        else:
            table.add("BIOS", res["installed"], bios["latest"], "ok", tooltip=bios.get("date"))
        for f in res["firmware"]:
            table.add(f["title"], "", f["version"], "windows")

    def _show_system(self, res):
        table, right = self.sections["system"]
        table.clear()
        if isinstance(res, Exception):
            table.add(_("Kernel und ASUS-Dienste"), "", "", "offline")
            return
        ver, (ups, cmd) = res
        new = {u["name"]: u["new"] for u in ups}
        kernel_new = next((v for k, v in new.items() if k in KERNEL_PACKAGES or k.startswith("linux-image")), None)
        for name, installed, latest in (("Kernel", ver.get("kernel", ""), kernel_new),
                                        ("asusctl", ver.get("asusctl", ""), new.get("asusctl")),
                                        ("supergfxctl", ver.get("supergfxctl", ""), new.get("supergfxctl"))):
            if not installed or installed == "–":
                continue
            table.add(name, installed, latest or installed, "new" if latest else "ok")
        if ups and cmd:
            btn = SmallButton(_("Aktualisieren"), tiny=True, main=True)
            btn.set_tooltip_text(cmd)
            btn.connect("clicked", lambda *_a: self.app.run_in_terminal(cmd))
            right.append(btn)

    def _show_fwupd(self, items):
        table, right = self.sections["fwupd"]
        table.clear()
        if isinstance(items, Exception):
            items = []
        if not items:
            table.add(_("Firmware"), "", "", "ok")
            return
        for line in items:
            name, _sep, versions = line.partition(": ")
            old, _arrow, new = versions.partition(" → ")
            table.add(name, old, new, "new")
        btn = SmallButton(_("Aktualisieren"), tiny=True, main=True)
        btn.connect("clicked", lambda *_a: self.app.run_in_terminal("fwupdmgr update"))
        right.append(btn)

    # ------------------------------------------------------------------- BIOS
    def _download_bios(self, bios):
        self.app.toast(_("BIOS {version} wird geladen …").format(version=bios["latest"]))

        def done(folder):
            if isinstance(folder, Exception):
                self.app.toast(_("Download fehlgeschlagen: {error}").format(error=folder))
                return
            dlg = Adw.AlertDialog(
                heading=_("BIOS {version} heruntergeladen").format(version=bios["latest"]),
                body=_("Gespeichert in {folder}.\n\nSo wird es installiert (ASUS EZ Flash, ohne Windows):\n"
                       "1. Die Datei aus dem Ordner auf einen FAT32-USB-Stick kopieren.\n"
                       "2. Netzteil anschließen und neu starten, beim ASUS-Logo F2 drücken.\n"
                       "3. Advanced → ASUS EZ Flash Utility → Datei auf dem Stick auswählen.\n"
                       "Während des Updates nicht ausschalten.").format(folder=folder))
            dlg.add_response("close", _("Schließen"))
            dlg.add_response("open", _("Ordner öffnen"))
            dlg.connect("response", lambda _d, r: r == "open" and Gio.AppInfo.launch_default_for_uri(
                Gio.File.new_for_path(str(folder)).get_uri(), None))
            dlg.present(self)
        hw.run_async(updates.download_bios, done, bios)
