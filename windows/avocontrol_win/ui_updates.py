"""Fenster „Aktualisierungen“ – wie avocontrol/ui_updates.py (Linux, nach G-Helper Updates.cs):
je Bereich eine Tabelle mit Name, installierter und neuester Version und farbigem Status.
Alle Prüfungen laufen parallel; jede Zeile zeigt „Wird geprüft …“, bis ihr Ergebnis da ist."""
import os
import threading

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QGridLayout, QScrollArea, QWidget

from . import VERSION, updates, winapi
from .i18n import _
from .widgets import AlertDialog, SmallButton, label, section_header, vbox

COLUMN_WIDTHS = (240, 120, 120, 110)          # gleiche Spalten in allen Bereichen


def run_async(post, fn, done):
    def run():
        try:
            res = fn()
        except Exception as e:          # noqa: BLE001 – Fehler als Ergebnis zurückgeben
            res = e
        post(lambda: done(res))
    threading.Thread(target=run, daemon=True).start()


class Table(QWidget):
    """Zeilen: Name | Installiert | Neueste | Status | Knopf."""

    def __init__(self):
        super().__init__()
        self.grid = QGridLayout(self)
        self.grid.setContentsMargins(6, 0, 6, 8)
        self.grid.setHorizontalSpacing(14)
        self.grid.setVerticalSpacing(6)
        self.grid.setColumnStretch(0, 1)
        self.grid.setColumnMinimumWidth(4, 90)
        for col, text in enumerate((_("Name"), _("Installiert"), _("Neueste"), _("Status"))):
            head = label(text, "gh-dim-label")
            if col:
                head.setFixedWidth(COLUMN_WIDTHS[col])
            self.grid.setColumnMinimumWidth(col, COLUMN_WIDTHS[col])
            self.grid.addWidget(head, 0, col)
        self.rows = 0
        self.widgets = []

    def clear(self):
        for w in self.widgets:
            self.grid.removeWidget(w)
            w.deleteLater()
        self.widgets = []
        self.rows = 0

    def add(self, name, installed="", latest="", status="checking", button=None, tooltip=None):
        self.rows += 1
        r = self.rows
        n = label(name, wrap=True)
        n.setMinimumWidth(COLUMN_WIDTHS[0])
        if tooltip:
            n.setToolTip(tooltip)
        cells = [n]
        for text in (installed, latest):
            cells.append(label(text or "–", wrap=True))
        text, css = {
            "checking": (_("Wird geprüft …"), "gh-dim-label"),
            "ok": (_("Aktuell"), "gh-status-ok"),
            "new": (_("Neu"), "gh-status-new"),
            "available": (_("Verfügbar"), "gh-dim-label"),
            "offline": (_("Nicht erreichbar"), "gh-dim-label"),
            "none": ("", "gh-dim-label"),
        }[status]
        cells.append(label(text, css))
        for col, w in enumerate(cells):
            self.grid.addWidget(w, r, col)
        if button:
            self.grid.addWidget(button, r, 4, Qt.AlignRight)
            cells.append(button)
        self.widgets += cells


