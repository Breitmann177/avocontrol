"""Fenster „Lüfter und Leistung - <CPU>“ – 1:1 wie avocontrol/ui_fans.py (Linux)."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QPushButton, QWidget

from .config import CPU_BOOST, FAN_MAX_RPM, HYSTERESIS, POWER_MODES
from .i18n import N_, _
from .widgets import (BUTTON_MAIN, COLORS, Debouncer, Dropdown, FanCurveGraph, Scale, SmallButton,
                      check, hbox, icon, label, section_header, vbox)

GRAPHS = [("cpu", N_("CPU Lüfterprofil, RPM/°C"), "#3AAEEF"),
          ("gpu", N_("GPU Lüfterprofil, RPM/°C"), "#FF2020"),
          ("mid", N_("Mittleres Lüfterprofil, RPM/°C"), "#06B48A")]

# (Schlüssel, Beschriftung, Einheit, Attribut, Standardbereich)
LIMITS = [("pl1", "PL1 (CPU sustained)", "W", "ppt_pl1_spl", (5, 125)),
          ("pl2", "PL2 (CPU long boost)", "W", "ppt_pl2_sppt", (5, 175)),
          ("cross", "Cross Loading Processor Power", "W", "ppt_apu_sppt", (5, 125)),
          ("dyn_boost", "GPU to CPU Dynamic Boost", "W", "nv_dynamic_boost", (0, 25)),
          ("temp_limit", "CPU Temperature Limit", "°C", None, (75, 100))]


class TabButton(QPushButton):
    """button.gh-tab: „CPU“ mit 2-px-Rahmen in colorStandard."""

    def __init__(self, text):
        super().__init__(text)
        self.setFixedSize(76, 34)
        self.setFocusPolicy(Qt.NoFocus)
        c = COLORS["standard"]
        self.setStyleSheet(
            f"QPushButton {{ color: #F0F0F0; border: 2px solid {c}; border-radius: 5px;"
            f" background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 rgba(58,174,239,32),"
            f" stop:0.2 {BUTTON_MAIN}, stop:1 {BUTTON_MAIN}); }}")


class FansPanel(QWidget):
    def __init__(self, ctl):
        super().__init__()
        self.setObjectName("ghRoot")
        self.ctl = ctl
        self.cfg = ctl.cfg
        self._apply_limits = Debouncer(700, ctl.apply_limits)
        self._apply_fans = Debouncer(400, ctl.apply_fans)
        cols = hbox(self, 0)
        cols.addWidget(self._build_left())
        cols.addWidget(self._build_right(), 1)
        ctl.connect(self._on_event)
        self.load_mode()

    # =============================================================== links
    def _build_left(self):
        w = QWidget()
        w.setFixedWidth(300)
        box = vbox(w, 4, (0, 0, 0, 0))

        tab = TabButton("CPU")
        tabrow = hbox(None, 0, (10, 8, 0, 0))
        tabrow.addWidget(tab)
        tabrow.addStretch(1)
        box.addLayout(tabrow)

        row, _t, _r = section_header("perf", _("Windows Power Mode"))
        box.addWidget(row)
        self.power_drop = Dropdown(POWER_MODES, None, lambda v: self._set("power_mode", v, reapply=True))
        self.power_drop.setToolTip(_("Windows-Energiemodus (Einstellungen → System → Strom)"))
        box.addLayout(self._indent(self.power_drop))

        row, _t, _r = section_header("boost", _("CPU-Boost"))
        box.addWidget(row)
        self.boost_drop = Dropdown(CPU_BOOST, None, lambda v: self._set("cpu_boost", v, reapply=True))
        self.boost_drop.setToolTip(_("Disabled: Turbo aus (Prozessor-Leistungssteigerungsmodus) – kühl und leise"))
        box.addLayout(self._indent(self.boost_drop))

        row, _t, _r = section_header("gpu", _("Grafik"))
        row.layout().setContentsMargins(10, 8, 10, 2)
        box.addWidget(row)
        floor = self.cfg["igpu_floor"]
        self.igpu_cb = check(_("Flüssige 240 Hz (iGPU ≥ {mhz} MHz)").format(mhz=floor["mhz"]),
                             floor["enabled"], self.ctl.set_igpu_floor)
        self.igpu_cb.setEnabled(False)
        self.igpu_cb.setToolTip(_("Unter Windows hält der Intel-Grafiktreiber den Takt bei 240 Hz selbst hoch – "
                                  "dafür ist hier nichts nötig."))
        box.addLayout(self._indent(self.igpu_cb, right=0))

        row, _t, _r = section_header("cpu", _("Leistungsbegrenzung"))
        row.layout().setContentsMargins(10, 8, 10, 2)
        box.addWidget(row)
        arm = self.ctl.caps["armoury"]
        self.limit_widgets = {}
        for key, text, unit, attr, (lo, hi) in LIMITS:
            available = (attr is None and self.ctl.caps["tcc"]) or (attr is not None and attr in arm)
            head = hbox(None, 6, (14, 4, 14, 0))
            name = label(text, "gh-dim-label" if not available else None)
            val = label("", "gh-value")
            head.addWidget(name, 1)
            head.addWidget(val)
            sc = Scale(lo, hi, 1, lo, lambda v, k=key, u=unit: self._limit_changed(k, v, u))
            if not available:
                tip = _("Von diesem Modell nicht bereitgestellt – Wert wird nur gespeichert")
                name.setToolTip(tip)
                sc.setToolTip(tip)
            box.addLayout(head)
            box.addLayout(self._indent(sc))
            self.limit_widgets[key] = (sc, val, unit)

        box.addStretch(1)
        self.limits_cb = check(_("Leistungsgrenzen anwenden"), False, self._limits_toggled)
        box.addLayout(self._indent(self.limits_cb, right=0, bottom=12))
        return w

    @staticmethod
    def _indent(widget, right=14, bottom=0):
        lay = hbox(None, 0, (14, 0, right, bottom))
        lay.addWidget(widget, 1 if right else 0)
        if not right:
            lay.addStretch(1)
        return lay

    # ============================================================== rechts
    def _build_right(self):
        w = QWidget()
        w.setMinimumWidth(520)
        box = vbox(w, 2, (0, 0, 0, 0))
        head = hbox(None, 6, (14, 8, 14, 0))
        head.addWidget(icon("fan", 16), 0, Qt.AlignVCenter)
        head.addWidget(label(_("BIOS Lüfterkurven"), "gh-section-title"))
        head.addStretch(1)
        self.mode_drop = Dropdown([], None, self._mode_selected, hexpand=False, display=self.ctl.mode_name)
        self.mode_drop.setFixedWidth(150)
        head.addWidget(self.mode_drop)
        plus = SmallButton("", "add", main=True)
        plus.setFixedWidth(36)
        plus.setToolTip(_("Eigenes Profil auf Basis des aktuellen anlegen"))
        plus.clicked.connect(self._add_mode)
        head.addWidget(plus)
        box.addLayout(head)

        self.snap_cb = check(_("Einrasten"), self.cfg["fans_snap"], self._snap_toggled)
        box.addLayout(self._indent(self.snap_cb, right=0))

        self.graphs = {}
        shown = self.ctl.caps["fans"] or ["cpu", "gpu"]
        for fan, title, color in GRAPHS:
            if fan not in shown:
                continue
            g = FanCurveGraph(_(title), color, FAN_MAX_RPM[fan], lambda pts, f=fan: self._curve_changed(f, pts))
            g.snap = self.cfg["fans_snap"]
            lay = hbox(None, 0, (8, 0, 14, 0))
            lay.addWidget(g)
            box.addLayout(lay)
            self.graphs[fan] = g
        if not self.ctl.caps["fan_curves"]:
            box.addLayout(self._indent(label(_("Dieses Modell bietet keine eigenen Lüfterkurven – Kurven werden nur "
                                               "gespeichert"), "gh-dim-label")))

        self.hyst = {}
        for key, text in (("hyst_up", _("Hysterese hoch")), ("hyst_down", _("Hysterese runter"))):
            row = hbox(None, 8, (14, 0, 14, 0))
            name = label(text)
            name.setFixedWidth(120)
            row.addWidget(name)
            sc = Scale(0, 2, 1, 1, lambda v, k=key: self._hyst_changed(k, v))
            sc.setToolTip(_("Die Lüftersteuerung der Firmware unterstützt keine Hysterese – "
                            "der Wert wird gespeichert, aber nicht an die Firmware übergeben."))
            val = label(_("Mittel"), "gh-value")
            val.setFixedWidth(60)
            row.addWidget(sc, 1)
            row.addWidget(val)
            box.addLayout(row)
            self.hyst[key] = (sc, val)

        bottom = hbox(None, 8, (14, 6, 14, 12))
        reset = SmallButton(_("Werkseinstellungen"))
        reset.clicked.connect(self._reset)
        bottom.addWidget(reset)
        bottom.addStretch(1)
        self.curves_cb = check(_("Lüfterkurve anwenden"), False, self._curves_toggled)
        bottom.addWidget(self.curves_cb)
        box.addLayout(bottom)
        return w

    # ============================================================ Laden
    def load_mode(self):
        cfg = self.cfg
        mid = cfg["current_mode"]
        m = cfg.mode
        self.mode_drop.set_items(list(cfg["mode_order"]), mid)
        self.power_drop.set_value(m["power_mode"])
        self.boost_drop.set_value(m["cpu_boost"])
        for key, (sc, val, unit) in self.limit_widgets.items():
            sc.set_silent(m[key])
            val.setText(f"{m[key]}{unit}")
        self.limits_cb.set_active(m["limits_enabled"])
        factory = self.ctl.factory_curves_rpm(mid)
        for fan, g in self.graphs.items():
            g.applied = m["curves_enabled"]
            g.set_points(m["curves"][fan], factory.get(fan))
        for key, (sc, val) in self.hyst.items():
            sc.set_silent(m.get(key, 1))
            val.setText(_(HYSTERESIS[m.get(key, 1)]))
        self.curves_cb.set_active(m["curves_enabled"])

    # ============================================================ Handler
    def _set(self, key, value, reapply=False):
        self.cfg.mode[key] = value
        self.cfg.save()
        if reapply:
            self.ctl.apply_mode()
            self.ctl.emit("mode", self.cfg["current_mode"])

    def _limit_changed(self, key, v, unit):
        self.limit_widgets[key][1].setText(f"{v}{unit}")
        self.cfg.mode[key] = v
        self.cfg.save()
        if self.cfg.mode["limits_enabled"]:
            self._apply_limits()
        else:
            self.ctl.emit("mode_label", self.cfg["current_mode"])

    def _limits_toggled(self, active):
        if self.cfg.mode["limits_enabled"] == active:
            return
        self._set("limits_enabled", active, reapply=True)

    def _curves_toggled(self, active):
        if self.cfg.mode["curves_enabled"] == active:
            return
        self.cfg.mode["curves_enabled"] = active
        self.cfg.save()
        for g in self.graphs.values():
            g.applied = active
            g.update()
        self.ctl.apply_fans()

    def _curve_changed(self, fan, pts):
        self.cfg.mode["curves"][fan] = [list(p) for p in pts]
        self.cfg.save()
        if self.cfg.mode["curves_enabled"]:
            self._apply_fans()

    def _snap_toggled(self, active):
        self.cfg["fans_snap"] = active
        for g in self.graphs.values():
            g.snap = active

    def _hyst_changed(self, key, v):
        self.hyst[key][1].setText(_(HYSTERESIS[v]))
        self._set(key, v)

    def _reset(self):
        self.ctl.reset_curves(self.cfg["current_mode"])
        self.load_mode()
        if self.cfg.mode["curves_enabled"]:
            self.ctl.apply_fans()

    def _mode_selected(self, mid):
        if mid in self.cfg["modes"] and mid != self.cfg["current_mode"]:
            self.ctl.set_mode(mid)

    def _add_mode(self):
        mid = self.cfg.add_custom_mode(self.cfg["current_mode"])
        self.ctl.set_mode(mid)

    def _on_event(self, ev, data):
        if ev == "mode":
            self.load_mode()
        elif ev == "telemetry":
            temps = {"cpu": data.cpu_temp, "mid": data.cpu_temp, "gpu": data.gpu_temp}
            for fan, g in self.graphs.items():
                v = temps.get(fan)
                g.set_current_temp(round(v) if v else None)

