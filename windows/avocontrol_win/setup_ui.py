"""Avocontrol-Setup.exe: schlichtes, helles Installationsfenster wie bei normalen Windows-Programmen.

Logo, Zielordner mit „Durchsuchen …“, „Installieren“ – danach startet Avocontrol von selbst (im Infobereich).
„/SILENT“ (Aktualisierung aus der App): ohne Fenster in den bisherigen Ordner installieren und neu starten.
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


def silent_log_path():
    return Path(os.environ.get("TEMP") or os.environ.get("TMP") or Path.home()) / "Avocontrol-Setup.log"


def silent(source=None):
    """Ohne Fenster installieren (Aktualisierung aus der App). Jeder Schritt landet in
    %TEMP%\\Avocontrol-Setup.log – ohne Konsole (console=False) ist das die einzige Spur, wenn etwas hängt."""
    import time
    path = silent_log_path()

    def note(text):
        try:
            with open(path, "a", encoding="utf-8") as f:
                f.write(f"{time.strftime('%H:%M:%S')} [{os.getpid()}] {text}\n")
        except OSError:
            pass

    note(f"silent setup {VERSION} start, source={source or 'payload'}")
    try:
        exe = install.install(source or payload_path(), folder=install.install_dir(),
                              progress=lambda p, step="": note(f"{p:3d}% {step}"))
        note(f"installed: {exe}")
        note(install.launch(exe))
        note("exit 0")
        return 0
    except Exception as e:      # noqa: BLE001 – Exitcode statt stillem Absturz
        import traceback
        note(f"FAILED: {e!r}\n" + "".join(traceback.format_exc().splitlines(True)[-6:]))
        return 1


def error_text(e):
    code = str(e)
    if code == "folder_not_empty":
        return _("Der Ordner ist nicht leer. Bitte einen leeren Ordner wählen.")
    if code == "no_access":
        return _("Kein Schreibzugriff auf diesen Ordner. Bitte einen anderen Ordner wählen.")
    return _("Installation fehlgeschlagen: {error}").format(error=e)


def main(argv=None, source=None):
    """source: entpackter Avocontrol-Ordner (Start aus dem ZIP); sonst das eingebettete payload.zip."""
    argv = sys.argv[1:] if argv is None else argv
    from .config import stored_language
    i18n.set_language(stored_language())
    if any(a.upper() in ("/SILENT", "/VERYSILENT", "--SILENT") for a in argv):
        return silent(source)

    from PySide6.QtCore import QObject, Qt, QTimer, Signal
    from PySide6.QtGui import QColor, QFont, QPalette
    from PySide6.QtWidgets import (QApplication, QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit,
                                   QProgressBar, QPushButton, QStyleFactory, QVBoxLayout, QWidget)

    from .widgets import app_icon, logo_pixmap

    app = QApplication(sys.argv[:1])
    if "windowsvista" in [s.lower() for s in QStyleFactory.keys()]:
        app.setStyle("windowsvista")             # natives, helles Windows-Aussehen
    pal = app.palette()
    for role in (QPalette.Window, QPalette.Base):
        pal.setColor(role, QColor("#FFFFFF"))
    pal.setColor(QPalette.WindowText, QColor("#1A1A1A"))
    app.setPalette(pal)
    f = QFont("Segoe UI")
    f.setPointSize(9)
    app.setFont(f)
    app.setWindowIcon(app_icon())

    class Bridge(QObject):
        progress = Signal(int)
        finished = Signal(object)

    win = QWidget(None, Qt.Window | Qt.CustomizeWindowHint | Qt.WindowTitleHint | Qt.WindowCloseButtonHint
                  | Qt.MSWindowsFixedSizeDialogHint)
    win.setWindowTitle(_("Avocontrol installieren"))
    win.setAutoFillBackground(True)
    root = QVBoxLayout(win)
    root.setContentsMargins(24, 20, 24, 16)
    root.setSpacing(0)

    top = QHBoxLayout()
    top.setSpacing(14)
    logo = QLabel()
    logo.setPixmap(logo_pixmap(56))
    logo.setFixedSize(56, 56)
    top.addWidget(logo, 0, Qt.AlignTop)
    head = QVBoxLayout()
    head.setSpacing(2)
    name = QLabel("Avocontrol")
    nf = QFont("Segoe UI Semibold")
    nf.setPointSize(15)
    name.setFont(nf)
    head.addWidget(name)
    ver = QLabel(f"Version {VERSION}")
    ver.setStyleSheet("color: #6B6B6B;")
    head.addWidget(ver)
    head.addStretch(1)
    top.addLayout(head, 1)
    root.addLayout(top)
    root.addSpacing(18)

    root.addWidget(QLabel(_("Installieren in:")))
    root.addSpacing(4)
    row = QHBoxLayout()
    row.setSpacing(6)
    path = QLineEdit(str(install.install_dir()))
    path.setMinimumHeight(26)
    browse = QPushButton(_("Durchsuchen …"))
    browse.setMinimumHeight(26)
    row.addWidget(path, 1)
    row.addWidget(browse)
    root.addLayout(row)
    root.addSpacing(6)
    hint = QLabel(_("Avocontrol startet danach automatisch und ist unten rechts im Infobereich der "
                    "Taskleiste zu finden."))
    hint.setWordWrap(True)
    hint.setStyleSheet("color: #6B6B6B;")
    root.addWidget(hint)
    root.addSpacing(14)

    bar = QProgressBar()
    bar.setRange(0, 100)
    bar.setTextVisible(False)
    bar.setFixedHeight(14)
    bar.hide()
    root.addWidget(bar)
    status = QLabel("")
    status.setWordWrap(True)
    root.addWidget(status)
    root.addStretch(1)

    line = QFrame()
    line.setFrameShape(QFrame.HLine)
    line.setStyleSheet("color: #E5E5E5;")
    root.addWidget(line)
    root.addSpacing(12)
    buttons = QHBoxLayout()
    buttons.addStretch(1)
    go = QPushButton(_("Aktualisieren") if install.installed_version() else _("Installieren"))
    cancel = QPushButton(_("Abbrechen"))
    for b in (go, cancel):
        b.setMinimumSize(96, 28)
        buttons.addWidget(b)
    go.setDefault(True)
    go.setAutoDefault(True)
    root.addLayout(buttons)

    def pick():
        start = path.text() if Path(path.text()).parent.exists() else str(install.default_dir().parent)
        chosen = QFileDialog.getExistingDirectory(win, _("Zielordner wählen"), start)
        if chosen:
            path.setText(str(install.target_folder(chosen)))
    browse.clicked.connect(pick)

    bridge = Bridge()
    bridge.progress.connect(bar.setValue)

    def set_busy(busy):
        for w in (go, cancel, browse, path):
            w.setEnabled(not busy)

    def finished(result):
        if isinstance(result, Exception):
            bar.hide()
            status.setStyleSheet("color: #C42B1C;")
            status.setText(error_text(result))
            set_busy(False)
            return
        status.setStyleSheet("")
        status.setText(_("Fertig – Avocontrol wird gestartet …"))
        install.launch(result)
        QTimer.singleShot(1200, app.quit)
    bridge.finished.connect(finished)

    def start():
        folder = install.target_folder(path.text().strip() or install.default_dir())
        path.setText(str(folder))
        problem = install.check_target(folder)
        if problem:
            finished(install.InstallError(problem))
            return
        set_busy(True)
        bar.setValue(0)
        bar.show()
        status.setStyleSheet("")
        status.setText(_("Wird installiert …"))

        def run():
            try:
                res = install.install(source or payload_path(), folder=folder,
                                      progress=lambda p, _t="": bridge.progress.emit(p))
            except Exception as e:      # noqa: BLE001 – im Fenster anzeigen
                res = e
            bridge.finished.emit(res)
        threading.Thread(target=run, daemon=True).start()

    go.clicked.connect(start)
    cancel.clicked.connect(app.quit)
    win.setFixedSize(470, 290)
    win.show()
    shot = os.environ.get("AVOCONTROL_SETUP_SCREENSHOT")      # Debug/CI: Fenster als PNG speichern
    if shot:
        QTimer.singleShot(800, lambda: (win.grab().save(shot), app.quit()))
    return app.exec()
