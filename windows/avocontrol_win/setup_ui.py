"""Avocontrol-Setup.exe: kleines Installationsfenster im Avocontrol-Design.

Ein Klick auf „Installieren“ – danach startet Avocontrol von selbst.
„/SILENT“ (Aktualisierung aus der App): ohne Fenster installieren und Avocontrol neu starten.
"""
import os
import sys
import threading
from pathlib import Path

from . import VERSION, i18n, install
from .i18n import _


def payload_path():
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent / "dist"))
    for cand in (base / "payload.zip", base / "Avocontrol-Windows.zip"):
        if cand.exists():
            return cand
    raise FileNotFoundError("payload.zip")


def silent(source=None):
    exe = install.install(source or payload_path(), desktop=install.desktop_link().exists())
    install.launch(exe)
    return 0


def main(argv=None, source=None):
    """source: entpackter Avocontrol-Ordner (Start aus dem ZIP); sonst das eingebettete payload.zip."""
    argv = sys.argv[1:] if argv is None else argv
    from .config import stored_language
    i18n.set_language(stored_language())
    if any(a.upper() in ("/SILENT", "/VERYSILENT", "--SILENT") for a in argv):
        return silent(source)

    from PySide6.QtCore import QObject, Qt, Signal
    from PySide6.QtWidgets import QApplication, QProgressBar, QWidget

    from . import winapi
    from .widgets import STYLE, Check, SmallButton, app_icon, label, logo_pixmap, vbox, hbox

    app = QApplication(sys.argv[:1])
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE + """
        QProgressBar { background: #2E2E2E; border: none; border-radius: 3px; height: 6px; }
        QProgressBar::chunk { background: #3AAEEF; border-radius: 3px; }
    """)
    app.setWindowIcon(app_icon())

    class Bridge(QObject):
        progress = Signal(int)
        finished = Signal(object)

    class Window(QWidget):
        def showEvent(self, e):          # noqa: N802
            super().showEvent(e)
            winapi.dark_title_bar(int(self.winId()))

    win = Window(None, Qt.Window | Qt.CustomizeWindowHint | Qt.WindowTitleHint | Qt.WindowCloseButtonHint
                | Qt.MSWindowsFixedSizeDialogHint)
    win.setObjectName("ghRoot")
    win.setWindowTitle(_("Avocontrol installieren"))
    root = vbox(win, 0, (24, 22, 24, 20))

    top = hbox(None, 16)
    logo = label("")
    logo.setPixmap(logo_pixmap(64))
    logo.setFixedSize(64, 64)
    top.addWidget(logo, 0, Qt.AlignTop)
    head = vbox(None, 2)
    name = label("Avocontrol")
    name.setStyleSheet("font-size: 22px; font-weight: 700;")
    head.addWidget(name)
    head.addWidget(label(f"Version {VERSION}", "gh-dim-label"))
    text = label(_("Leistung, Lüfter, Grafikkarte, Bildschirm und Beleuchtung deines ASUS-Laptops "
                   "an einem Ort."), wrap=True)
    text.setStyleSheet("padding-top: 6px;")
    head.addWidget(text)
    top.addLayout(head, 1)
    root.addLayout(top)
    root.addSpacing(18)

    desktop = Check(_("Desktop-Verknüpfung anlegen"), True, lambda _a: None)
    root.addWidget(desktop)
    root.addSpacing(6)
    where = label(_("Wird installiert in: {folder}").format(folder=install.install_dir()), "caption", wrap=True)
    root.addWidget(where)
    root.addSpacing(14)

    bar = QProgressBar()
    bar.setRange(0, 100)
    bar.setTextVisible(False)
    bar.setFixedHeight(6)
    bar.hide()
    root.addWidget(bar)
    status = label("", "gh-dim-label")
    root.addWidget(status)
    root.addStretch(1)

    buttons = hbox(None, 8)
    buttons.addStretch(1)
    cancel = SmallButton(_("Abbrechen"))
    cancel.setFixedWidth(110)
    go = SmallButton(_("Aktualisieren") if install.installed_version() else _("Installieren"), main=True)
    go.setFixedWidth(140)
    go.setDefault(True)
    buttons.addWidget(cancel)
    buttons.addWidget(go)
    root.addLayout(buttons)

    bridge = Bridge()
    bridge.progress.connect(bar.setValue)

    def finished(result):
        if isinstance(result, Exception):
            bar.hide()
            status.setText(_("Installation fehlgeschlagen: {error}").format(error=result))
            status.setProperty("gh", "new")
            status.style().unpolish(status)
            status.style().polish(status)
            go.setEnabled(True)
            cancel.setEnabled(True)
            return
        status.setText(_("Fertig – Avocontrol wird gestartet …"))
        install.launch(result)
        from PySide6.QtCore import QTimer
        QTimer.singleShot(1200, app.quit)
    bridge.finished.connect(finished)

    def start():
        go.setEnabled(False)
        cancel.setEnabled(False)
        desktop.setEnabled(False)
        bar.show()
        status.setText(_("Wird installiert …"))
        want_desktop = desktop.isChecked()

        def run():
            try:
                res = install.install(source or payload_path(), desktop=want_desktop,
                                      progress=lambda p, _t="": bridge.progress.emit(p))
            except Exception as e:      # noqa: BLE001 – im Fenster anzeigen
                res = e
            bridge.finished.emit(res)
        threading.Thread(target=run, daemon=True).start()

    go.clicked.connect(start)
    cancel.clicked.connect(app.quit)
    win.setFixedSize(480, 300)
    win.show()
    shot = os.environ.get("AVOCONTROL_SETUP_SCREENSHOT")      # Debug/CI: Fenster als PNG speichern
    if shot:
        from PySide6.QtCore import QTimer
        QTimer.singleShot(800, lambda: (win.grab().save(shot), app.quit()))
    return app.exec()
