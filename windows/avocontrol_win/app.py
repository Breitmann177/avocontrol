"""Anwendung wie avocontrol/app.py (Linux): Fenster, Tray, Hotkeys, Telemetrie-Takt, Updates.

Fenster haben eine feste Größe (nicht veränderbar) und eine dunkle Windows-Titelleiste mit nur ✕.
"""
import argparse
import json
import logging
import logging.handlers
import os
import shlex
import subprocess
import sys
from pathlib import Path

from . import APP_NAME, GHELPER_BASE, REPO, VERSION, i18n, winapi
from .config import Config, config_dir, stored_language

UPDATE_INTERVAL_MS = 12 * 3600 * 1000
log = logging.getLogger("avocontrol")


def setup_logging():
    log.setLevel(logging.INFO)
    try:
        d = config_dir()
        d.mkdir(parents=True, exist_ok=True)
        h = logging.handlers.RotatingFileHandler(d / "avocontrol.log", maxBytes=512_000, backupCount=1,
                                                 encoding="utf-8")
        h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        log.addHandler(h)
    except OSError:
        pass
    if sys.stderr is not None:
        log.addHandler(logging.StreamHandler())
    return log


def parse_args(argv):
    p = argparse.ArgumentParser(prog="Avocontrol")
    p.add_argument("--hidden", action="store_true", help="start in the notification area")
    p.add_argument("--demo", action="store_true", help="simulated laptop, no hardware access")
    p.add_argument("--no-apply", action="store_true", help="do not write anything to the hardware")
    p.add_argument("--fans", action="store_true", help="open the fans window at start")
    p.add_argument("--extra", action="store_true", help="open the extra window at start")
    p.add_argument("--updates", action="store_true", help="open the updates window at start")
    p.add_argument("--selftest", action="store_true", help="print a JSON report and exit")
    p.add_argument("--report", metavar="JSON", help="with --selftest: also write the report to this file")
    p.add_argument("--screenshot", metavar="PNG", help="save the windows as images and exit")
    p.add_argument("--uninstall", action="store_true", help="remove Avocontrol (settings are kept)")
    p.add_argument("--portable", action="store_true", help="run from this folder without installing")
    p.add_argument("--yes", action="store_true", help="with --uninstall: do not ask")
    return p.parse_args(argv)


def offer_install(args):
    """Doppelklick auf Avocontrol.exe im entpackten ZIP (nicht im Installationsordner) → Installationsfenster."""
    from . import install
    exe = Path(sys.executable)
    if not winapi.WINDOWS or exe.name.lower() != "avocontrol.exe" or getattr(sys, "frozen", False):
        return False
    if any((args.hidden, args.demo, args.no_apply, args.selftest, args.screenshot, args.fans, args.extra,
            args.updates, args.portable)):
        return False
    try:
        return exe.parent.resolve() != install.install_dir().resolve() and (exe.parent / "app").is_dir()
    except OSError:
        return False


def uninstall(ask=True):
    """„Installierte Apps“ → Deinstallieren: nachfragen, laufende Instanz beenden, alles entfernen."""
    import ctypes

    from . import install
    from .i18n import _
    if ask and ctypes.windll.user32.MessageBoxW(None, _("Avocontrol von diesem Computer entfernen? "
                                                "Deine Einstellungen bleiben erhalten."),
                                        "Avocontrol", 0x00000004 | 0x00000020 | 0x00040000) != 6:   # Ja/Nein
        return 1
    import os
    me = os.getpid()
    subprocess.run(["taskkill", "/F", "/FI", f"PID ne {me}", "/IM", "Avocontrol.exe"], capture_output=True,
                   creationflags=winapi.NO_WINDOW)
    here = Path(sys.executable).parent
    install.uninstall(here if install.is_avocontrol_folder(here) else None)
    return 0


