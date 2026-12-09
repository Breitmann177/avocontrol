"""Main window and fan/power window."""
import copy

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QCheckBox, QColorDialog, QComboBox, QFrame, QGridLayout, QHBoxLayout, QLabel,
                               QPushButton, QSlider, QVBoxLayout, QWidget)

from . import VERSION
from .config import CPU_BOOST, FAN_MAX_RPM, KBD_BRIGHTNESS, KBD_MODES, POWER_MODES
from .i18n import N_, _
from .widgets import COLORS, CurveChart, Tile, app_icon, section_header, tinted_icon

MODE_TILES = [("quiet", N_("Leise"), "silent", "eco"),
              ("balanced", N_("Ausbalanciert"), "balanced", "standard"),
              ("turbo", N_("Turbo"), "turbo", "turbo")]
GPU_TILES = [("eco", N_("Eco"), "eco", "eco", N_("dGPU zum Stromsparen abschalten")),
             ("standard", N_("Standard"), "standard", "standard", N_("dGPU aktivieren")),
             ("ultimate", N_("Ultimativ"), "ultimate", "turbo",
              N_("Verbindet den Bildschirm mit der dGPU für maximale Leistung.")),
             ("optimized", N_("Optimiert"), "optimized", "eco",
              N_("Eco-Modus im Batteriebetrieb. Standard, wenn eingesteckt."))]
GPU_NAMES = {"eco": N_("Eco"), "standard": N_("Standard"), "ultimate": N_("Ultimativ")}
BRIGHTNESS_LABELS = {"off": N_("Aus"), "low": N_("Niedrig"), "medium": N_("Mittel"), "high": N_("Hoch")}
POWER_LABELS = {"Power Saver": N_("Energiesparen"), "Balanced": N_("Ausbalanciert"),
                "Performance": N_("Höchstleistung")}
BOOST_LABELS = {"Disabled": N_("Deaktiviert"), "Enabled": N_("Aktiviert"), "Aggressive": N_("Aggressiv"),
                "Efficient Enabled": N_("Effizient aktiviert"), "Efficient Aggressive": N_("Effizient aggressiv")}
MODE_ACCENT = {"quiet": "eco", "balanced": "standard", "performance": "turbo"}


def de_number(v):
    from .i18n import language
    s = f"{v:.1f}"
    return s.replace(".", ",") if language() == "de" else s


