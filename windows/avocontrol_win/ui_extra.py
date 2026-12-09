"""Extra-Einstellungen – 1:1 wie avocontrol/ui_extra.py (Linux), Aufbau nach G-Helper Extra.Designer.cs.

Abschnitte: Tastenbelegung · Laptopbeleuchtung · OLED-Pflege · Sonstiges ·
Zeile „ASUS Dienste laufen: N“ mit Starten/Beenden.
"""
import copy

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QScrollArea, QWidget

from . import i18n, oled
from .i18n import N_, _
from .widgets import Dropdown, Entry, Scale, SmallButton, check, hbox, icon, label, vbox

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

KEY_NAMES = {
    "KEY_PROG1": "M1:",
    "KEY_PROG2": "M2:",
    "KEY_PROG3": "M4/ROG:",
    "KEY_PROG4": "M4:",
    "KEY_FN_F5": "FN+F5:",
    "KEY_F23": "Copilot:",
}


def title(icon_name, text):
    w = QWidget()
    row = hbox(w, 6, (0, 10, 0, 2))
    row.addWidget(icon(icon_name, 16), 0, Qt.AlignVCenter)
    row.addWidget(label(text, "gh-section-title"))
    row.addStretch(1)
    return w, row


class ExtraPanel(QScrollArea):
    def __init__(self, app):
        super().__init__()
        self.setObjectName("ghRoot")
        self.app = app
        self.ctl, self.cfg, self.hotkeys = app.ctl, app.ctl.cfg, app.hotkeys
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        inner = QWidget()
        inner.setObjectName("ghRoot")
        self.box = vbox(inner, 4, (10, 0, 10, 10))
        self._bindings()
        self._backlight()
        self._oled()
        self._other()
        self._services()
        self.box.addStretch(1)
        self.setWidget(inner)

    # ------------------------------------------------------- Tastenbelegung
    def _bindings(self):
        w, head = title("keyboard", _("Tastenbelegung"))
        learn = SmallButton(_("Taste erkennen"), "add", tiny=True)
        learn.clicked.connect(self._learn)
        head.addWidget(learn)
        reset = SmallButton(_("Zurücksetzen"), tiny=True)
        reset.clicked.connect(self._reset)
        head.addWidget(reset)
        self.box.addWidget(w)
        self.keys_widget = QWidget()
        self.keys_box = vbox(self.keys_widget, 0)
        self.box.addWidget(self.keys_widget)
        self.learn_info = label("", "gh-dim-label")
        self.box.addWidget(self.learn_info)
        self._fill_keys()
        if not self.hotkeys.available:
            self.learn_info.setText(self.hotkeys.error or "")

    def _fill_keys(self):
        while self.keys_box.count():
            item = self.keys_box.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        for key in self.cfg["keybinds"]:
            self._key_row(key)

    def _key_row(self, key):
        b = self.cfg["keybinds"][key]
        w = QWidget()
        row = hbox(w, 4, (0, 2, 0, 2))
        name = label(KEY_NAMES.get(key, key + ":"))
        name.setFixedWidth(80)
        name.setToolTip(key)
        row.addWidget(name)
        entry = Entry(b.get("command", ""), _("Aktion"))
        entry.setEnabled(b.get("action") == "command")

        def changed(act, k=key, e=entry):
            kb = self.cfg["keybinds"]
            kb[k] = {"action": act, "command": e.text()}
            self.cfg["keybinds"] = kb
            e.setEnabled(act == "command")
            self.hotkeys.sync_copilot()

        def cmd_changed(text, k=key):
            kb = self.cfg["keybinds"]
            kb[k]["command"] = text
            self.cfg["keybinds"] = kb
        current = b.get("action", "none")
        if current not in ACTIONS and not current.startswith("mode_"):
            current = "none"
        items = list(ACTIONS)
        if current not in items:
            items.append(current)
        drop = Dropdown(items, current, changed, hexpand=False, display=self._action_label)
        drop.setFixedWidth(190)
        entry.textChanged.connect(cmd_changed)
        row.addWidget(drop)
        row.addWidget(entry, 1)
        self.keys_box.addWidget(w)

    def _learn(self):
        if not self.hotkeys.available:
            self.learn_info.setText(_("pywin32 fehlt"))
            return
        self.learn_info.setText(_("Jetzt die Taste drücken …"))

        def got(name):
            self.learn_info.setText(_("Erkannt: {key}").format(key=name))
            kb = self.cfg["keybinds"]
            if name not in kb:
                kb[name] = {"action": "toggle_window", "command": ""}
                self.cfg["keybinds"] = kb
                self._key_row(name)
        self.hotkeys.learn(got)

    def _reset(self):
        self.cfg["keybinds"] = copy.deepcopy(self.cfg.defaults["keybinds"])
        self._fill_keys()
        self.hotkeys.sync_copilot()

    # ---------------------------------------------------- Laptopbeleuchtung
    def _backlight(self):
        w, _row = title("gamma", _("Laptopbeleuchtung"))
        self.box.addWidget(w)
        p = self.cfg["kbd"].setdefault("power", {"awake": True, "boot": True, "sleep": False, "shutdown": False})
        row = hbox(None, 8)
        name = label(_("Tastatur"))
        name.setFixedWidth(80)
        row.addWidget(name)
        for key, text in (("awake", _("Aktiv")), ("boot", _("Start")), ("sleep", _("Standby")),
                          ("shutdown", _("Herunterfahren"))):
            cb = check(text, p.get(key, False), lambda a, k=key: self.ctl.set_kbd_power(k, a))
            cb.setEnabled(self.ctl.caps["aura"])
            row.addWidget(cb)
        row.addStretch(1)
        self.box.addLayout(row)

        row = hbox(None, 8)
        name = label(_("Helligkeit"))
        name.setFixedWidth(80)
        row.addWidget(name)
        levels = ["off", "low", "med", "high"]
        cur = levels.index(self.cfg["kbd"].get("brightness", "high")) \
            if self.cfg["kbd"].get("brightness") in levels else 3
        sc = Scale(0, 3, 1, cur, lambda v: self.ctl.set_kbd(brightness=levels[v]))
        row.addWidget(sc, 1)
        self.box.addLayout(row)

    # ------------------------------------------------------------ OLED-Pflege
    def _oled(self):
        w, _row = title("screen", _("OLED-Pflege"))
        self.box.addWidget(w)
        o = self.cfg["oled"]
        shift = check(_("Pixel Shift (obere Leiste)"), False, lambda _a: None)
        shift.setToolTip(_("Unter Windows übernimmt das MyASUS → OLED Care (Pixelverschiebung, "
                           "transparente Taskleiste)."))
        shift.setEnabled(False)

        protect = check(_("OLED-Schutz"), bool(o.get("protect")), self._set_protect)
        protect.setToolTip(_("Bildschirm nach 3 Minuten aus, dunkles Design, Taskleiste ausblenden."))

        btn = SmallButton(_("Schonbildschirm"), "screen", tiny=True)
        btn.setToolTip(_("2 Minuten ein sehr dunkles, langsames Muster, danach geht der Bildschirm aus. "
                         "Software-Schutz – repariert kein Einbrennen."))
        btn.clicked.connect(self._pixel_refresh)

        row = hbox(None, 12)
        row.addWidget(shift)
        row.addWidget(protect)
        row.addStretch(1)
        row.addWidget(btn)
        self.box.addLayout(row)

        self._oled_status = label("", "caption", wrap=True)
        self.box.addWidget(self._oled_status)
        self._update_oled_status()

    def _update_oled_status(self):
        self._oled_status.setText(oled.protection_status(self.cfg["oled"]))

    def _set_protect(self, enabled):
        self.ctl.set_oled_protect(enabled)
        self._update_oled_status()

    def _pixel_refresh(self):
        running = getattr(self.app, "refresh_window", None)
        if running is not None:
            running.raise_()
            return

        def done(completed):
            self.app.refresh_window = None
            if not completed:
                self.ctl.toast(_("Schonbildschirm abgebrochen"))
        self.app.refresh_window = oled.PixelRefreshWindow(done)

    # -------------------------------------------------------------- Sonstiges
    def _other(self):
        w, _row = title("settings", _("Sonstiges"))
        self.box.addWidget(w)
        self._language()
        a = self.cfg["automation"]

        def flag(key):
            def f(active):
                aa = self.cfg["automation"]
                aa[key] = active
                self.cfg["automation"] = aa
            return f
        boot = self.ctl.boot_sound()
        cb = check(_("Boot-Sound"), bool(boot == 1), self.ctl.set_boot_sound)
        cb.setEnabled(boot is not None)
        self.box.addWidget(cb)

        def auto_updates(active):
            u = self.cfg["updates"]
            u["auto"] = active
            self.cfg["updates"] = u
        self.box.addWidget(check(_("Automatisch nach Avocontrol-Updates suchen"),
                                 self.cfg["updates"].get("auto", True), auto_updates))
        self.box.addWidget(check(_("dGPU beim Akkubetrieb abschalten (Auto-Eco)"), a["auto_eco_battery"],
                                 flag("auto_eco_battery")))
        self.box.addWidget(check(_("Slash Lighting: Im Batteriebetrieb abschalten"), a["slash_off_battery"],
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
            row = hbox(None, 6)
            row.addWidget(label(text), 1)
            sel = a[key] if a[key] in ids else ""
            d = Dropdown(ids, sel, setter(key), hexpand=False, display=mode_text)
            d.setFixedWidth(170)
            row.addWidget(d)
            self.box.addLayout(row)

    def _action_label(self, act):
        if act in ACTIONS:
            return _(ACTIONS[act])
        if act.startswith("mode_") and act[5:] in self.cfg["modes"]:
            return f'{_("Leistungsmodus")}: {self.ctl.mode_name(act[5:])}'
        return act

    def _language(self):
        row = hbox(None, 6)
        other = "Language" if i18n.current() == "de" else "Sprache"
        row.addWidget(label(f'{_("Sprache")} / {other}'), 1)
        labels = i18n.choice_labels()
        d = Dropdown(list(i18n.CHOICES), self.cfg["language"], self.ctl.set_language, hexpand=False,
                     display=lambda c: labels[c])
        d.setFixedWidth(220)
        row.addWidget(d)
        self.box.addLayout(row)

    # ------------------------------------------------------- ASUS Dienste
    def _services(self):
        row = hbox(None, 6, (0, 14, 0, 0))
        self.services_label = label("", "gh-section-title")
        row.addWidget(self.services_label, 1)
        self.services_btn = SmallButton("", main=True)
        self.services_btn.clicked.connect(self._toggle_services)
        row.addWidget(self.services_btn)
        self.box.addLayout(row)
        QTimer.singleShot(0, self._refresh_services)

    def _refresh_services(self):
        def done(n):
            n = n if isinstance(n, int) else 0
            self._running = n
            self.services_label.setText(_("ASUS Dienste laufen: {count}").format(count=n))
            self.services_btn.set_label(_("Stoppen") if n else _("Starten"))
        self.ctl.submit(self.ctl.services_running, done)

    def _toggle_services(self):
        stop = bool(getattr(self, "_running", 0))
        self.services_label.setText(_("Beende Dienste") if stop else _("Starte Dienste"))
        self.ctl.set_services(not stop, self._refresh_services)