def selftest(args):
    """Hardware-Bericht ohne Fenster (CI und Fehlerberichte)."""
    from .acpi import open_acpi
    from .controller import Controller
    from .keyboard import Keyboard, hid
    acpi = open_acpi(demo=args.demo)
    cfg = Config()
    ctl = Controller(cfg, acpi, Keyboard(acpi), dry_run=True)
    ctl.startup(apply=False)
    ctl.wait_idle()
    t = ctl._read_telemetry(True)
    report = {
        "version": VERSION,
        "windows": winapi.WINDOWS,
        "model": winapi.model_title(),
        "board": winapi.board_name(),
        "bios": winapi.bios_version(),
        "cpu": winapi.cpu_name(),
        "atkacpi": acpi.connected,
        "caps": ctl.caps,
        "gpu": ctl.gpu_hw,
        "display": winapi.internal_panel(),
        "refresh": {"current": ctl.current_hz, "rates": ctl.rates},
        "hidapi": hid is not None,
        "telemetry": t.__dict__ if t is not None else None,
        "config": str(cfg.file),
    }
    text = json.dumps(report, indent=2, default=str)
    if args.report:
        with open(args.report, "w", encoding="utf-8") as f:
            f.write(text)
    if sys.stdout is not None:          # die Fenster-.exe hat keine Konsole
        print(text)
    return 0


# --------------------------------------------------------------------------- Tastatur-Simulation
VK_VOLUME_MUTE, VK_VOLUME_DOWN, VK_VOLUME_UP, VK_MEDIA_PLAY_PAUSE = 0xAD, 0xAE, 0xAF, 0xB3
VK_LWIN, VK_SHIFT = 0x5B, 0x10
KEYEVENTF_KEYUP, KEYEVENTF_EXTENDEDKEY = 0x2, 0x1


def press(*vks):
    import ctypes
    user32 = ctypes.windll.user32
    for vk in vks:
        user32.keybd_event(vk, 0, KEYEVENTF_EXTENDEDKEY, 0)
    for vk in reversed(vks):
        user32.keybd_event(vk, 0, KEYEVENTF_EXTENDEDKEY | KEYEVENTF_KEYUP, 0)


def main(argv=None):
    args = parse_args(sys.argv[1:] if argv is None else argv)
    setup_logging()
    i18n.set_language(stored_language())
    if args.selftest:
        return selftest(args)
    if args.uninstall:
        return uninstall(ask=not args.yes)
    if offer_install(args):
        from .setup_ui import main as setup_main
        return setup_main([], source=Path(sys.executable).parent)
    if args.screenshot:
        import faulthandler
        faulthandler.dump_traceback_later(90, exit=True)   # in CI nie hängen bleiben
    return App(args).run()