class MainWindow(QWidget):
    open_fans = Signal()
    open_about = Signal()
    check_updates = Signal()
    hide_requested = Signal()
    language_changed = Signal(str)

    def __init__(self, ctl):
        super().__init__()
        self.ctl = ctl
        self.cfg = ctl.cfg
        self.setObjectName("root")
        self.setWindowTitle("Avocontrol")
        self.setWindowIcon(app_icon())
        self.setFixedWidth(560)
        root = QVBoxLayout(self)
        root.setContentsMargins(12, 6, 12, 10)
        root.setSpacing(4)

        self.banner = QFrame()
        self.banner.setProperty("role", "banner")
        bl = QVBoxLayout(self.banner)
        self.banner_label = QLabel()
        self.banner_label.setWordWrap(True)
        bl.addWidget(self.banner_label)
        self.banner.hide()
        root.addWidget(self.banner)
        if not ctl.acpi.connected:
            self.show_banner(_("ASUS-Treiber nicht gefunden") + "\n" + _(
                "Avocontrol braucht den Treiber „ASUS System Control Interface“ (ATKACPI). Er kommt mit MyASUS "
                "oder über Windows Update. Bis dahin funktionieren nur Bildschirm und Energiemodus."))

        self._build_modes(root)
        self._build_gpu(root)
        self._build_screen(root)
        self._build_keyboard(root)
        self._build_battery(root)
        self._build_footer(root)
        ctl.connect(self.on_event)
        self.refresh_all()

    # ---------------------------------------------------------------- sections
    def show_banner(self, text):
        self.banner_label.setText(text)
        self.banner.show()

    def _build_modes(self, root):
        row, self.mode_title, self.cpu_info = section_header("perf", _("Leistungsmodus"))
        root.addWidget(row)
        grid = QGridLayout()
        grid.setSpacing(6)
        self.mode_tiles = {}
        for i, (mid, text, icon, accent) in enumerate(MODE_TILES):
            t = Tile(_(text), icon, accent)
            t.clicked.connect(lambda _c=False, m=mid: self.ctl.set_mode(m))
            grid.addWidget(t, 0, i)
            self.mode_tiles[mid] = t
        self.fans_tile = Tile(_("Lüfter + Leistung"), "fans", "standard", secondary=True)
        self.fans_tile.setCheckable(False)
        self.fans_tile.clicked.connect(self.open_fans.emit)
        grid.addWidget(self.fans_tile, 0, 3)
        root.addLayout(grid)

    def _build_gpu(self, root):
        row, self.gpu_title, self.gpu_info = section_header("gpu", _("GPU Modus"))
        root.addWidget(row)
        grid = QGridLayout()
        grid.setSpacing(6)
        self.gpu_tiles = {}
        for i, (key, text, icon, accent, tip) in enumerate(GPU_TILES):
            t = Tile(_(text), icon, accent)
            t.setToolTip(_(tip))
            t.clicked.connect(lambda _c=False, k=key: self.request_gpu(k))
            grid.addWidget(t, 0, i)
            self.gpu_tiles[key] = t
        root.addLayout(grid)

    def _build_screen(self, root):
        row, self.screen_title, right = section_header("screen", _("Bildschirm"))
        root.addWidget(row)
        lay = QHBoxLayout()
        lay.setSpacing(6)
        self.screen_tiles = {}
        for key in ("auto", "min", "max"):
            t = Tile("", None, "standard", short=True)
            t.clicked.connect(lambda _c=False, k=key: self.ctl.set_screen(k))
            lay.addWidget(t)
            self.screen_tiles[key] = t
        self.screen_tiles["auto"].setToolTip(
            _("Auto: im Batteriebetrieb die niedrigste, am Netzteil die höchste Bildrate."))
        self.overdrive_cb = QCheckBox(_("Panel Overdrive"))
        self.overdrive_cb.toggled.connect(lambda on: self.ctl.set_overdrive(on))
        lay.addWidget(self.overdrive_cb)
        root.addLayout(lay)

    def _build_keyboard(self, root):
        row, _t, _r = section_header("keyboard", _("Laptoptastatur"))
        root.addWidget(row)
        lay = QHBoxLayout()
        lay.setSpacing(6)
        self.kbd_mode = QComboBox()
        for m in KBD_MODES:
            self.kbd_mode.addItem(_(m), m)
        self.kbd_mode.currentIndexChanged.connect(
            lambda i: self.ctl.set_kbd(mode=self.kbd_mode.itemData(i)))
        self.kbd_color = QPushButton(_("Farbe"))
        self.kbd_color.clicked.connect(self.pick_color)
        self.kbd_bright = QComboBox()
        for b in KBD_BRIGHTNESS:
            self.kbd_bright.addItem(_(BRIGHTNESS_LABELS[b]), b)
        self.kbd_bright.currentIndexChanged.connect(
            lambda i: self.ctl.set_kbd(brightness=self.kbd_bright.itemData(i)))
        lay.addWidget(self.kbd_mode, 2)
        lay.addWidget(self.kbd_color, 1)
        lab = QLabel(_("Helligkeit"))
        lab.setProperty("role", "dim")
        lay.addWidget(lab)
        lay.addWidget(self.kbd_bright, 1)
        root.addLayout(lay)

    def _build_battery(self, root):
        row, self.battery_title, self.battery_info = section_header(
            "battery", _("Ladebegrenzung: {percent}%").format(percent=self.cfg["charge_limit"]))
        root.addWidget(row)
        lay = QHBoxLayout()
        self.charge = QSlider(Qt.Horizontal)
        self.charge.setRange(8, 20)            # 40 … 100 % in 5 % steps
        self.charge.setPageStep(1)
        self.charge.valueChanged.connect(
            lambda v: self.battery_title.setText(_("Ladebegrenzung: {percent}%").format(percent=v * 5)))
        self.charge.sliderReleased.connect(lambda: self.ctl.set_charge_limit(self.charge.value() * 5))
        self.charge.valueChanged.connect(self._charge_key)
        self.full_btn = QPushButton("100%")
        self.full_btn.setToolTip(_("Einmalig auf 100% aufladen"))
        self.full_btn.clicked.connect(self.ctl.charge_full)
        lay.addWidget(self.charge, 1)
        lay.addWidget(self.full_btn)
        root.addLayout(lay)
        self.charge_state = QLabel("")
        self.charge_state.setProperty("role", "dim")
        root.addWidget(self.charge_state)

    def _charge_key(self, v):
        if not self.charge.isSliderDown():
            self.ctl.set_charge_limit(v * 5)

    def _build_footer(self, root):
        line = QFrame()
        line.setFrameShape(QFrame.HLine)
        line.setStyleSheet("color: #333333;")
        root.addWidget(line)
        lay = QHBoxLayout()
        self.autostart_cb = QCheckBox(_("Beim Start ausführen"))
        self.autostart_cb.setChecked(bool(self.cfg["autostart"]))
        self.autostart_cb.toggled.connect(self.ctl.set_autostart)
        lay.addWidget(self.autostart_cb)
        lay.addStretch(1)
        lab = QLabel(_("Sprache"))
        lab.setProperty("role", "dim")
        lay.addWidget(lab)
        self.lang = QComboBox()
        for key, text in (("auto", N_("Systemsprache")), ("de", N_("Deutsch")), ("en", N_("Englisch"))):
            self.lang.addItem(_(text), key)
        self.lang.setCurrentIndex(max(0, self.lang.findData(self.cfg["language"])))
        self.lang.currentIndexChanged.connect(lambda i: self.language_changed.emit(self.lang.itemData(i)))
        lay.addWidget(self.lang)
        root.addLayout(lay)

        lay = QHBoxLayout()
        ver = QLabel(_("Version: {version}").format(version=VERSION))
        ver.setProperty("role", "dim")
        lay.addWidget(ver)
        lay.addStretch(1)
        for text, icon, sig in ((_("Info"), "info", self.open_about), (_("Aktualisierungen"), "updates",
                                                                       self.check_updates),
                                (_("Schließen"), "quit", self.hide_requested)):
            b = QPushButton(text)
            b.setIcon(tinted_icon(icon, size=16))
            b.clicked.connect(sig.emit)
            lay.addWidget(b)
        root.addLayout(lay)

    # ---------------------------------------------------------------- state
    def refresh_all(self):
        self.refresh_mode()
        self.refresh_gpu()
        self.refresh_screen()
        self.refresh_kbd()
        v = self.cfg["charge_limit"] // 5
        self.charge.blockSignals(True)
        self.charge.setValue(v)
        self.charge.blockSignals(False)
        connected = self.ctl.acpi.connected
        for w in (self.charge, self.full_btn):
            w.setEnabled(connected)
        for t in self.mode_tiles.values():
            t.setEnabled(True)

    def refresh_mode(self):
        cur = self.cfg["current_mode"]
        for mid, t in self.mode_tiles.items():
            t.setChecked(mid == cur)
        base = self.cfg["modes"][cur]["base"]
        self.fans_tile.set_accent(MODE_ACCENT.get(base, "custom"))
        self.mode_title.setText(_("Leistungsmodus: {mode}").format(mode=self.ctl.mode_label()))

    def refresh_gpu(self, busy_target=None):
        state = self.ctl.gpu_state
        pref = self.cfg["gpu_pref"]
        has = self.ctl.has_dgpu()
        for key, t in self.gpu_tiles.items():
            t.setEnabled(has and not self.ctl.gpu_busy and (key != "ultimate" or self.ctl.acpi.has_mux()))
            t.setChecked((pref == "optimized" and key == "optimized") or
                         (pref != "optimized" and key == state))
            t.set_busy(key == busy_target)
        if busy_target:
            txt = _("Wechseln …")
        elif state is None:
            txt = _("Keine dGPU") if self.ctl.acpi.connected else _("Unbekannt")
        else:
            txt = _(GPU_NAMES[state])
        self.gpu_title.setText(_("GPU Modus: {state}").format(state=txt))

    def refresh_screen(self):
        rates = self.ctl.rates
        lo = self.ctl.rate_for("min")
        hi = self.ctl.rate_for("max")
        self.screen_tiles["auto"].setText(_("Auto"))
        self.screen_tiles["min"].setText(f"{lo}Hz" if lo else "60Hz")
        self.screen_tiles["max"].setText(f"{hi}Hz" if hi else "–")
        for key, t in self.screen_tiles.items():
            t.setChecked(self.cfg["screen_mode"] == key)
            t.setEnabled(bool(rates) and (key == "min" or len(rates) > 1 or key == "max"))
        hz = self.ctl.current_hz
        self.screen_title.setText(_("Bildschirm: {hz}Hz").format(hz=hz) if hz else _("Bildschirm"))
        od = self.ctl.overdrive_supported()
        self.overdrive_cb.setVisible(od)
        if od:
            self.overdrive_cb.blockSignals(True)
            self.overdrive_cb.setChecked(self.ctl.acpi.overdrive())
            self.overdrive_cb.blockSignals(False)

    def refresh_kbd(self):
        k = self.cfg["kbd"]
        for combo, value in ((self.kbd_mode, k["mode"]), (self.kbd_bright, k["brightness"])):
            combo.blockSignals(True)
            combo.setCurrentIndex(max(0, combo.findData(value)))
            combo.blockSignals(False)
        from PySide6.QtGui import QIcon, QPixmap
        swatch = QPixmap(14, 14)
        swatch.fill(QColor(k["color"]))
        self.kbd_color.setIcon(QIcon(swatch))

    def pick_color(self):
        c = QColorDialog.getColor(QColor(self.cfg["kbd"]["color"]), self, _("Farbe"))
        if c.isValid():
            self.ctl.set_kbd(color=c.name())
            self.refresh_kbd()

    def request_gpu(self, key):
        from PySide6.QtWidgets import QMessageBox
        if self.ctl.gpu_needs_reboot(key):
            msg = (_("Ultimativ verbindet den Bildschirm direkt mit der dGPU. Dafür ist ein Neustart nötig. "
                     "Jetzt neu starten?") if key == "ultimate" else
                   _("Ultimativ ausschalten? Dafür ist ein Neustart nötig. Jetzt neu starten?"))
            if QMessageBox.question(self, "Avocontrol", msg) != QMessageBox.Yes:
                self.refresh_gpu()
                return
        self.ctl.set_gpu(key, done=self._gpu_done)

    def _gpu_done(self, result):
        from PySide6.QtWidgets import QMessageBox
        from . import winapi
        if result == "reboot":
            winapi.reboot()
        elif result == "eco_failed":
            QMessageBox.warning(self, "Avocontrol", _(
                "Eco konnte nicht eingeschaltet werden. Schließe Programme, die die dGPU nutzen (Spiele, Browser "
                "mit Hardwarebeschleunigung, Videobearbeitung), und versuche es erneut."))
        self.refresh_gpu()

    def on_event(self, event, data):
        if event == "mode":
            self.refresh_mode()
        elif event == "gpu":
            self.refresh_gpu()
        elif event == "gpu_busy":
            self.refresh_gpu(busy_target=data)
        elif event in ("screen", "power"):
            self.refresh_screen()

    def update_telemetry(self, t):
        fan = lambda v: _("  Lüfter: {rpm}RPM").format(rpm=v) if v is not None else ""   # noqa: E731
        fans = t["fans"]
        self.cpu_info.setText((_("CPU: {temp}°C").format(temp=t["cpu_temp"]) if t["cpu_temp"] else "")
                              + fan(fans.get("cpu")))
        gpu = _("GPU: {temp}°C").format(temp=t["gpu_temp"]) if t["gpu_temp"] else ""
        self.gpu_info.setText(gpu + fan(fans.get("gpu")))
        parts = []
        if t["battery"] is not None:
            parts.append(_("Akkustand: {percent}%").format(percent=t["battery"]))
        if t["on_ac"] is False and t["discharge"]:
            parts.append(_("Entlädt: {watts}W").format(watts=de_number(abs(t["discharge"]))))
        elif t["on_ac"]:
            parts.append(_("Netzteil"))
        if fans.get("mid") is not None:
            parts.append(_("Mid Lüfter: {rpm}RPM").format(rpm=fans["mid"]))
        self.charge_state.setText("   ".join(parts))

    def closeEvent(self, e):
        e.ignore()
        self.hide_requested.emit()


