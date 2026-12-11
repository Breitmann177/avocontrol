"""Adw.Application: Fenster, Tray, Hotkeys, Telemetrie-Takt."""
import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("Graphene", "1.0")
from gi.repository import Adw, Gdk, Gio, GLib, Graphene, Gtk  # noqa: E402

from . import hardware as hw  # noqa: E402
from . import i18n  # noqa: E402
from . import updates  # noqa: E402
from .config import APP_ID, Config, stored_language  # noqa: E402
from .i18n import _  # noqa: E402
from .controller import Controller  # noqa: E402
from .hotkeys import Hotkeys  # noqa: E402
from .tray import Tray  # noqa: E402
from .ui_extra import ExtraWindow  # noqa: E402
from .ui_fans import FansPanel  # noqa: E402
from .ui_main import MainPanel  # noqa: E402

HERE = Path(__file__).resolve().parent
UPDATE_INTERVAL_S = 12 * 3600


class GHelperApp(Adw.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
        # Language before any text is created (also for --help).
        i18n.set_language(stored_language())
        self.add_main_option("hidden", 0, GLib.OptionFlags.NONE, GLib.OptionArg.NONE,
                             _("Nur im System-Tray starten"), None)
        self.add_main_option("no-apply", 0, GLib.OptionFlags.NONE, GLib.OptionArg.NONE,
                             _("Testmodus: nichts an die Hardware schreiben"), None)
        self.add_main_option("fans", 0, GLib.OptionFlags.NONE, GLib.OptionArg.NONE,
                             _("Mit geöffnetem Fenster „Lüfter und Leistung“ starten"), None)
        self.add_main_option("extra", 0, GLib.OptionFlags.NONE, GLib.OptionArg.NONE,
                             _("Mit geöffnetem Extra-Fenster starten"), None)
        self.add_main_option("screenshot", 0, GLib.OptionFlags.NONE, GLib.OptionArg.STRING,
                             _("Fenster als PNG speichern und beenden (Debug)"), _("DATEI"))
        self.window = None
        self.ctl = None
        self.extra = None
        self.fans_window = None
        self.tray = None

    # ---------------------------------------------------------------- Start
    def do_command_line(self, cmdline):
        opts = cmdline.get_options_dict().end().unpack()
        if self.window is None:
            if Gdk.Display.get_default() is None:
                print(_("Avocontrol benötigt eine erreichbare grafische Sitzung."), file=sys.stderr)
                return 1
            self._setup(dry_run=bool(opts.get("no-apply")) or bool(opts.get("screenshot")))
            if not opts.get("hidden") or opts.get("screenshot"):
                self.window.present()
            if opts.get("fans"):
                self.toggle_fans()
            if opts.get("extra"):
                self.open_extra()
            if opts.get("screenshot"):
                GLib.timeout_add(2500, self._screenshot, opts["screenshot"])
        else:
            # Erneut geöffnet (Dock, App-Menü, Terminal): kein zweites Fenster, sondern das
            # vorhandene ganz nach vorne holen. Unter Wayland braucht das das Aktivierungs-
            # Token, das GNOME dem neuen Aufruf mitgibt (sonst bleibt das Fenster dahinter).
            data = cmdline.get_platform_data()
            data = data.unpack() if data is not None else {}
            token = data.get("activation-token") or data.get("desktop-startup-id")
            if token:
                self.window.set_startup_id(token)
            self.toggle_window(force_show=True)
        return 0

    def _setup(self, dry_run):
        Adw.StyleManager.get_default().set_color_scheme(Adw.ColorScheme.FORCE_DARK)
        css = Gtk.CssProvider()
        css.load_from_path(str(HERE / "style.css"))
        # Über Nutzer-Themes (~/.config/gtk-4.0/gtk.css = Priorität USER 800) legen,
        # damit z. B. Fluent/WhiteSur das G-Helper-Design nicht überschreiben
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), css,
                                                  Gtk.STYLE_PROVIDER_PRIORITY_USER + 100)
        self.hold()  # läuft im Tray weiter, wenn das Fenster geschlossen wird

        self.cfg = Config()
        i18n.set_language(self.cfg["language"])
        self.ctl = ctl = Controller(self.cfg, dry_run=dry_run)
        ctl.toast = self.toast
        ctl.osd = self.osd
        ctl.ask_reboot = self.ask_reboot
        ctl.ask_logout = self.ask_logout
        ctl.ask_eco_busy = self.ask_eco_busy
        ctl.ask_restart_app = self.ask_restart_app

        # Tastenkürzel zuerst: sie funktionieren dann schon, während das Fenster noch aufgebaut wird
        self.hotkeys = Hotkeys(lambda: self.cfg["keybinds"], self.on_hotkey)

        win = Adw.ApplicationWindow(application=self, resizable=False)
        win.add_css_class("avocontrol")
        win.set_title(f"Avocontrol - {hw.model_title()}")
        win.connect("close-request", self._on_close)
        self.window = win

        self.toasts = Adw.ToastOverlay()
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        outer.add_css_class("gh-root")
        outer.append(self._header(win.get_title()))
        self.main = MainPanel(ctl, self.toggle_fans, self.open_extra, self.hide_window)
        outer.append(self.main)
        self.toasts.set_child(outer)
        win.set_content(self.toasts)

        icon_path = str(HERE / "icons" / "tray")
        self.tray = Tray("avocontrol", icon_path, "Avocontrol", self.toggle_window, self._tray_items)
        ctl.connect(self._on_event)

        ctl.startup(apply=not dry_run)
        GLib.timeout_add_seconds(1, ctl.tick)
        GLib.timeout_add_seconds(5, ctl.reassert_color_safe)
        quit_action = Gio.SimpleAction.new("quit", None)
        quit_action.connect("activate", lambda *_: self.quit())
        self.add_action(quit_action)
        self.set_accels_for_action("app.quit", ["<Control>q"])
        for name, handler in (("update-install", self._on_update_install), ("update-skip", self._on_update_skip)):
            action = Gio.SimpleAction.new(name, GLib.VariantType.new("s"))
            action.connect("activate", handler)
            self.add_action(action)
        open_updates = Gio.SimpleAction.new("updates-open", None)
        open_updates.connect("activate", lambda *_: (self.toggle_window(force_show=True), self.main._updates()))
        self.add_action(open_updates)
        self.pending_release = None
        if not dry_run:
            GLib.timeout_add_seconds(60, self._auto_update_check)
            GLib.timeout_add_seconds(UPDATE_INTERVAL_S, self._auto_update_check, True)

    # ------------------------------------------------------- Avocontrol-Updates
    def _auto_update_check(self, repeat=False):
        """Wie G-Helper: höchstens alle 12 Stunden nach einer neuen Version suchen und fragen."""
        u = self.cfg["updates"]
        if u.get("auto", True):
            def done(rel):
                if isinstance(rel, Exception) or not rel or not updates.is_newer(rel["tag"]):
                    return
                if rel["tag"] == u.get("skip_version"):
                    return
                self.pending_release = rel
                self.main.set_update_available(True)
                self.offer_update(rel)
            hw.run_async(updates.latest_release, done)
            hw.run_async(updates.asus_updates, self._bios_checked)
        return repeat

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
        n = Gio.Notification.new(_("BIOS {version} für {model} ist verfügbar").format(
            version=bios["latest"], model=res.get("model") or "ASUS"))
        n.set_body(_("Installiert ist {version}. Unter Updates steht der Download von ASUS.").format(
            version=res.get("installed") or "?"))
        n.add_button(_("Updates öffnen"), "app.updates-open")
        n.set_default_action("app.updates-open")
        self.send_notification("avocontrol-bios", n)

    def offer_update(self, rel):
        version = rel["tag"].lstrip("v")
        if self.window.get_visible():
            dlg = Adw.AlertDialog(heading=_("Avocontrol {version} ist verfügbar").format(version=version),
                                  body=_("Jetzt herunterladen und installieren? Im Terminal wird einmal nach "
                                         "deinem Passwort gefragt."))
            dlg.add_response("skip", _("Diese Version überspringen"))
            dlg.add_response("later", _("Später"))
            dlg.add_response("install", _("Installieren"))
            dlg.set_response_appearance("install", Adw.ResponseAppearance.SUGGESTED)
            dlg.set_default_response("install")

            def resp(_d, r):
                if r == "install":
                    self.install_update(rel)
                elif r == "skip":
                    self._skip(rel["tag"])
            dlg.connect("response", resp)
            dlg.present(self.window)
            return
        n = Gio.Notification.new(_("Avocontrol {version} ist verfügbar").format(version=version))
        n.set_body(_("Jetzt herunterladen und installieren?"))
        n.add_button_with_target(_("Installieren"), "app.update-install", GLib.Variant("s", rel["tag"]))
        n.add_button_with_target(_("Diese Version überspringen"), "app.update-skip", GLib.Variant("s", rel["tag"]))
        self.send_notification("avocontrol-update", n)

    def _on_update_install(self, _action, param):
        rel = self.pending_release
        if rel and rel["tag"] == param.unpack():
            self.install_update(rel)

    def _on_update_skip(self, _action, param):
        self._skip(param.unpack())

    def _skip(self, tag):
        u = self.cfg["updates"]
        u["skip_version"] = tag
        self.cfg["updates"] = u

    def install_update(self, rel):
        """Release laden und install.sh im Terminal ausführen (fragt nach dem sudo-Passwort);
        install.sh startet Avocontrol danach selbst neu."""
        self.toast(_("Avocontrol {version} wird geladen …").format(version=rel["tag"].lstrip("v")))

        def done(res):
            if isinstance(res, Exception):
                self.toast(_("Download fehlgeschlagen: {error}").format(error=res))
                Gio.AppInfo.launch_default_for_uri(rel["url"], None)
                return
            self.run_in_terminal(updates.install_command(res))
        hw.run_async(updates.download_release, done, rel)

    def run_in_terminal(self, command):
        if not updates.run_in_terminal(command, _("Fertig – Enter schließt das Fenster ")):
            self.toast(_("Kein Terminal gefunden. Bitte selbst ausführen: {command}").format(command=command))

    @staticmethod
    def _header(title):
        """G-Helper-Titelleiste: Titel linksbündig, nur ✕."""
        header = Adw.HeaderBar(decoration_layout=":close", centering_policy=Adw.CenteringPolicy.LOOSE)
        lb = Gtk.Label(label=title, css_classes=["title"], halign=Gtk.Align.START, hexpand=True,
                       margin_start=4, ellipsize=3)  # Pango.EllipsizeMode.END
        header.set_title_widget(lb)
        return header

    # --------------------------------------------------------------- Fenster
    def _on_close(self, win):
        win.set_visible(False)
        return True

    def hide_window(self):
        self.window.set_visible(False)

    def toggle_window(self, force_show=False):
        if self.window.get_visible() and not force_show:
            self.window.set_visible(False)
            return False
        if self.window.get_visible():
            # Liegt das Fenster hinter anderen, holt present() es unter Wayland ohne
            # Aktivierungs-Token nicht nach vorne. Neu abgebildet landet es ganz oben.
            self.window.set_visible(False)
        self.window.present()
        return False

    def toggle_fans(self):
        """Wie G-Helper: Button „Lüfter + Leistung“ öffnet/schließt das Fenster „Lüfter und Leistung“."""
        if self.fans_window is None:
            w = Adw.Window(title=_("Lüfter und Leistung - {cpu}").format(cpu=hw.cpu_name()), resizable=False)
            w.add_css_class("avocontrol")
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            box.add_css_class("gh-root")
            box.append(self._header(w.get_title()))
            self.fans = FansPanel(self.ctl)
            box.append(self.fans)
            w.set_content(box)
            w.connect("close-request", lambda win: (win.set_visible(False), True)[1])
            self.fans_window = w
        if self.fans_window.get_visible():
            self.fans_window.set_visible(False)
        else:
            self.fans_window.present()

    def open_extra(self):
        if self.extra is None:
            self.extra = ExtraWindow(self.window, self.ctl, self.hotkeys)
            self.extra.connect("close-request", lambda w: (setattr(self, "extra", None), False)[1])
        self.extra.present()

    # ---------------------------------------------------------- Rückmeldungen
    def toast(self, msg):
        print("[Avocontrol]", msg, file=sys.stderr)
        t = Adw.Toast(title=GLib.markup_escape_text(msg), timeout=4)
        self.toasts.add_toast(t)

    def osd(self, title, body=""):
        if not self.cfg["overlay"]:
            return
        n = Gio.Notification.new(title)
        n.set_body(body)
        n.set_priority(Gio.NotificationPriority.LOW)
        self.send_notification("osd", n)

    def ask_reboot(self, msg):
        dlg = Adw.AlertDialog(heading=_("Neustart erforderlich"), body=msg)
        dlg.add_response("later", _("Später"))
        dlg.add_response("reboot", _("Jetzt neu starten"))
        dlg.set_response_appearance("reboot", Adw.ResponseAppearance.DESTRUCTIVE)
        dlg.set_default_response("later")

        def resp(d, r):
            if r == "reboot":
                self._spawn(["systemctl", "reboot"])
        dlg.connect("response", resp)
        self.window.present()
        dlg.present(self.window)

    def ask_eco_busy(self, names, retry, schedule):
        dlg = Adw.AlertDialog(heading=_("Eco Modus"),
                              body=_("Diese Programme verwenden die RTX: {names}.\n\n"
                                     "Speichere deine Arbeit und schließe die Programme, "
                                     "oder merke Eco für den nächsten Neustart vor.").format(names=names))
        dlg.add_response("cancel", _("Abbrechen"))
        dlg.add_response("retry", _("Erneut versuchen"))
        dlg.add_response("schedule", _("Nach Neustart"))
        dlg.set_default_response("cancel")
        dlg.set_close_response("cancel")

        def respond(_dialog, response):
            if response == "retry":
                retry()
            elif response == "schedule":
                schedule()
        dlg.connect("response", respond)
        self.window.present()
        dlg.present(self.window)

    def ask_logout(self, msg):
        dlg = Adw.AlertDialog(heading=_("Abmelden erforderlich"), body=msg)
        dlg.add_response("later", _("Später"))
        dlg.add_response("logout", _("Jetzt abmelden"))
        dlg.set_response_appearance("logout", Adw.ResponseAppearance.SUGGESTED)
        dlg.set_default_response("later")

        def resp(d, r):
            if r == "logout":
                self._spawn(["gnome-session-quit", "--logout", "--no-prompt"])
        dlg.connect("response", resp)
        self.main.refresh_gpu()
        self.window.present()
        dlg.present(self.window)

    def ask_restart_app(self):
        """Language change: widgets are built once, so a restart shows the new texts everywhere."""
        dlg = Adw.AlertDialog(heading=_("Sprache geändert"),
                              body=_("Avocontrol muss neu gestartet werden, damit die neue Sprache überall angezeigt wird."))
        dlg.add_response("later", _("Später"))
        dlg.add_response("restart", _("Jetzt neu starten (Avocontrol)"))
        dlg.set_response_appearance("restart", Adw.ResponseAppearance.SUGGESTED)
        dlg.set_default_response("restart")
        dlg.set_close_response("later")

        def resp(_d, r):
            if r == "restart":
                self.restart_app()
        dlg.connect("response", resp)
        parent = self.extra if self.extra is not None else self.window
        dlg.present(parent)

    def restart_app(self):
        """Replace the running process with a fresh instance (same interpreter and options)."""
        self.cfg.save()
        args = [sys.executable, "-m", "avocontrol"]
        if not self.window.get_visible():
            args.append("--hidden")
        try:
            os.execv(sys.executable, args)
        except OSError as e:
            self.toast(_("Befehl konnte nicht gestartet werden: {error}").format(error=e))

    def _spawn(self, cmd, **kw):
        """Start an external program; a missing program must not break the GTK callback."""
        try:
            subprocess.Popen(cmd, **kw)
            return True
        except (OSError, ValueError) as e:
            self.toast(_("Befehl konnte nicht gestartet werden: {error}").format(error=e))
            return False

    # ------------------------------------------------------------------- Tray
    def _tray_items(self):
        if not self.ctl:
            return []
        cur = self.cfg["current_mode"]
        items = [{"id": 1, "label": _("Avocontrol öffnen"), "action": lambda: self.toggle_window(force_show=True)},
                 {"id": 2, "type": "separator"}]
        nid = 10
        for mid in self.cfg["mode_order"]:
            items.append({"id": nid, "label": self.ctl.mode_name(mid), "type": "radio",
                          "checked": mid == cur, "action": lambda m=mid: self.ctl.set_mode(m)})
            nid += 1
        items.append({"id": 3, "type": "separator"})
        pref = self.cfg["gpu_pref"]
        gpus = (("eco", _("Eco")), ("standard", _("Standard")), ("optimized", _("Optimiert"))) if self.ctl.caps["dgpu"] else ()
        for gid, text in gpus:
            checked = pref == "optimized" if gid == "optimized" else (self.ctl.gpu_hw == gid and pref != "optimized")
            items.append({"id": nid, "label": text, "type": "radio", "checked": checked,
                          "action": lambda g=gid: self.ctl.set_gpu(g)})
            nid += 1
        items += [{"id": 4, "type": "separator"},
                  {"id": 5, "label": _("Beenden"), "action": self.quit}]
        return items

    def _on_event(self, ev, data):
        if ev in ("mode", "gpu", "power"):
            self.tray.refresh()
        if ev == "telemetry":
            t = data
            tip = f"{self.ctl.mode_label()} · GPU: {self.ctl.gpu_label()}"
            if t.cpu_temp is not None:
                tip += _(" · CPU {temp}°C").format(temp=f"{t.cpu_temp:.0f}")
            if t.battery is not None:
                tip += _(" · Akku {percent}%").format(percent=f"{t.battery:.0f}")
            self.tray.set_tooltip(tip)

    # ---------------------------------------------------------------- Hotkeys
    def on_hotkey(self, key):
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
            if self._spawn(["wpctl", "set-mute", "@DEFAULT_AUDIO_SOURCE@", "toggle"]):
                self.osd(_("Mikrofon stummschalten"), "")
        elif act == "mute":
            self._spawn(["wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", "toggle"])
        elif act in ("volume_up", "volume_down"):
            self._spawn(["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", "5%+" if act == "volume_up" else "5%-"])
        elif act == "screenshot":
            if shutil.which("gnome-screenshot"):
                self._spawn(["gnome-screenshot", "-i"])
        elif act == "aura":
            self._spawn(["asusctl", "aura", "effect", "--next-mode"])
        elif act == "lock":
            self._spawn(["loginctl", "lock-session"])
        elif act == "fnlock":
            self.ctl.set_fn_lock(not self.cfg["fn_lock"])
        elif act == "play_pause" and shutil.which("playerctl"):
            self._spawn(["playerctl", "play-pause"])
        elif act == "command" and b.get("command"):
            # The user's own command line, split without a shell (no shell injection).
            try:
                argv = shlex.split(b["command"])
            except ValueError as e:
                self.toast(_("Befehl konnte nicht gestartet werden: {error}").format(error=e))
                return False
            if argv:
                self._spawn(argv, start_new_session=True)
        return False

    # ----------------------------------------------------------------- Debug
    def _screenshot(self, path):
        try:
            self._save_png(self.window, path)
            if self.fans_window is not None and self.fans_window.get_visible():
                self._save_png(self.fans_window, path.replace(".png", "-fans.png"))
            if self.extra is not None:
                self._save_png(self.extra, path.replace(".png", "-extra.png"))
        finally:
            self.quit()
        return False

    def _save_png(self, w, path):
        width, height = w.get_width(), w.get_height()
        paintable = Gtk.WidgetPaintable.new(w)
        snap = Gtk.Snapshot()
        paintable.snapshot(snap, width, height)
        node = snap.to_node()
        if node is not None:
            rect = Graphene.Rect().init(0, 0, width, height)
            tex = w.get_renderer().render_texture(node, rect)
            tex.save_to_png(path)
            print(f"Screenshot saved: {path} ({width}x{height})")


def main():
    app = GHelperApp()
    return app.run(sys.argv)
