"""Hauptfenster – 1:1 wie avocontrol/ui_main.py (Linux), Aufbau nach G-Helper Settings.Designer.cs.

Reihenfolge (oben → unten): panelPerformance, panelGPU, panelScreen, panelGamma, panelMatrix
(Slash Lighting), panelKeyboard, panelBattery, panelStartup, panelVersion, panelFooter.
Breite 425 wie unter Linux, Padding 10, Kacheln 60 hoch.
"""
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QColorDialog, QWidget

from . import keyboard as kb
from . import updates, winapi
from .config import VERSION
from .controller import gpu_label
from .display import GAMUTS, SPLENDID, TEMPS
from .i18n import N_, _, number
from .widgets import (ClickLabel, Debouncer, Dropdown, Popover, Scale, SmallButton, Swatch, Tile, check, hbox,
                      label, section_header, set_role, vbox)

WIDTH = 425

MODE_TILES = [("quiet", N_("Leise"), "silent", "eco"),
              ("balanced", N_("Ausbalanciert"), "balanced", "standard"),
              ("turbo", N_("Turbo"), "turbo", "turbo")]
BASE_ACCENT = {"quiet": "eco", "balanced": "standard", "performance": "turbo"}

GPU_TILES = [("eco", N_("Eco"), "eco", "eco", N_("dGPU zum Stromsparen abschalten")),
             ("standard", N_("Standard"), "standard", "standard", N_("dGPU aktivieren")),
             ("ultimate", N_("Ultimativ"), "ultimate", "turbo",
              N_("Verbindet den Bildschirm mit der dGPU für maximale Leistung.")),
             ("optimized", N_("Optimiert"), "optimized", "eco",
              N_("Eco-Modus im Batteriebetrieb. Standard, wenn eingesteckt."))]
GPU_TIPS = {g[0]: g[4] for g in GPU_TILES}

AURA_LABELS = [N_("Statisch"), N_("Atmend"), N_("Farbzyklus"), N_("Stroboskop")]
SLASH_BRIGHT = list(kb.SLASH_BRIGHTNESS)
SLASH_LABELS = {"Ladezustand": N_("Ladezustand"), "Audio Visualisierung": N_("Audio-Visualisierung"),
                "Dark": N_("Dunkel (aus)")}
SPLENDID_LABELS = {"Default": N_("Original"), "Natural": N_("Natürlich"), "Vivid": N_("Lebendig"),
                   "OLEDPremium": N_("OLED Premium"), "Cinema": N_("Kino"), "Gaming": N_("Gaming"),
                   "Competitive": N_("Competitive"), "Manual": N_("Original"),
                   "Eyecare": N_("Augenschonend")}
TEMP_LABELS = {"Cold": N_("Kalt"), "Neutral": N_("Neutral"), "Warm": N_("Warm")}


def de(x, digits=1):
    return number(x, digits)


def panel():
    w = QWidget()
    lay = vbox(w, 2, (10, 10, 10, 4))
    return w, lay


def grid():
    """Gtk.Box(homogeneous) mit Kinder-Margin 2 px → Abstand 4, Rand 2."""
    lay = hbox(None, 4, (2, 2, 2, 2))
    return lay


def add_equal(lay, w):
    lay.addWidget(w, 1)


