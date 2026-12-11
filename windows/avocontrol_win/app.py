"""Start-up, tray icon, single instance, timers and update check."""
import argparse
import json
import logging
import logging.handlers
import os
import sys
import threading
import time

from . import APP_NAME, VERSION, i18n, updates, winapi
from .config import Config, config_dir, stored_language


def setup_logging():
    log = logging.getLogger("avocontrol")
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
    p.add_argument("--no-apply", action="store_true", help="do not apply settings at start")
    p.add_argument("--selftest", action="store_true", help="print a JSON report and exit")
    p.add_argument("--report", metavar="JSON", help="with --selftest: also write the report to this file")
    p.add_argument("--screenshot", metavar="PNG", help="save the windows as images and exit")
    return p.parse_args(argv)


def selftest(args):
    """Hardware report without a window (used by CI and for bug reports)."""
    from .acpi import open_acpi
    from .controller import Controller
    from .keyboard import Keyboard, hid
    acpi = open_acpi(demo=args.demo)
    cfg = Config()
    ctl = Controller(cfg, acpi, Keyboard(acpi))
    ctl.startup(apply=False)
    ctl.wait_idle()
    report = {
        "version": VERSION,
        "windows": winapi.WINDOWS,
        "model": winapi.model_name(),
        "board": winapi.board_name(),
        "bios": winapi.bios_version(),
        "atkacpi": acpi.connected,
        "gpu": ctl.gpu_state,
        "display": ctl.display,
        "refresh": {"current": ctl.current_hz, "rates": ctl.rates},
        "fans": ctl.fans,
        "hidapi": hid is not None,
        "telemetry": ctl.telemetry(),
        "config": str(cfg.file),
    }
    text = json.dumps(report, indent=2, default=str)
    if args.report:
        with open(args.report, "w", encoding="utf-8") as f:
            f.write(text)
    if sys.stdout is not None:          # the windowed .exe has no console
        print(text)
    return 0