class FansWindow(QWidget):
    """Fan curves and power limits for each mode (G-Helper's 'Fans + Power')."""

    def __init__(self, ctl):
        super().__init__()
        self.ctl = ctl
        self.cfg = ctl.cfg
        self.setObjectName("root")
        self.setWindowTitle(_("Lüfter und Leistung"))
        self.setWindowIcon(app_icon())
        self.setMinimumWidth(900)
        outer = QHBoxLayout(self)
        outer.setContentsMargins(12, 10, 12, 10)
        outer.setSpacing(14)

        left = QVBoxLayout()
        self.charts = {}
        names = {"cpu": _("CPU-Lüfter"), "gpu": _("GPU-Lüfter"), "mid": _("Mittlerer Lüfter")}
        colors = {"cpu": COLORS["standard"], "gpu": COLORS["eco"], "mid": COLORS["custom"]}
        for fan in ctl.fans:
            ch = CurveChart(names[fan], FAN_MAX_RPM[fan], colors[fan])
            ch.changed.connect(lambda f=fan: self._curve_changed(f))
            left.addWidget(ch)
            self.charts[fan] = ch
        note = QLabel(_("Ab 85 °C läuft jeder Lüfter mit mindestens 20 % (Schutz)."))
        note.setProperty("role", "dim")
        left.addWidget(note)
        outer.addLayout(left, 3)

        right = QVBoxLayout()
        right.setSpacing(6)
        lab = QLabel(_("Modus"))
        lab.setProperty("role", "title")
        right.addWidget(lab)
        self.mode_combo = QComboBox()
        for mid in self.cfg["mode_order"]:
            self.mode_combo.addItem(ctl.mode_label(mid), mid)
        self.mode_combo.currentIndexChanged.connect(lambda _i: self.load_mode())
        right.addWidget(self.mode_combo)

        self.curves_cb = QCheckBox(_("Eigene Lüfterkurven anwenden"))
        self.curves_cb.toggled.connect(lambda on: self._set("curves_enabled", on))
        right.addWidget(self.curves_cb)
        row = QHBoxLayout()
        self.factory_btn = QPushButton(_("Werkskurven"))
        self.factory_btn.clicked.connect(self.use_factory)
        self.reset_btn = QPushButton(_("Zurücksetzen"))
        self.reset_btn.clicked.connect(self.reset_curves)
        row.addWidget(self.factory_btn)
        row.addWidget(self.reset_btn)
        right.addLayout(row)

        right.addSpacing(8)
        sup = ctl.limits_supported()
        self.limits_cb = QCheckBox(_("Eigene Leistungsgrenzen anwenden"))
        self.limits_cb.toggled.connect(lambda on: self._set("limits_enabled", on))
        right.addWidget(self.limits_cb)
        self.sliders = {}
        specs = [("pl1", N_("Dauerleistung (PL1/SPL): {value}W"), 5, 150, sup["pl"]),
                 ("pl2", N_("Kurzzeitleistung (PL2/sPPT): {value}W"), 5, 175, sup["pl"]),
                 ("cross", N_("CPU-Grenze bei GPU-Last: {value}W"), 5, 125, sup["cross"]),
                 ("dyn_boost", N_("Dynamic Boost: {value}W"), 5, 25, sup["dyn_boost"]),
                 ("temp_limit", N_("Temperaturgrenze: {value}°C"), 75, 103, sup["temp"])]
        for key, text, lo, hi, ok in specs:
            lab = QLabel()
            s = QSlider(Qt.Horizontal)
            s.setRange(lo, hi)
            s.valueChanged.connect(lambda v, k=key, l=lab, t=text: (l.setText(_(t).format(value=v)),
                                                                    self._set(k, v, apply=False)))
            s.sliderReleased.connect(self.apply)
            s.setEnabled(ok)
            lab.setEnabled(ok)
            if not ok:
                lab.setToolTip(_("Diese Funktion unterstützt dein Laptop nicht."))
            right.addWidget(lab)
            right.addWidget(s)
            self.sliders[key] = (s, lab, text)

        right.addSpacing(8)
        lab = QLabel(_("Windows-Energiemodus"))
        lab.setProperty("role", "dim")
        right.addWidget(lab)
        self.power_combo = QComboBox()
        for p in POWER_MODES:
            self.power_combo.addItem(_(POWER_LABELS[p]), p)
        self.power_combo.currentIndexChanged.connect(
            lambda i: self._set("power_mode", self.power_combo.itemData(i)))
        right.addWidget(self.power_combo)
        lab = QLabel(_("CPU-Boost"))
        lab.setProperty("role", "dim")
        right.addWidget(lab)
        self.boost_combo = QComboBox()
        for b in CPU_BOOST:
            self.boost_combo.addItem(_(BOOST_LABELS[b]), b)
        self.boost_combo.currentIndexChanged.connect(
            lambda i: self._set("cpu_boost", self.boost_combo.itemData(i)))
        right.addWidget(self.boost_combo)
        right.addStretch(1)
        apply_btn = QPushButton(_("Anwenden"))
        apply_btn.clicked.connect(self.apply)
        right.addWidget(apply_btn)
        outer.addLayout(right, 2)

        for w in (self.curves_cb, self.factory_btn, self.reset_btn, self.limits_cb):
            w.setEnabled(ctl.acpi.connected)
        ctl.connect(self._on_event)
        self.select_current()

    def _on_event(self, event, _data):
        if event == "mode" and self.isVisible():
            self.select_current()

    def select_current(self):
        self.mode_combo.blockSignals(True)
        self.mode_combo.setCurrentIndex(max(0, self.mode_combo.findData(self.cfg["current_mode"])))
        self.mode_combo.blockSignals(False)
        self.load_mode()

    def mid(self):
        return self.mode_combo.currentData()

    def mode(self):
        return self.cfg["modes"][self.mid()]

    def load_mode(self):
        m = self.mode()
        self._loading = True
        factory = self.ctl.factory_curves(self.mid())
        for fan, ch in self.charts.items():
            ch.set_points(m["curves"][fan], factory.get(fan))
        self.curves_cb.setChecked(bool(m["curves_enabled"]))
        self.limits_cb.setChecked(bool(m["limits_enabled"]))
        for key, (s, lab, text) in self.sliders.items():
            s.blockSignals(True)
            s.setValue(int(m[key]))
            s.blockSignals(False)
            lab.setText(_(text).format(value=int(m[key])))
        for combo, key in ((self.power_combo, "power_mode"), (self.boost_combo, "cpu_boost")):
            combo.blockSignals(True)
            combo.setCurrentIndex(max(0, combo.findData(m[key])))
            combo.blockSignals(False)
        self._loading = False

    def _set(self, key, value, apply=True):
        if getattr(self, "_loading", False):
            return
        self.mode()[key] = value
        self.cfg.save()
        if apply:
            self.apply()

    def _curve_changed(self, fan):
        self.mode()["curves"][fan] = copy.deepcopy(self.charts[fan].points)
        self.cfg.save()
        if self.mode()["curves_enabled"]:
            self.apply()

    def use_factory(self):
        factory = self.ctl.factory_curves(self.mid())
        for fan, pts in factory.items():
            self.mode()["curves"][fan] = pts
        self.cfg.save()
        self.load_mode()
        self.apply()

    def reset_curves(self):
        self.cfg.reset_curves(self.mid())
        self.load_mode()
        self.apply()

    def apply(self):
        if self.mid() == self.cfg["current_mode"]:
            self.ctl.apply_mode()