class MainPanel(QWidget):
    def __init__(self, ctl, toggle_fans, open_extra, hide_window, open_updates, open_about):
        super().__init__()
        self.setObjectName("ghRoot")
        self.setFixedWidth(WIDTH)
        self.ctl = ctl
        self.cfg = ctl.cfg
        self.toggle_fans = toggle_fans
        self.open_extra = open_extra
        self.hide_window = hide_window
        self.open_updates = open_updates
        self.open_about = open_about
        self._charge_apply = Debouncer(700, ctl.set_charge_limit)
        self._dim_apply = Debouncer(120, lambda v: ctl.set_color(dim=v))
        self.root = vbox(self, 0, (0, 0, 0, 0))

        self._build_performance()
        self.gpu_tiles = {}
        if ctl.caps["dgpu"]:
            self._build_gpu()
        self._build_screen()
        self._build_gamma()
        self._build_slash()
        self._build_keyboard()
        self._build_battery()
        self._build_startup()
        self._build_version()
        self._build_footer()

        ctl.connect(self._on_event)
        self.refresh_mode()
        self.refresh_gpu()

    # ======================================================= panelPerformance
    def _build_performance(self):
        w, p = panel()
        row, self.mode_title, right = section_header("perf", _("Leistungsmodus"))
        self.cpu_info = label("", "gh-section-right")
        right.addWidget(self.cpu_info)
        p.addWidget(row)
        tiles = grid()
        self.mode_tiles = {}
        for mid, text, ic, acc in MODE_TILES:
            t = Tile(_(text), ic, acc)
            t.clicked.connect(lambda _c=False, m=mid: self.ctl.set_mode(m))
            self.mode_tiles[mid] = t
            add_equal(tiles, t)
        self.fans_tile = Tile(_("Lüfter + Leistung"), "fans", "standard", secondary=True)
        self.fans_tile.clicked.connect(lambda: self.toggle_fans())
        add_equal(tiles, self.fans_tile)
        p.addLayout(tiles)
        self.root.addWidget(w)

    def refresh_mode(self):
        mid = self.cfg["current_mode"]
        base = self.cfg.mode["base"]
        custom = mid not in self.mode_tiles
        for m, t in self.mode_tiles.items():
            t.set_active(m == mid)
        self.fans_tile.set_accent(BASE_ACCENT.get(base, "standard"))
        self.fans_tile.set_active(custom)
        self.mode_title.setText(_("Leistungsmodus: {mode}").format(mode=self.ctl.mode_label()))

    # ============================================================== panelGPU
    def _build_gpu(self):
        w, p = panel()
        row, self.gpu_title, right = section_header("gpu", _("GPU Modus"))
        self.gpu_info = label("", "gh-section-right")
        right.addWidget(self.gpu_info)
        p.addWidget(row)
        tiles = grid()
        for gid, text, ic, acc, tip in GPU_TILES:
            t = Tile(_(text), ic, acc)
            t.setToolTip(_(tip))
            t.clicked.connect(lambda _c=False, g=gid: self.ctl.set_gpu(g))
            self.gpu_tiles[gid] = t
            add_equal(tiles, t)
        p.addLayout(tiles)
        self.root.addWidget(w)

    def refresh_gpu(self, busy_target=None):
        if not self.gpu_tiles:
            return
        hwmode = self.ctl.gpu_hw
        pref = self.cfg["gpu_pref"]
        busy = busy_target or self.ctl.gpu_busy
        for g, t in self.gpu_tiles.items():
            if g == "optimized":
                t.set_active(pref == "optimized")
            else:
                t.set_active(g == hwmode and pref != "optimized")
            t.set_busy(g == busy_target)
            why = self.ctl.gpu_block_reason(g)
            t.setEnabled(why is None and not busy)
            tip = _(GPU_TIPS[g])
            t.setToolTip(tip + (_("\n\nGesperrt: {reason}").format(reason=why) if why else ""))
        txt = _("Wechseln …") if busy else self.ctl.gpu_label()
        pending = self.ctl.gpu_pending
        if pending and not busy:
            txt += _(" → {mode} (nach Neustart)").format(mode=gpu_label(pending))
        if self.cfg["eco_after_reboot"] and not busy:
            txt += _(" → Eco (nach Neustart)")
        self.gpu_title.setText(_("GPU Modus: {state}").format(state=txt))

    # =========================================================== panelScreen
    def _build_screen(self):
        w, p = panel()
        row, self.screen_title, right = section_header("screen", _("Bildschirm"))
        self.mid_info = label("", "gh-section-right")
        right.addWidget(self.mid_info)
        p.addWidget(row)
        tiles = grid()
        lo, hi = self.ctl.screen_rates()
        self.screen_tiles = {}
        for key, text in (("auto", _("Auto")), ("min", f"{lo}Hz"), ("max", f"{hi}Hz")):
            t = Tile(text, None, "gray", short=True)
            t.clicked.connect(lambda _c=False, k=key: self.ctl.set_screen(k))
            self.screen_tiles[key] = t
            add_equal(tiles, t)
        add_equal(tiles, QWidget())     # 4er-Raster wie im Original (4. Spalte = Miniled, hier leer)
        p.addLayout(tiles)
        self.root.addWidget(w)
        self.refresh_screen(self.ctl.current_hz)

    def refresh_screen(self, hz):
        mode = self.cfg["screen_mode"]
        lo, hi = self.ctl.screen_rates()
        self.screen_tiles["min"].set_label(f"{lo}Hz")
        self.screen_tiles["max"].set_label(f"{hi}Hz")
        for k, t in self.screen_tiles.items():
            t.set_active(k == mode)
        self.screen_title.setText(_("Bildschirm: {hz}Hz").format(hz=hz) if hz else _("Bildschirm"))

    # ============================================================ panelGamma
    def _build_gamma(self):
        w, p = panel()
        row, _t, right = section_header("gamma", _("Flackerfreies Dimmen / Darstellungsmodus"))
        self.dim_value = label(f"{self.cfg['dim']}%", "gh-section-right")
        right.addWidget(self.dim_value)
        p.addWidget(row)
        self.dim_scale = Scale(10, 100, 1, self.cfg["dim"], self._on_dim)
        p.addWidget(self.dim_scale)
        drops = grid()
        splendid = Dropdown(SPLENDID, self.cfg["splendid"] if self.cfg["splendid"] in SPLENDID else "Default",
                            lambda v: self.ctl.set_color(splendid=v),
                            display=lambda v: _(SPLENDID_LABELS.get(v, v)))
        temp = Dropdown(TEMPS, self.cfg["color_temp"], lambda v: self.ctl.set_color(temp=v),
                        display=lambda v: _(TEMP_LABELS.get(v, v)))
        gamut = Dropdown(GAMUTS, self.cfg["gamut"], self.ctl.set_gamut,
                         display=lambda g: _("Gamut: {gamut}").format(gamut=g))
        splendid.setToolTip(_(
            "Original: unverändert. OLED Premium: Allround-Modus mit mehr Tiefe und Kontrast, Schatten bleiben "
            "erhalten. Natürlich: neutrale Tonkurve und Weißpunkt. Lebendig: kräftiger Kontrast. Kino: tiefere Mitten. Gaming: leichter Kontrast. "
            "Competitive: dunkle Bereiche aufgehellt. Wirkt auch in Spielen, kostet keine Leistung."))
        gamut.setToolTip(_(
            "Farbraum über die ASUS-Farbprofile des Panels (nur für diesen Benutzer). Wirkt in Programmen mit "
            "Farbmanagement; mit „Automatische Farbverwaltung“ von Windows auch auf dem ganzen Desktop."))
        for d in (splendid, temp, gamut):
            add_equal(drops, d)
        p.addLayout(drops)
        self.root.addWidget(w)

    def _on_dim(self, v):
        self.dim_value.setText(f"{v}%")
        self._dim_apply(v)

    # ===================================================== panelMatrix (Slash)
    def _build_slash(self):
        w, p = panel()
        row, _t, _r = section_header("slash", _("Slash Lighting"))
        p.addWidget(row)
        box = grid()
        s = self.cfg["slash"]
        add_equal(box, Dropdown(SLASH_BRIGHT, s["brightness"], lambda v: self.ctl.set_slash(brightness=v),
                                display=_))
        add_equal(box, Dropdown(kb.SLASH_MODES, s["mode"], lambda v: self.ctl.set_slash(mode=v),
                                display=lambda m: _(SLASH_LABELS[m]) if m in SLASH_LABELS else m))
        btn = SmallButton(_("Slash"), main=True)
        btn.clicked.connect(lambda: self._slash_popover(btn))
        add_equal(box, btn)
        p.addLayout(box)
        self.root.addWidget(w)

    def _slash_popover(self, btn):
        pop = Popover(btn)
        v = pop.body
        if not self.ctl.caps["slash"]:
            v.addWidget(label(_("Slash-Gerät (0B05:19B6) nicht gefunden"), "gh-dim-label"))
        s = self.cfg["slash"]
        opts = [("show_on_boot", N_("Start- und Herunterfahranimation")),
                ("show_on_sleep", N_("Standby-Animation")),
                ("battery_warning", N_("Warnung bei niedrigem Akkustand")),
                ("off_on_battery", N_("Im Batteriebetrieb abschalten")),
                ("off_on_lid", N_("Deckel"))]
        for key, text in opts:
            v.addWidget(check(_(text), s.get(key, False), lambda a, k=key: self.ctl.set_slash(**{k: a})))
        row = hbox(None, 6)
        row.addWidget(label(_("Intervall")))
        sc = Scale(0, 5, 1, s.get("interval", 0), lambda x: self.ctl.set_slash(interval=x))
        sc.setFixedWidth(140)
        row.addWidget(sc)
        v.addLayout(row)
        pop.popup()

    # ========================================================= panelKeyboard
    def _build_keyboard(self):
        w, p = panel()
        row, _t, right = section_header("keyboard", _("Laptoptastatur"))
        self.overlay_btn = SmallButton(_("Overlay"), tiny=True)
        self.overlay_btn.clicked.connect(self._toggle_overlay)
        self.fnlock_btn = SmallButton(_("FN-Lock"), tiny=True)
        self.fnlock_btn.setToolTip(_("Fn+F Funktionen ohne Fn Taste nutzen"))
        self.fnlock_btn.clicked.connect(lambda: self.ctl.set_fn_lock(not self.cfg["fn_lock"]))
        right.addWidget(self.overlay_btn)
        right.addWidget(self.fnlock_btn)
        p.addWidget(row)
        box = grid()
        k = self.cfg["kbd"]
        aura_drop = Dropdown(AURA_LABELS, k["mode"], lambda v: self.ctl.set_kbd(mode=v), display=_)
        add_equal(box, aura_drop)
        color_btn = SmallButton(_("Farbe"), main=True)
        if not self.ctl.caps["aura"]:
            for x in (aura_drop, color_btn):
                x.setEnabled(False)
                x.setToolTip(_("Diese Tastatur hat keine RGB-Beleuchtung"))
        self.swatch = Swatch(k["color"])
        color_btn.box.addWidget(self.swatch, 0, Qt.AlignVCenter)
        color_btn.clicked.connect(self._pick_color)
        add_equal(box, color_btn)
        extra = SmallButton(_("Extra"), "settings", main=True)
        extra.clicked.connect(lambda: self.open_extra())
        add_equal(box, extra)
        p.addLayout(box)
        self.root.addWidget(w)
        self.refresh_toggles()

    def _pick_color(self):
        dlg = QColorDialog(QColor(self.cfg["kbd"]["color"]), self.window())
        dlg.setWindowTitle(_("Farbe"))
        dlg.setOption(QColorDialog.DontUseNativeDialog, True)
        winapi.dark_title_bar(dlg.winId())
        if dlg.exec():
            c = dlg.currentColor()
            self.ctl.set_kbd(color=c.name())
            self.swatch.set_color(c.name())

    def _toggle_overlay(self):
        self.cfg["overlay"] = not self.cfg["overlay"]
        self.refresh_toggles()

    def refresh_toggles(self):
        self.overlay_btn.set_on(self.cfg["overlay"], "on-eco")
        self.fnlock_btn.set_on(self.cfg["fn_lock"], "on-standard")

    # ========================================================== panelBattery
    def _build_battery(self):
        w, p = panel()
        cur = self.cfg["charge_limit"]
        row, self.battery_title, right = section_header(
            "battery", _("Ladebegrenzung: {percent}%").format(percent=cur))
        self.charge_info = label("", "gh-section-right")
        right.addWidget(self.charge_info)
        p.addWidget(row)
        box = hbox(None, 4)
        self.charge_scale = Scale(40, 100, 5, max(40, cur), self._on_charge)
        self.charge_scale.setEnabled(self.ctl.caps["connected"])
        box.addWidget(self.charge_scale, 1)
        self.full_btn = SmallButton("100%", tiny=True)
        self.full_btn.setToolTip(_("Einmalig auf 100% aufladen"))
        self.full_btn.clicked.connect(lambda: self.ctl.charge_full())
        box.addWidget(self.full_btn, 0, Qt.AlignVCenter)
        p.addLayout(box)
        self.root.addWidget(w)

    def _on_charge(self, v):
        self.battery_title.setText(_("Ladebegrenzung: {percent}%").format(percent=v))
        self._charge_apply(v)

    # ========================================================== panelStartup
    def _build_startup(self):
        w = QWidget()
        row = hbox(w, 6, (10, 2, 10, 0))
        self.autostart_cb = check(_("Beim Start ausführen"), self.ctl.autostart_enabled() or self.cfg["autostart"],
                                  self.ctl.set_autostart)
        row.addWidget(self.autostart_cb)
        row.addStretch(1)
        self.bat_info = label("", "gh-section-right")
        row.addWidget(self.bat_info)
        self.root.addWidget(w)

    # ========================================================== panelVersion
    def _build_version(self):
        w = QWidget()
        row = hbox(w, 0, (10, 4, 10, 0))
        ver = ClickLabel(_("Version: {version}").format(version=VERSION))
        set_role(ver, "version")
        ver.clicked.connect(lambda: winapi.open_url(updates.RELEASES_URL))
        self.version_label = ver
        row.addWidget(ver)
        row.addStretch(1)
        self.root.addWidget(w)

    # =========================================================== panelFooter
    def _build_footer(self):
        w = QWidget()
        bar = hbox(w, 4, (10, 6, 10, 10))
        about = SmallButton(_("Info"), "info")
        about.clicked.connect(lambda: self.open_about())
        upd = SmallButton(_("Aktualisierungen"), "updates")
        upd.clicked.connect(lambda: self.open_updates())
        close = SmallButton(_("Schließen"), "quit")
        close.clicked.connect(lambda: self.hide_window())
        for b in (about, upd, close):
            bar.addWidget(b, 1)
        self.root.addWidget(w)

    def set_update_available(self, available):
        set_role(self.version_label, "version-update" if available else "version")

    # ============================================================ Ereignisse
    def _on_event(self, ev, data):
        if ev in ("mode", "mode_label", "applied"):
            self.refresh_mode()
        elif ev == "gpu":
            self.refresh_gpu()
        elif ev == "gpu_busy":
            self.refresh_gpu(busy_target=data)
        elif ev == "screen":
            self.refresh_screen(data)
        elif ev == "fn_lock":
            self.refresh_toggles()
        elif ev == "telemetry":
            self._telemetry(data)

    def _telemetry(self, t):
        def fan(v):
            return _("  Lüfter: {rpm}RPM").format(rpm=v) if v is not None else ""
        cpu_temp = f": {t.cpu_temp:.0f}°C" if t.cpu_temp is not None else ""
        self.cpu_info.setText(f"CPU{cpu_temp}{fan(t.cpu_fan)}")
        gpu_temp = f": {t.gpu_temp:.0f}°C" if t.gpu_temp is not None else ""
        if self.gpu_tiles:
            self.gpu_info.setText(f"GPU{gpu_temp}{fan(t.gpu_fan)}")
        self.mid_info.setText(_("Mid Lüfter: {rpm}RPM").format(rpm=t.mid_fan) if t.mid_fan is not None else "")
        if t.bat_watts is not None and t.bat_status in ("Charging", "Discharging"):
            word = _("Lädt") if t.bat_status == "Charging" else _("Entlädt")
            self.charge_info.setText(_("{state}: {watts}W").format(state=word, watts=de(abs(t.bat_watts))))
        else:
            self.charge_info.setText("")
        if t.battery is not None:
            self.bat_info.setText(_("Akkustand: {percent}%").format(percent=de(t.battery)))