class App:
    def __init__(self, args):
        from PySide6.QtCore import QObject, Qt, Signal
        from PySide6.QtWidgets import QApplication

        if hasattr(Qt, "HighDpiScaleFactorRoundingPolicy"):
            QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
        self.args = args
        # Etwas kompakter als die GTK-Maße (Windows skaliert z. B. mit 150 %); Fonts und Maße gleichmäßig
        os.environ.setdefault("QT_SCALE_FACTOR", "0.85")
        try:            # eigene Taskleisten-Gruppe und eigenes Symbol (Avocontrol.exe ist die Python-Laufzeit)
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Breitmann177.Avocontrol")
        except (AttributeError, OSError):
            pass
        self.qapp = QApplication(sys.argv[:1])

        class Poster(QObject):
            call = Signal(object)
        self._poster = Poster()
        self._poster.call.connect(lambda fn: fn(), Qt.QueuedConnection)

    def post(self, fn):
        """Aufruf aus einem beliebigen Thread im Qt-Thread ausführen."""
        self._poster.call.emit(fn)

    # ------------------------------------------------------------------ Start
    def run(self):
        from PySide6.QtCore import QTimer
        from PySide6.QtNetwork import QLocalServer, QLocalSocket

        from .acpi import open_acpi
        from .controller import Controller
        from .hotkeys import Hotkeys
        from .keyboard import Keyboard
        from .widgets import STYLE, app_icon

        args, qapp = self.args, self.qapp
        qapp.setApplicationName(APP_NAME)
        qapp.setQuitOnLastWindowClosed(False)
        qapp.setStyle("Fusion")
        qapp.setStyleSheet(STYLE)
        qapp.setWindowIcon(app_icon())

        # Nur eine Instanz: ein zweiter Start holt das vorhandene Fenster nach vorne
        server_name = "Avocontrol-" + os.environ.get("USERNAME", "user")
        if not args.screenshot:
            sock = QLocalSocket()
            sock.connectToServer(server_name)
            if sock.waitForConnected(400):
                sock.write(b"show")
                sock.waitForBytesWritten(400)
                sock.disconnectFromServer()
                return 0
            QLocalServer.removeServer(server_name)
            self.server = QLocalServer()
            self.server.newConnection.connect(self._on_second_instance)
            self.server.listen(server_name)

        dry_run = bool(args.no_apply or args.screenshot)
        self.cfg = Config()
        i18n.set_language(self.cfg["language"])
        acpi = open_acpi(demo=args.demo)
        self.ctl = ctl = Controller(self.cfg, acpi, Keyboard(acpi), post=self.post, dry_run=dry_run)
        ctl.toast = self.toast
        ctl.osd = self.osd
        ctl.ask_reboot = self.ask_reboot
        ctl.ask_logout = self.ask_logout
        ctl.ask_eco_busy = self.ask_eco_busy
        ctl.ask_restart_app = self.ask_restart_app
        ctl.ask_gamma_unlock = self.ask_gamma_unlock
        if not acpi.connected and not args.demo:
            log.warning("ATKACPI not available")

        # Tastenkürzel zuerst: sie funktionieren dann schon, während das Fenster aufgebaut wird
        self.hotkeys = Hotkeys(lambda: self.cfg["keybinds"], self.on_hotkey, self.post,
                               on_fn_lock=lambda: self.ctl.set_fn_lock(not self.cfg["fn_lock"]))

        self.fans_window = self.extra_window = self.updates_window = None
        self.refresh_window = None
        self.pending_release = None
        ctl.refresh_display()            # Hz-Werte vor dem Aufbau der Bildschirm-Kacheln
        self._build_main()
        self._build_tray()
        ctl.connect(self._on_event)
        ctl.visible = self._any_window_visible
        ctl.startup(apply=not dry_run)

        self._tick = QTimer()
        self._tick.timeout.connect(ctl.tick)
        self._tick.start(1000)
        self._color = QTimer()
        self._color.timeout.connect(ctl.reassert_color)
        self._color.start(5000)
        if not dry_run:
            QTimer.singleShot(60_000, self._auto_update_check)
            self._upd = QTimer()
            self._upd.timeout.connect(self._auto_update_check)
            self._upd.start(UPDATE_INTERVAL_MS)
        self._power_hook()

        if not args.hidden or args.screenshot:
            self.show_window()
        if args.fans:
            self.toggle_fans()
        if args.extra:
            self.open_extra()
        if args.updates:
            self.open_updates()
        if args.screenshot:
            QTimer.singleShot(3000, lambda: self._screenshot(args.screenshot))
        if not acpi.connected and not args.demo and not args.screenshot:
            QTimer.singleShot(800, lambda: self.toast(self._t("ASUS-Treiber (ATKACPI) nicht gefunden.")))
        return qapp.exec()

    @staticmethod
    def _t(text):
        from .i18n import _
        return _(text)

    def _on_second_instance(self):
        c = self.server.nextPendingConnection()
        if c is not None:
            c.readyRead.connect(lambda: (c.readAll(), self.show_window()))

    # ------------------------------------------------------------------ Fenster
    def _make_window(self, title, content, on_close=None):
        """Feste Größe, nur ✕ in der (dunklen) Titelleiste – wie Adw.Window(resizable=False)."""
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import QWidget

        from .widgets import ToastOverlay, vbox

        class Win(QWidget):
            def closeEvent(self, e):        # noqa: N802
                e.ignore()
                self.hide()
                if on_close:
                    on_close()

            def showEvent(self, e):         # noqa: N802
                super().showEvent(e)
                winapi.dark_title_bar(int(self.winId()))

        if getattr(self, "_owner", None) is None:
            # Unsichtbares Besitzerfenster: Fenster mit Besitzer bekommen keinen Taskleisten-Knopf –
            # Avocontrol lebt wie G-Helper nur im Infobereich (Tray).
            self._owner = QWidget()
            self._owner.winId()
        w = Win(self._owner, Qt.Window | Qt.CustomizeWindowHint | Qt.WindowTitleHint | Qt.WindowCloseButtonHint
                | Qt.MSWindowsFixedSizeDialogHint)
        w.setObjectName("ghRoot")
        w.setWindowTitle(title)
        vbox(w, 0).addWidget(content)
        w.toasts = ToastOverlay(w)
        return w

    @staticmethod
    def _fix_size(w, width=None, height=None):
        w.adjustSize()
        hint = w.sizeHint()
        w.setFixedSize(width or hint.width(), height or hint.height())

    def _build_main(self):
        from .ui_main import MainPanel
        self.main = MainPanel(self.ctl, self.toggle_fans, self.open_extra, self.hide_window, self.open_updates,
                              self.open_about)
        self.window = self._make_window(f"Avocontrol - {winapi.model_title()}", self.main)
        self._fix_size(self.window)
        self.main.layout_changed = lambda: self._fix_size(self.window)

    def show_window(self):
        w = self.window
        if not w.isVisible():
            self._fix_size(w)
            self._place_main()
        w.showNormal()
        w.raise_()
        w.activateWindow()

    def _place_main(self):
        """Wie G-Helper: unten rechts über der Taskleiste."""
        screen = self.qapp.primaryScreen().availableGeometry()
        fw = self.window.frameGeometry()
        frame_extra = fw.height() - self.window.height() if fw.height() > self.window.height() else 32
        x = screen.right() - self.window.width() - 12
        y = screen.bottom() - self.window.height() - frame_extra - 12
        self.window.move(max(screen.left(), x), max(screen.top(), y))

    def hide_window(self):
        self.window.hide()

    def toggle_window(self, force_show=False):
        if self.window.isVisible() and not force_show:          # wie Linux: sichtbar → verstecken
            self.window.hide()
        else:
            self.show_window()

    def toggle_fans(self):
        """Button „Lüfter + Leistung“ öffnet/schließt das Fenster links neben dem Hauptfenster."""
        if self.fans_window is None:
            from .ui_fans import FansPanel
            self.fans = FansPanel(self.ctl)
            self.fans_window = self._make_window(self._t("Lüfter und Leistung - {cpu}").format(
                cpu=winapi.cpu_name()), self.fans)
            self._fix_size(self.fans_window)
        w = self.fans_window
        if w.isVisible():
            w.hide()
            return
        mg = self.window.frameGeometry()
        screen = self.qapp.primaryScreen().availableGeometry()
        x = mg.left() - w.width() - 16 - 10
        y = mg.bottom() - w.height() - 31
        w.move(max(screen.left(), x), max(screen.top(), y))
        w.show()
        w.raise_()
        w.activateWindow()

    def open_extra(self):
        if self.extra_window is None:
            from .ui_extra import ExtraPanel
            self.extra = ExtraPanel(self)
            self.extra_window = self._make_window(self._t("Extra-Einstellungen"), self.extra)
            self.extra_window.setFixedSize(500, 760)
        w = self.extra_window
        if not w.isVisible() and self.window.isVisible():
            mg = self.window.frameGeometry()
            w.move(max(0, mg.left() - w.width() - 26), max(0, mg.top()))
        w.show()
        w.raise_()
        w.activateWindow()

    def open_updates(self):
        from .ui_updates import UpdatesWindow
        if self.updates_window is None:
            self.updates = UpdatesWindow(self, self.main.set_update_available)
            self.updates_window = self._make_window(self.updates.title, self.updates)
            self.updates_window.setFixedSize(800, 640)
        else:
            self.updates.check()
        w = self.updates_window
        w.show()
        w.raise_()
        w.activateWindow()

    def open_about(self):
        from .widgets import AlertDialog
        body = (f"Version {VERSION}\n\n" + self._t("Steuerung für ASUS-Laptops unter Windows.") + "\n\n"
                + self._t("Vorbild") + f": G-Helper {GHELPER_BASE} (seerge)\nGPL-3.0 · Breitmann177")
        dlg = AlertDialog(self.window, "Avocontrol", body,
                          [("close", self._t("Schließen"), None), ("web", "GitHub", "suggested")],
                          default="close", close_response="close")
        if dlg.exec_response() == "web":
            winapi.open_url(f"https://github.com/{REPO}")

    # ------------------------------------------------------------------ Rückmeldungen
    def toast(self, msg):
        log.info("[toast] %s", msg)
        for w in (self.extra_window, self.fans_window, self.updates_window, self.window):
            if w is not None and w.isVisible() and w.isActiveWindow():
                w.toasts.show_text(msg)
                return
        if self.window.isVisible():
            self.window.toasts.show_text(msg)
        elif getattr(self, "tray", None) is not None:
            self.tray.showMessage("Avocontrol", msg, self.tray.icon(), 4000)

    def osd(self, title, body=""):
        if not self.cfg["overlay"]:
            return
        self.tray.showMessage(title, body or " ", self.tray.icon(), 1500)

    def _dialog(self, heading, body, responses, default=None, close_response=None, parent=None):
        from .widgets import AlertDialog
        parent = parent or self.window
        if parent is self.window and not self.window.isVisible():
            self.show_window()
        return AlertDialog(parent, heading, body, responses, default, close_response).exec_response()

    def ask_reboot(self, msg):
        r = self._dialog(self._t("Neustart erforderlich"), msg,
                         [("later", self._t("Später"), None), ("reboot", self._t("Jetzt neu starten"), "destructive")],
                         default="later", close_response="later")
        if r == "reboot":
            self.cfg.save()
            winapi.reboot()

    def ask_logout(self, msg):
        r = self._dialog(self._t("Abmelden erforderlich"), msg,
                         [("later", self._t("Später"), None), ("logout", self._t("Jetzt abmelden"), "suggested")],
                         default="later", close_response="later")
        if r == "logout":
            self.cfg.save()
            winapi.logoff()

    def ask_eco_busy(self, names, retry, schedule):
        r = self._dialog(self._t("Eco Modus"),
                         self._t("Diese Programme verwenden die RTX: {names}.\n\n"
                                 "Speichere deine Arbeit und schließe die Programme, "
                                 "oder merke Eco für den nächsten Neustart vor.").format(names=names),
                         [("cancel", self._t("Abbrechen"), None), ("retry", self._t("Erneut versuchen"), None),
                          ("schedule", self._t("Nach Neustart"), "suggested")],
                         default="cancel", close_response="cancel")
        if r == "retry":
            retry()
        elif r == "schedule":
            schedule()

    def ask_gamma_unlock(self):
        r = self._dialog(self._t("Stärkeres Dimmen freischalten"),
                         self._t("Windows begrenzt das Dimmen über die Farbtabelle der Grafikkarte auf etwa 50 %. "
                                 "Avocontrol kann die Grenze einmalig aufheben (Registry-Wert GdiIcmGammaRange, "
                                 "Administratorrechte nötig). Danach ist ein Neustart nötig."),
                         [("cancel", self._t("Abbrechen"), None), ("unlock", self._t("Freischalten"), "suggested")],
                         default="unlock", close_response="cancel")
        if r == "unlock":
            self.ctl.unlock_gamma()

    def ask_restart_app(self):
        parent = self.extra_window if self.extra_window is not None and self.extra_window.isVisible() else None
        r = self._dialog(self._t("Sprache geändert"),
                         self._t("Avocontrol muss neu gestartet werden, damit die neue Sprache überall angezeigt wird."),
                         [("later", self._t("Später"), None),
                          ("restart", self._t("Jetzt neu starten (Avocontrol)"), "suggested")],
                         default="restart", close_response="later", parent=parent)
        if r == "restart":
            self.restart_app()

    def restart_app(self):
        self.cfg.save()
        if getattr(sys, "frozen", False):
            argv = [sys.executable]
        else:
            argv = [sys.executable, "-m", "avocontrol_win"]
        if not self.window.isVisible():
            argv.append("--hidden")
        self.server.close()
        subprocess.Popen(argv, close_fds=True, cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        self.quit()

    def _any_window_visible(self):
        return any(w is not None and w.isVisible() for w in (self.window, self.fans_window, self.extra_window,
                                                              self.updates_window, self.refresh_window))

    def quit(self, code=0):
        self.cfg.save()
        self.tray.hide()
        self.qapp.exit(code)  # nicht quit(): Qt 6 schließt dabei erst alle Fenster, unsere verstecken sich nur

    # ------------------------------------------------------------------ Tray
    def _build_tray(self):
        from PySide6.QtWidgets import QMenu, QSystemTrayIcon

        from .widgets import app_icon
        self.tray = QSystemTrayIcon(app_icon())
        self.tray.setToolTip("Avocontrol")
        self.menu = QMenu()
        self.menu.aboutToShow.connect(self._fill_tray_menu)
        self.tray.setContextMenu(self.menu)
        self.tray.activated.connect(self._tray_activated)
        self.tray.show()

    def _tray_activated(self, reason):
        from PySide6.QtWidgets import QSystemTrayIcon
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            self.toggle_window()

    def _fill_tray_menu(self):
        from PySide6.QtGui import QActionGroup
        m = self.menu
        m.clear()
        m.addAction(self._t("Avocontrol öffnen"), lambda: self.toggle_window(force_show=True))
        m.addSeparator()
        cur = self.cfg["current_mode"]
        group = QActionGroup(m)
        for mid in self.cfg["mode_order"]:
            a = m.addAction(self.ctl.mode_name(mid), lambda m_=mid: self.ctl.set_mode(m_))
            a.setCheckable(True)
            a.setChecked(mid == cur)
            group.addAction(a)
        if self.ctl.caps["dgpu"]:
            m.addSeparator()
            pref = self.cfg["gpu_pref"]
            g2 = QActionGroup(m)
            for gid, text in (("eco", self._t("Eco")), ("standard", self._t("Standard")),
                              ("optimized", self._t("Optimiert"))):
                checked = pref == "optimized" if gid == "optimized" else (self.ctl.gpu_hw == gid and pref != "optimized")
                a = m.addAction(text, lambda g=gid: self.ctl.set_gpu(g))
                a.setCheckable(True)
                a.setChecked(checked)
                g2.addAction(a)
        m.addSeparator()
        m.addAction(self._t("Beenden"), self.quit)

    def _on_event(self, ev, data):
        if ev == "telemetry":
            t = data
            tip = f"{self.ctl.mode_label()} · GPU: {self.ctl.gpu_label()}"
            if t.cpu_temp is not None:
                tip += self._t(" · CPU {temp}°C").format(temp=f"{t.cpu_temp:.0f}")
            if t.battery is not None:
                tip += self._t(" · Akku {percent}%").format(percent=f"{t.battery:.0f}")
            self.tray.setToolTip(tip)

    # ------------------------------------------------------------------ Strom (Netzteil an/ab, Standby)
    def _power_hook(self):
        """WM_POWERBROADCAST: Netzteil-Wechsel sofort, Aufwachen nach Standby (tick() erkennt es zusätzlich)."""
        from PySide6.QtCore import QAbstractNativeEventFilter

        app = self

        class Filter(QAbstractNativeEventFilter):
            def nativeEventFilter(self, etype, message):    # noqa: N802
                if etype != b"windows_generic_MSG":
                    return False, 0
                try:
                    import ctypes.wintypes
                    msg = ctypes.wintypes.MSG.from_address(int(message))
                except (TypeError, ValueError):
                    return False, 0
                if msg.message == 0x0218:                    # WM_POWERBROADCAST
                    if msg.wParam == 0x000A:                 # PBT_APMPOWERSTATUSCHANGE
                        app.post(app._power_status_changed)
                    elif msg.wParam in (0x0007, 0x0012):     # PBT_APMRESUMESUSPEND / RESUMEAUTOMATIC
                        app.post(app.ctl.after_resume)
                return False, 0
        self._filter = Filter()
        self.qapp.installNativeEventFilter(self._filter)

    def _power_status_changed(self):
        on_ac, _pct = winapi.power_status()
        if on_ac is not None:
            self.ctl.power_changed(bool(on_ac))

    # ------------------------------------------------------------------ Avocontrol-Updates
    def _auto_update_check(self):
        """Wie G-Helper: höchstens alle 12 Stunden nach einer neuen Version suchen und fragen."""
        from . import updates
        from .ui_updates import run_async
        u = self.cfg["updates"]
        if not u.get("auto", True):
            return

        def done(rel):
            if isinstance(rel, Exception) or not rel or not updates.is_newer(rel["tag"]):
                return
            if rel["tag"] == u.get("skip_version"):
                return
            self.pending_release = rel
            self.main.set_update_available(True)
            self.offer_update(rel)
        run_async(self.post, updates.latest_release, done)
        run_async(self.post, updates.asus_updates, self._bios_checked)

    def _bios_checked(self, res):
        """Neues ASUS-BIOS (Support-API wie G-Helper): Versionsanzeige rot und – einmal je Version – eine Meldung."""
        bios = res.get("bios") if isinstance(res, dict) else None
        if not bios or not bios.get("new"):
            return
        self.main.set_update_available(True)
        u = self.cfg["updates"]
        if u.get("bios_notified") == bios["latest"]:
            return
        u["bios_notified"] = bios["latest"]
        self.cfg["updates"] = u
        self.tray.showMessage(
            self._t("BIOS {version} für {model} ist verfügbar").format(version=bios["latest"],
                                                                       model=res.get("model") or "ASUS"),
            self._t("Installiert ist {version}. Unter Updates steht der Download von ASUS.").format(
                version=res.get("installed") or "?"), self.tray.icon(), 8000)
        try:
            self.tray.messageClicked.disconnect()
        except (RuntimeError, TypeError):
            pass
        self.tray.messageClicked.connect(self.open_updates)

    def offer_update(self, rel):
        version = rel["tag"].lstrip("v")
        if not self.window.isVisible():
            self.tray.showMessage(self._t("Avocontrol {version} ist verfügbar").format(version=version),
                                  self._t("Jetzt herunterladen und installieren?"), self.tray.icon(), 8000)
            try:
                self.tray.messageClicked.disconnect()
            except (RuntimeError, TypeError):
                pass
            self.tray.messageClicked.connect(lambda: self.offer_update(rel) if self.show_window() is None else None)
            return
        r = self._dialog(self._t("Avocontrol {version} ist verfügbar").format(version=version),
                         self._t("Jetzt herunterladen und installieren? Avocontrol startet danach von selbst neu."),
                         [("skip", self._t("Diese Version überspringen"), None), ("later", self._t("Später"), None),
                          ("install", self._t("Installieren"), "suggested")],
                         default="install", close_response="later")
        if r == "install":
            self.install_update(rel)
        elif r == "skip":
            u = self.cfg["updates"]
            u["skip_version"] = rel["tag"]
            self.cfg["updates"] = u

    def install_update(self, rel):
        """Avocontrol-Setup.exe laden und still ausführen; das Setup startet Avocontrol danach neu."""
        from . import updates
        from .ui_updates import run_async
        self.toast(self._t("Avocontrol {version} wird geladen …").format(version=rel["tag"].lstrip("v")))

        def done(res):
            if isinstance(res, Exception):
                self.toast(self._t("Download fehlgeschlagen: {error}").format(error=res))
                winapi.open_url(rel["url"])
                return
            self.cfg.save()
            try:
                updates.run_setup(res)
            except OSError as e:
                self.toast(self._t("Befehl konnte nicht gestartet werden: {error}").format(error=e))
                return
            self.quit()
        run_async(self.post, lambda: updates.download_release(rel), done)

    # ------------------------------------------------------------------ Hotkeys
    def on_hotkey(self, key):
        import ctypes
        b = self.cfg["keybinds"].get(key, {})
        act = b.get("action", "none")
        if act == "toggle_window":
            self.toggle_window()
        elif act == "cycle_mode":
            self.ctl.cycle_mode()
        elif act.startswith("mode_"):
            self.ctl.set_mode(act[5:])
        elif act == "cycle_screen":
            order = ["auto", "min", "max"]
            cur = self.cfg["screen_mode"]
            self.ctl.set_screen(order[(order.index(cur) + 1) % 3] if cur in order else "auto")
        elif act == "mic_mute":
            # WM_APPCOMMAND / APPCOMMAND_MICROPHONE_VOLUME_MUTE – Windows schaltet das Standard-Mikrofon
            hwnd = int(self.window.winId())
            ctypes.windll.user32.SendMessageW(hwnd, 0x0319, hwnd, 24 << 16)
            self.osd(self._t("Mikrofon stummschalten"), "")
        elif act == "mute":
            press(VK_VOLUME_MUTE)
        elif act in ("volume_up", "volume_down"):
            press(VK_VOLUME_UP if act == "volume_up" else VK_VOLUME_DOWN)
        elif act == "play_pause":
            press(VK_MEDIA_PLAY_PAUSE)
        elif act == "screenshot":
            press(VK_LWIN, VK_SHIFT, ord("S"))
        elif act == "aura":
            from .config import KBD_MODES
            modes = KBD_MODES
            cur = self.cfg["kbd"].get("mode")
            self.ctl.set_kbd(mode=modes[(modes.index(cur) + 1) % len(modes)] if cur in modes else modes[0])
        elif act == "lock":
            ctypes.windll.user32.LockWorkStation()
        elif act == "fnlock":
            self.ctl.set_fn_lock(not self.cfg["fn_lock"])
        elif act == "command" and b.get("command"):
            # Eigene Befehlszeile des Nutzers, ohne Shell aufgeteilt (keine Shell-Injektion)
            try:
                argv = shlex.split(b["command"], posix=False)
                argv = [a[1:-1] if len(a) > 1 and a[0] == a[-1] == '"' else a for a in argv]
                if argv:
                    subprocess.Popen(argv, close_fds=True, creationflags=0x00000008)   # DETACHED_PROCESS
            except (OSError, ValueError) as e:
                self.toast(self._t("Befehl konnte nicht gestartet werden: {error}").format(error=e))

    # ------------------------------------------------------------------ Debug
    def _screenshot(self, path):
        """Fenster speichern, das Ergebnis zurücklesen und beenden – Exitcode 1, wenn ein Bild fehlt (CI)."""
        from PySide6.QtGui import QImage
        ok = True
        try:
            shots = [(self.window, path)]
            for w, suffix in ((self.fans_window, "-fans"), (self.extra_window, "-extra"),
                              (self.updates_window, "-updates")):
                if w is not None and w.isVisible():
                    shots.append((w, path.replace(".png", suffix + ".png")))
            for w, p in shots:
                image = QImage(p) if w.grab().save(p) else QImage()
                if image.isNull():
                    print(f"Screenshot NOT saved or unreadable: {p}", flush=True)
                    ok = False
                else:
                    print(f"Screenshot saved: {p} ({image.width()}x{image.height()})", flush=True)
        except Exception:          # noqa: BLE001 – melden und mit Fehler enden statt hängen
            log.exception("screenshot failed")
            ok = False
        finally:
            self.quit(0 if ok else 1)
