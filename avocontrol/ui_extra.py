"""Extra-Einstellungen – Aufbau nach G-Helper Extra.Designer.cs / Extra.cs.

Abschnitte wie im Original: Tastenbelegung · Laptopbeleuchtung · Sonstiges ·
Zeile „ASUS Dienste laufen: N“ mit Starten/Beenden. Texte aus Strings.de.resx.
"""
from gi.repository import GLib, Gtk

from . import hardware as hw
from . import i18n
from . import oled
from .i18n import N_, _
from .widgets import Dropdown, Scale, SmallButton, check, icon, label

# Extra.cs customActions (order as in the original); values are translated when shown.
ACTIONS = {
    "none": N_("Standardbelegung"),
    "volume_down": N_("Lautstärke verringern"),
    "volume_up": N_("Lautstärke erhöhen"),
    "mute": N_("Stummschalten"),
    "screenshot": N_("Druck"),
    "play_pause": N_("Wiedergabe / Pause"),
    "aura": N_("Aura umschalten"),
    "cycle_mode": N_("Leistungsmodus"),
    "cycle_screen": N_("Bildschirm umschalten"),
    "lock": N_("Bildschirm sperren"),
    "fnlock": N_("FN Sperre umschalten"),
    "mic_mute": N_("Mikrofon stummschalten"),
    "toggle_window": N_("Avocontrol Fenster öffnen"),
    "command": N_("Benutzerdefiniert"),
}

# Extra.Designer.cs: labelM1 … labelM4 ("M4/ROG:"), labelFNF4 …
KEY_NAMES = {
    "KEY_PROG1": "M1:",
    "KEY_PROG2": "M2:",
    "KEY_PROG3": "M4/ROG:",
    "KEY_PROG4": "M4:",
    "KEY_FN_F5": "FN+F5:",
    "KEY_F23": "Copilot:",
}
SERVICES = ("asusd", "supergfxd")


def title(icon_name, text):
    row = Gtk.Box(spacing=6, margin_top=10, margin_bottom=2)
    row.append(icon(icon_name, 16))
    row.append(label(text, "gh-section-title"))
    return row