def main(argv=None):
    args = parse_args(sys.argv[1:] if argv is None else argv)
    log = setup_logging()
    i18n.set_language(stored_language())
    if args.selftest:
        return selftest(args)
    if args.screenshot:
        import faulthandler
        faulthandler.dump_traceback_later(60, exit=True)   # never hang in CI; show where it stopped

    from PySide6.QtCore import QObject, QTimer, Signal
    from PySide6.QtNetwork import QLocalServer, QLocalSocket
    from PySide6.QtWidgets import QApplication, QMenu, QMessageBox, QSystemTrayIcon

    from .acpi import open_acpi
    from .controller import Controller
    from .i18n import _
    from .keyboard import Keyboard
    from .ui import FansWindow, MainWindow
    from .widgets import STYLE, app_icon, logo_pixmap

    app = QApplication(sys.argv[:1])
    app.setApplicationName(APP_NAME)
    app.setQuitOnLastWindowClosed(False)
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    app.setWindowIcon(app_icon())

    # single instance: a second start shows the running window
    server_name = f"Avocontrol-{os.environ.get('USERNAME') or os.environ.get('USER') or 'user'}"
    if not args.screenshot:
        sock = QLocalSocket()
        sock.connectToServer(server_name)
        if sock.waitForConnected(300):
            sock.write(b"show")
            sock.waitForBytesWritten(300)
            return 0
        QLocalServer.removeServer(server_name)
    server = QLocalServer()
    server.listen(server_name)

    class Bridge(QObject):
        call = Signal(object)
    bridge = Bridge()
    bridge.call.connect(lambda fn: fn())

    acpi = open_acpi(demo=args.demo)
    cfg = Config()
    i18n.set_language(cfg["language"])
    ctl = Controller(cfg, acpi, Keyboard(acpi), post=bridge.call.emit)
    log.info("Avocontrol %s start: model=%s board=%s atkacpi=%s", VERSION, winapi.model_name(),
             winapi.board_name(), acpi.connected)
    ctl.startup(apply=not (args.no_apply or args.screenshot))
    if cfg["autostart"] and not winapi.autostart_enabled():
        winapi.set_autostart(True)

    win = MainWindow(ctl)
    fans = None

    def show_window():
        win.show()
        win.raise_()
        win.activateWindow()
        telemetry_tick()

    def toggle_window():
        if win.isVisible() and win.isActiveWindow():
            win.hide()
        else:
            show_window()

    def open_fans():
        nonlocal fans
        if fans is None:
            fans = FansWindow(ctl)
        fans.select_current()
        fans.show()
        fans.raise_()
        fans.activateWindow()

    def about():
        QMessageBox.about(win, "Avocontrol", "<b>Avocontrol {}</b><br><br>{}<br><br>{}<br>{}<br><br>"
                          "<a href='https://github.com/{}'>github.com/{}</a>".format(
                              VERSION, _("Inoffizielle Steuerung für ASUS-Laptops unter Windows. Vorbild: "
                                         "G-Helper von seerge (GPL-3.0)."),
                              _("Modell: {model}").format(model=winapi.model_name() or "?"),
                              _("BIOS: {bios}").format(bios=winapi.bios_version() or "?"),
                              updates.REPO, updates.REPO))

    def change_language(choice):
        cfg["language"] = choice
        if QMessageBox.question(win, "Avocontrol", _(
                "Die Sprache wird nach einem Neustart von Avocontrol übernommen. Jetzt neu starten?")) \
                == QMessageBox.Yes:
            restart()

    def restart():
        import subprocess
        server.close()
        if getattr(sys, "frozen", False):
            cmd = [sys.executable]
        else:
            cmd = [sys.executable, "-m", "avocontrol_win"]
        subprocess.Popen(cmd + (["--demo"] if args.demo else []))
        app.quit()

    # updates --------------------------------------------------------------
    def check_updates(manual=False):
        def work():
            rel = updates.latest_release()
            bridge.call.emit(lambda: show_update(rel, manual))
        threading.Thread(target=work, daemon=True).start()

    def show_update(rel, manual):
        upd = dict(cfg["updates"])
        upd["last_check"] = time.time()
        cfg["updates"] = upd
        if rel is None:
            if manual:
                QMessageBox.information(win, "Avocontrol", _("GitHub ist nicht erreichbar."))
            return
        if not updates.is_newer(rel["tag"]) or (not manual and rel["tag"] == upd.get("skip_version")):
            if manual:
                QMessageBox.information(win, "Avocontrol",
                                        _("Avocontrol ist aktuell ({version}).").format(version=VERSION))
            return
        box = QMessageBox(win)
        box.setWindowTitle("Avocontrol")
        box.setText(_("Avocontrol {version} ist verfügbar. Jetzt herunterladen?").format(
            version=rel["tag"].lstrip("v")))
        yes = box.addButton(QMessageBox.Yes)
        skip = box.addButton(_("Diese Version überspringen"), QMessageBox.RejectRole)
        box.addButton(QMessageBox.No)
        box.exec()
        if box.clickedButton() is yes:
            winapi.open_url(rel["asset"] or rel["url"])
        elif box.clickedButton() is skip:
            upd["skip_version"] = rel["tag"]
            cfg["updates"] = upd

    # tray -----------------------------------------------------------------
    tray = QSystemTrayIcon(app_icon())
    tray.setToolTip("Avocontrol")
    menu = QMenu()

    def build_menu():
        menu.clear()
        menu.addAction(_("Anzeigen"), show_window)
        menu.addSeparator()
        for mid in cfg["mode_order"]:
            a = menu.addAction(ctl.mode_label(mid), lambda m=mid: ctl.set_mode(m))
            a.setCheckable(True)
            a.setChecked(mid == cfg["current_mode"])
        if ctl.has_dgpu():
            menu.addSeparator()
            for key, label in (("eco", "Eco"), ("standard", "Standard"), ("optimized", "Optimiert")):
                a = menu.addAction(_(label), lambda k=key: win.request_gpu(k))
                a.setCheckable(True)
                a.setChecked(cfg["gpu_pref"] == key if cfg["gpu_pref"] == "optimized"
                             else ctl.gpu_state == key)
        menu.addSeparator()
        menu.addAction(_("Lüfter + Leistung"), open_fans)
        menu.addAction(_("Beenden"), quit_app)

    def quit_app():
        tray.hide()
        server.close()
        app.quit()

    menu.aboutToShow.connect(build_menu)
    build_menu()
    tray.setContextMenu(menu)
    tray.activated.connect(lambda reason: toggle_window()
                           if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick) else None)
    tray.show()

    hint_shown = {"v": False}

    def hide_window():
        win.hide()
        if not hint_shown["v"] and tray.isVisible():
            tray.showMessage("Avocontrol", _("Avocontrol läuft weiter im Infobereich der Taskleiste."),
                             logo_pixmap(64), 3000)
            hint_shown["v"] = True

    def on_event(event, data):
        if event == "mode":
            tray.setToolTip(f"Avocontrol – {ctl.mode_label()}")

    ctl.connect(on_event)
    tray.setToolTip(f"Avocontrol – {ctl.mode_label()}")

    win.open_fans.connect(open_fans)
    win.open_about.connect(about)
    win.check_updates.connect(lambda: check_updates(manual=True))
    win.hide_requested.connect(hide_window)
    win.language_changed.connect(change_language)
    server.newConnection.connect(lambda: (server.nextPendingConnection(), show_window()))

    # timers ---------------------------------------------------------------
    busy = {"telemetry": False}

    def telemetry_tick():
        if busy["telemetry"] or not (win.isVisible() or (fans is not None and fans.isVisible())):
            return
        busy["telemetry"] = True

        def done(t):
            busy["telemetry"] = False
            if isinstance(t, dict):
                win.update_telemetry(t)
        ctl.submit(ctl.telemetry, done)

    last = {"t": time.monotonic()}

    def power_tick():
        now = time.monotonic()
        resumed = now - last["t"] > 30          # the timer did not run: the laptop slept
        last["t"] = now
        on_ac, _pct = winapi.power_status()
        ctl.on_power_poll(on_ac, resumed=resumed)

    t1 = QTimer()
    t1.timeout.connect(telemetry_tick)
    t1.start(2000)
    t2 = QTimer()
    t2.timeout.connect(power_tick)
    t2.start(5000)
    t3 = QTimer()
    t3.timeout.connect(lambda: check_updates() if cfg["updates"].get("auto", True) else None)
    t3.start(12 * 3600 * 1000)
    if cfg["updates"].get("auto", True) and not (args.demo or args.screenshot) \
            and time.time() - float(cfg["updates"].get("last_check", 0) or 0) > 12 * 3600:
        QTimer.singleShot(15000, check_updates)

    if args.screenshot:
        def shoot():
            open_fans()
            win.update_telemetry(ctl.telemetry())
            QTimer.singleShot(400, save_and_exit)

        def save_and_exit():
            # app.exit(), not quit_app(): Qt 6 lets quit() be refused by a window that ignores its
            # close event, and MainWindow does (it hides to the tray), so quit() sometimes never returned.
            from PySide6.QtGui import QImage
            ok = True
            try:
                for widget, path in ((win, args.screenshot),
                                     (fans, args.screenshot.replace(".png", "-fans.png"))):
                    saved = widget.grab().save(path)
                    image = QImage(path)
                    if saved and not image.isNull():
                        log.info("screenshot saved: %s (%dx%d)", path, image.width(), image.height())
                    else:
                        log.error("screenshot not saved or unreadable: %s", path)
                        ok = False
            except Exception:       # noqa: BLE001 – report and fail instead of hanging
                log.exception("screenshot failed")
                ok = False
            tray.hide()
            server.close()
            app.exit(0 if ok else 1)
        show_window()
        QTimer.singleShot(800, shoot)
    elif not args.hidden:
        show_window()

    return app.exec()