class UpdatesWindow(QScrollArea):
    def __init__(self, app, on_app_update_found):
        super().__init__()
        bios, model = updates.bios_and_model()
        self.title = _("Aktualisierungen") + (f" – {model} {bios}" if model else "")
        self.setObjectName("ghRoot")
        self.app, self.on_app_update_found = app, on_app_update_found
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        inner = QWidget()
        inner.setObjectName("ghRoot")
        box = vbox(inner, 4, (0, 6, 0, 10))
        self.sections = {}
        for key, icon_name, text in (("app", "updates", "Avocontrol"),
                                     ("asus", "cpu", _("BIOS und Firmware (ASUS)")),
                                     ("drivers", "settings", _("ASUS-Treiber")),
                                     ("system", "battery", _("Windows"))):
            head, _title, right = section_header(icon_name, text)
            table = Table()
            box.addWidget(head)
            wrap = QWidget()
            vbox(wrap, 0, (10, 0, 10, 0)).addWidget(table)
            box.addWidget(wrap)
            self.sections[key] = (table, right)
        self.refresh_btn = SmallButton(_("Erneut prüfen"), "updates", tiny=True)
        self.refresh_btn.clicked.connect(self.check)
        self.sections["app"][1].addWidget(self.refresh_btn)
        box.addStretch(1)
        self.setWidget(inner)
        self.check()

    def _async(self, fn, done):
        run_async(self.app.post, fn, done)

    # ------------------------------------------------------------------ Prüfen
    def check(self):
        for table, _right in self.sections.values():
            table.clear()
        self.sections["app"][0].add("Avocontrol", VERSION)
        self.sections["asus"][0].add("BIOS")
        self.sections["drivers"][0].add(_("Treiber"))
        self._show_system()
        self._async(updates.latest_release, self._show_app)
        self._async(updates.asus_updates, self._show_asus)
        self._async(updates.asus_drivers, self._show_drivers)

    def _show_app(self, rel):
        table, _right = self.sections["app"]
        table.clear()
        if isinstance(rel, Exception) or rel is None:
            table.add("Avocontrol", VERSION, "", "offline")
            return
        latest = rel["tag"].lstrip("v")
        if updates.is_newer(rel["tag"]):
            btn = SmallButton(_("Installieren"), tiny=True, main=True)
            btn.setToolTip(_("Lädt die neue Version direkt herunter und installiert sie. "
                             "Deine Einstellungen bleiben erhalten."))
            btn.clicked.connect(lambda: self.app.install_update(rel))
            table.add("Avocontrol", VERSION, latest, "new", btn)
            self.on_app_update_found(True)
        else:
            table.add("Avocontrol", VERSION, latest, "ok")
            self.on_app_update_found(False)

    def _show_asus(self, res):
        table, _right = self.sections["asus"]
        table.clear()
        if isinstance(res, Exception) or res is None:
            table.add("BIOS", updates.bios_and_model()[0], "", "offline")
            return
        bios = res["bios"]
        if bios is None:
            table.add("BIOS", res["installed"], "", "offline")
        elif bios["new"]:
            btn = SmallButton(_("Laden"), tiny=True, main=True)
            btn.clicked.connect(lambda: self._download_bios(bios))
            table.add("BIOS", res["installed"], bios["latest"], "new", btn, tooltip=bios.get("date"))
        else:
            table.add("BIOS", res["installed"], bios["latest"], "ok", tooltip=bios.get("date"))
        for f in res["firmware"]:
            btn = None
            if f.get("url"):
                btn = SmallButton(_("Laden"), tiny=True)
                btn.clicked.connect(lambda _c=False, u=f["url"]: winapi.open_url(u))
            table.add(f["title"], "", f["version"], "available", btn)

    def _show_drivers(self, items):
        table, _right = self.sections["drivers"]
        table.clear()
        if isinstance(items, Exception) or items is None:
            table.add(_("Treiber"), "", "", "offline")
            return
        for d in items:
            btn = None
            if d.get("url"):
                btn = SmallButton(_("Laden"), tiny=True)
                btn.clicked.connect(lambda _c=False, u=d["url"]: winapi.open_url(u))
            table.add(d["title"] or d["group"], "", d["version"], "available", btn,
                      tooltip=f'{d["group"]} · {d["date"]}'.strip(" ·"))

    def _show_system(self):
        table, _right = self.sections["system"]
        table.clear()
        btn = SmallButton(_("Öffnen"), tiny=True, main=True)
        btn.clicked.connect(lambda: winapi.open_url("ms-settings:windowsupdate"))
        table.add("Windows Update", winapi.windows_version(), "", "none", btn)

    # ------------------------------------------------------------------- BIOS
    def _download_bios(self, bios):
        self.app.toast(_("BIOS {version} wird geladen …").format(version=bios["latest"]))

        def done(folder):
            if isinstance(folder, Exception):
                self.app.toast(_("Download fehlgeschlagen: {error}").format(error=folder))
                return
            if bios.get("windows"):
                body = _("Gespeichert in {folder}.\n\nZum Installieren das ASUS-BIOS-Programm im Ordner starten. "
                         "Netzteil anschließen; während des Updates nicht ausschalten.").format(folder=folder)
            else:
                body = _("Gespeichert in {folder}.\n\nSo wird es installiert (ASUS EZ Flash, ohne Windows):\n"
                         "1. Die Datei aus dem Ordner auf einen FAT32-USB-Stick kopieren.\n"
                         "2. Netzteil anschließen und neu starten, beim ASUS-Logo F2 drücken.\n"
                         "3. Advanced → ASUS EZ Flash Utility → Datei auf dem Stick auswählen.\n"
                         "Während des Updates nicht ausschalten.").format(folder=folder)
            dlg = AlertDialog(self.window(), _("BIOS {version} heruntergeladen").format(version=bios["latest"]),
                              body, [("close", _("Schließen"), None), ("open", _("Ordner öffnen"), "suggested")],
                              default="open", close_response="close")
            if dlg.exec_response() == "open":
                os.startfile(str(folder))       # noqa: S606
        self._async(lambda: updates.download_bios(bios), done)