class ExtraWindow(Gtk.Window):
    def __init__(self, parent, ctl, hotkeys):
        super().__init__(title=_("Extra-Einstellungen"), transient_for=parent, modal=False,
                         default_width=500, default_height=760)
        self.add_css_class("avocontrol")
        hb = Gtk.HeaderBar(show_title_buttons=True, decoration_layout=":close")
        hb.set_title_widget(Gtk.Box())
        hb.pack_start(label(_("Extra-Einstellungen"), "title"))
        self.set_titlebar(hb)
        self.ctl, self.cfg, self.hotkeys = ctl, ctl.cfg, hotkeys
        scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        self.box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4,
                           margin_start=10, margin_end=10, margin_bottom=10)
        self.box.add_css_class("gh-root")
        scroll.set_child(self.box)
        self.set_child(scroll)
        self._bindings()
        self._backlight()
        self._oled()
        self._other()
        self._services()

    # ------------------------------------------------------- Tastenbelegung
    def _bindings(self):
        head = title("keyboard", _("Tastenbelegung"))
        head.append(Gtk.Box(hexpand=True))
        learn = SmallButton(_("Taste erkennen"), "add", tiny=True)
        learn.connect("clicked", self._learn)
        head.append(learn)
        reset = SmallButton(_("Zurücksetzen"), tiny=True)
        reset.connect("clicked", self._reset)
        head.append(reset)
        self.box.append(head)
        self.keys_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.box.append(self.keys_box)
        self.learn_info = label("", "gh-dim-label")
        self.box.append(self.learn_info)
        self._fill_keys()
        if not self.hotkeys.available or self.hotkeys.error:
            self.learn_info.set_label(self.hotkeys.error or "")

    def _fill_keys(self):
        while (c := self.keys_box.get_first_child()):
            self.keys_box.remove(c)
        for key in self.cfg["keybinds"]:
            self._key_row(key)

    def _key_row(self, key):
        b = self.cfg["keybinds"][key]
        row = Gtk.Box(spacing=4)
        name = label(KEY_NAMES.get(key, key + ":"))
        name.set_size_request(80, -1)
        name.set_tooltip_text(key)
        row.append(name)
        entry = Gtk.Entry(text=b.get("command", ""), placeholder_text=_("Aktion"), hexpand=True,
                          sensitive=b.get("action") == "command")
        entry.add_css_class("gh-entry")

        def changed(act, k=key, e=entry):
            kb = self.cfg["keybinds"]
            kb[k] = {"action": act, "command": e.get_text()}
            self.cfg["keybinds"] = kb
            e.set_sensitive(act == "command")

        def cmd_changed(e, k=key):
            kb = self.cfg["keybinds"]
            kb[k]["command"] = e.get_text()
            self.cfg["keybinds"] = kb
        current = b.get("action", "none")
        if current not in ACTIONS and not current.startswith("mode_"):
            current = "none"
        items = list(ACTIONS)
        if current not in items:            # mode_<id> bindings from config.json stay selectable
            items.append(current)
        drop = Dropdown(items, current, changed, display=self._action_label)
        drop.set_size_request(190, -1)
        drop.set_hexpand(False)
        entry.connect("changed", cmd_changed)
        row.append(drop)
        row.append(entry)
        self.keys_box.append(row)

    def _learn(self, *_):
        if not self.hotkeys.available:
            self.learn_info.set_label(_("python3-evdev fehlt"))
            return
        self.learn_info.set_label(_("Jetzt die Taste drücken …"))

        def got(name):
            self.learn_info.set_label(_("Erkannt: {key}").format(key=name))
            kb = self.cfg["keybinds"]
            if name not in kb:
                kb[name] = {"action": "toggle_window", "command": ""}
                self.cfg["keybinds"] = kb
                self._key_row(name)
            return False
        self.hotkeys.learn(got)

    def _reset(self, *_):
        from .config import DEFAULTS
        import copy
        self.cfg["keybinds"] = copy.deepcopy(DEFAULTS["keybinds"])
        self._fill_keys()

    # ---------------------------------------------------- Laptopbeleuchtung
    def _backlight(self):
        self.box.append(title("gamma", _("Laptopbeleuchtung")))
        p = self.cfg["kbd"].setdefault("power", {"awake": True, "boot": True, "sleep": False, "shutdown": False})
        row = Gtk.Box(spacing=8)
        name = label(_("Tastatur"))
        name.set_size_request(80, -1)
        row.append(name)
        for key, text in (("awake", _("Aktiv")), ("boot", _("Start")), ("sleep", _("Standby")),
                          ("shutdown", _("Herunterfahren"))):
            row.append(check(text, p.get(key, False), lambda a, k=key: self._power(k, a)))
        self.box.append(row)

        row = Gtk.Box(spacing=8)
        name = label(_("Helligkeit"))
        name.set_size_request(80, -1)
        row.append(name)
        levels = ["off", "low", "med", "high"]
        cur = levels.index(self.cfg["kbd"].get("brightness", "high")) if self.cfg["kbd"].get("brightness") in levels else 3
        sc = Scale(0, 3, 1, cur, lambda v: self.ctl.set_kbd(brightness=levels[v]))
        row.append(sc)
        self.box.append(row)

    def _power(self, key, active):
        k = self.cfg["kbd"]
        k.setdefault("power", {})[key] = active
        self.cfg["kbd"] = k
        p = k["power"]
        flags = [f"--{n}" for n in ("boot", "awake", "sleep", "shutdown") if p.get(n)]

        def done(res):
            if isinstance(res, Exception) or not res[0]:
                detail = res if isinstance(res, Exception) else (res[1].splitlines() or [""])[-1]
                self.ctl.toast(_("Laptopbeleuchtung: {message}").format(message=detail))
        hw.run_async(lambda: hw.run(["asusctl", "aura", "power", "keyboard", *flags]), done)

    # ------------------------------------------------------------ OLED-Pflege
    def _oled(self):
        self.box.append(title("screen", _("OLED-Pflege")))
        o = self.cfg["oled"]
        gnome = oled.is_gnome()

        shift = check(_("Pixel Shift (obere Leiste)"), bool(o.get("panel_shift")), self._set_panel_shift)
        shift.set_tooltip_text(_("Verschiebt nur die Symbole und die Uhr der oberen Leiste alle 3 Minuten "
                                 "um 1–2 Pixel. Fenster und der übrige Bildschirm werden nicht verschoben.")
                               if gnome else _("Pixel Shift gibt es nur unter GNOME"))
        shift.set_sensitive(gnome)

        protect = check(_("OLED-Schutz"), bool(o.get("protect")), self._set_protect)
        protect.set_tooltip_text(_("Bildschirm nach 3 Minuten aus, dunkles Design, Dock ausblenden."))
        protect.set_sensitive(gnome)

        btn = SmallButton(_("Schonbildschirm"), "screen", tiny=True)
        btn.set_tooltip_text(_("2 Minuten ein sehr dunkles, langsames Muster, danach geht der Bildschirm aus. "
                               "Software-Schutz – repariert kein Einbrennen."))
        btn.connect("clicked", self._pixel_refresh)

        row = Gtk.Box(spacing=12)
        row.append(shift)
        row.append(protect)
        row.append(Gtk.Box(hexpand=True))
        row.append(btn)
        self.box.append(row)

        self._oled_status = Gtk.Label(xalign=0, wrap=True)
        self._oled_status.add_css_class("dim-label")
        self._oled_status.add_css_class("caption")
        self.box.append(self._oled_status)
        self._update_oled_status()

    def _update_oled_status(self):
        if getattr(self, "_oled_status", None) is not None:
            self._oled_status.set_label(oled.protection_status(self.cfg["oled"]))

    def _set_panel_shift(self, enabled):
        self.ctl.set_panel_shift(enabled)
        GLib.timeout_add(600, lambda: (self._update_oled_status(), False)[1])

    def _set_protect(self, enabled):
        self.ctl.set_oled_protect(enabled)
        self._update_oled_status()

    def _pixel_refresh(self, *_a):
        app = self.get_transient_for().get_application()
        running = getattr(app, "refresh_window", None)
        if running is not None:                 # läuft schon → nur nach vorne holen
            running.present()
            return

        def done(completed):
            app.refresh_window = None
            if not completed:
                self.ctl.toast(_("Schonbildschirm abgebrochen"))
        app.refresh_window = oled.PixelRefreshWindow(app, done)
        app.refresh_window.present()

    # -------------------------------------------------------------- Sonstiges
    def _other(self):
        self.box.append(title("settings", _("Sonstiges")))
        self._language()
        a = self.cfg["automation"]

        def flag(key):
            def f(active):
                aa = self.cfg["automation"]
                aa[key] = active
                self.cfg["automation"] = aa
            return f
        # Originaloptionen, soweit unter Linux umsetzbar
        boot = hw.armoury_attr("boot_sound")
        cb = check(_("Boot-Sound"), bool(boot and boot["current"] == 1), self._boot_sound)
        cb.set_sensitive(boot is not None)
        self.box.append(cb)
        def auto_updates(active):
            u = self.cfg["updates"]
            u["auto"] = active
            self.cfg["updates"] = u
        self.box.append(check(_("Automatisch nach Avocontrol-Updates suchen"),
                              self.cfg["updates"].get("auto", True), auto_updates))
        self.box.append(check(_("dGPU beim Akkubetrieb abschalten (Auto-Eco)"), a["auto_eco_battery"],
                              flag("auto_eco_battery")))
        self.box.append(check(_("Slash Lighting: Im Batteriebetrieb abschalten"), a["slash_off_battery"],
                              flag("slash_off_battery")))

        ids = [""] + list(self.cfg["mode_order"])

        def mode_text(mid):
            return self.ctl.mode_name(mid) if mid else _("Nicht ändern")

        def setter(key):
            def f(mid):
                aa = self.cfg["automation"]
                aa[key] = mid
                self.cfg["automation"] = aa
            return f
        for key, text in (("mode_on_ac", _("Leistungsmodus am Netzteil")),
                          ("mode_on_battery", _("Leistungsmodus im Akkubetrieb"))):
            row = Gtk.Box(spacing=6)
            row.append(label(text, hexpand=True))
            sel = a[key] if a[key] in ids else ""
            d = Dropdown(ids, sel, setter(key), hexpand=False, display=mode_text)
            d.set_size_request(170, -1)
            row.append(d)
            self.box.append(row)

    def _boot_sound(self, active):
        self.ctl.helper.submit([{"op": "armoury", "name": "boot_sound", "value": 1 if active else 0}],
                               lambda r: self.ctl._report(r, _("Boot-Sound")))

    def _action_label(self, act):
        if act in ACTIONS:
            return _(ACTIONS[act])
        if act.startswith("mode_") and act[5:] in self.cfg["modes"]:
            return f'{_("Leistungsmodus")}: {self.ctl.mode_name(act[5:])}'
        return act

    # ------------------------------------------------------------- Sprache
    def _language(self):
        """Automatisch | Deutsch | English – stored in config.json, applied after a restart."""
        row = Gtk.Box(spacing=6)
        # Both words, so the setting can be found whatever language is active.
        other = "Language" if i18n.current() == "de" else "Sprache"
        row.append(label(f'{_("Sprache")} / {other}', hexpand=True))
        labels = i18n.choice_labels()
        d = Dropdown(list(i18n.CHOICES), self.cfg["language"], self.ctl.set_language, hexpand=False,
                     display=lambda c: labels[c])
        d.set_size_request(220, -1)
        row.append(d)
        self.box.append(row)

    # ------------------------------------------------------- ASUS Dienste
    def _services(self):
        row = Gtk.Box(spacing=6, margin_top=14)
        self.services_label = label("", "gh-section-title", hexpand=True)
        row.append(self.services_label)
        self.services_btn = SmallButton("", main=True)
        self.services_btn.connect("clicked", self._toggle_services)
        row.append(self.services_btn)
        self.box.append(row)
        self._refresh_services()

    def _running(self):
        return sum(1 for s in SERVICES if self.ctl.service_state(s) == "active")

    def _refresh_services(self):
        n = self._running()
        self.services_label.set_label(_("ASUS Dienste laufen: {count}").format(count=n))
        self.services_btn.text.set_label(_("Stoppen") if n else _("Starten"))

    def _toggle_services(self, *_):
        action = "stop" if self._running() else "start"
        self.services_label.set_label(_("Beende Dienste") if action == "stop" else _("Starte Dienste"))
        for s in SERVICES:
            self.ctl.service(s, action, self._refresh_services)
