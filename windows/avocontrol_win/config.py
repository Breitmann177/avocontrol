"""Persistente Einstellungen in %APPDATA%\\Avocontrol\\config.json.

Gleiche Schlüssel und Voreinstellungen wie die Linux-Ausgabe (avocontrol/config.py), dazu
die Windows-eigenen Werte (Ladebegrenzung und Panel Overdrive liegen unter Windows nicht
in einem Systemdienst, sondern werden beim Start gesetzt).
"""
import copy
import json
import os
import re
from pathlib import Path

from . import APP_NAME, GHELPER_BASE, VERSION, winapi  # noqa: F401 – re-exported
from .i18n import CHOICES as LANGUAGE_CHOICES


def config_dir():
    override = os.environ.get("AVOCONTROL_CONFIG_DIR")
    if override:
        return Path(override)
    base = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
    return Path(base) / "Avocontrol"


# Skala der Lüfterkurven-Diagramme (G-Helper zeigt % der Maximaldrehzahl als RPM)
FAN_MAX_RPM = {"cpu": 6400, "gpu": 6400, "mid": 10000}
FANS = ("cpu", "gpu", "mid")

# Profile wie in der Linux-Ausgabe; tests/test_config.py prüft, dass sie gleich bleiben.
QUIET_CURVES = {
    "cpu": [[30, 0], [50, 0], [60, 0], [65, 0], [70, 2600], [80, 3000], [90, 3300], [100, 3600]],
    "gpu": [[30, 0], [50, 0], [60, 0], [65, 0], [70, 2900], [80, 3250], [90, 3500], [100, 3750]],
    "mid": [[30, 0], [50, 0], [60, 0], [65, 0], [70, 3400], [80, 4000], [90, 4500], [100, 5000]],
}
BALANCED_CURVES = {
    "cpu": [[30, 0], [50, 1300], [60, 1900], [65, 2400], [70, 2900], [80, 3600], [90, 4300], [100, 5000]],
    "gpu": [[30, 0], [50, 1300], [60, 1900], [65, 2400], [70, 2900], [80, 3600], [90, 4300], [100, 5000]],
    "mid": [[30, 0], [50, 2000], [60, 3000], [65, 3700], [70, 4400], [80, 5500], [90, 6700], [100, 7800]],
}
TURBO_CURVES = {
    "cpu": [[30, 1300], [50, 1900], [60, 2600], [65, 3200], [70, 3800], [80, 4800], [90, 5800], [100, 6400]],
    "gpu": [[30, 1300], [50, 1900], [60, 2600], [65, 3200], [70, 3800], [80, 4800], [90, 5800], [100, 6400]],
    "mid": [[30, 2000], [50, 3000], [60, 4000], [65, 5000], [70, 6000], [80, 7500], [90, 9000], [100, 10000]],
}

POWER_MODES = ["Power Saver", "Balanced", "Performance"]
CPU_BOOST = ["Disabled", "Enabled", "Aggressive", "Efficient Enabled", "Efficient Aggressive"]
HYSTERESIS = ["Niedrig", "Mittel", "Hoch"]
KBD_MODES = ["Statisch", "Atmend", "Farbzyklus", "Stroboskop"]
KBD_LEVELS = ["off", "low", "med", "high"]


def _mode(name, base, power_mode, boost, limits, pl1, pl2, cross, dyn, temp, curves_on, curves):
    return {
        "name": name,
        "base": base,                 # quiet | balanced | performance (Firmware-Modus)
        "power_mode": power_mode,     # Windows-Energiemodus (Overlay)
        "cpu_boost": boost,           # Prozessor-Leistungssteigerungsmodus
        "limits_enabled": limits,
        "pl1": pl1, "pl2": pl2, "cross": cross, "dyn_boost": dyn, "temp_limit": temp,
        "curves_enabled": curves_on,
        "curves": copy.deepcopy(curves),
        "hyst_up": 1, "hyst_down": 1,
    }


def tuned_board(board=None):
    board = winapi.board_name() if board is None else board
    return board.upper().startswith("GU606")


def default_modes(tuned):
    if tuned:
        return {
            "quiet": _mode("Leise", "quiet", "Balanced", "Disabled",
                           True, 80, 80, 50, 10, 97, True, QUIET_CURVES),
            "balanced": _mode("Ausbalanciert", "balanced", "Balanced", "Enabled",
                              False, 55, 65, 45, 15, 95, False, BALANCED_CURVES),
            "turbo": _mode("Turbo", "performance", "Performance", "Aggressive",
                           False, 110, 140, 90, 25, 100, True, TURBO_CURVES),
        }
    return {
        "quiet": _mode("Leise", "quiet", "Power Saver", "Enabled",
                       False, 35, 45, 35, 5, 95, False, QUIET_CURVES),
        "balanced": _mode("Ausbalanciert", "balanced", "Balanced", "Enabled",
                          False, 55, 65, 45, 15, 95, False, BALANCED_CURVES),
        "turbo": _mode("Turbo", "performance", "Performance", "Aggressive",
                       False, 80, 100, 80, 25, 100, False, TURBO_CURVES),
    }


def defaults(tuned=None):
    tuned = tuned_board() if tuned is None else tuned
    return {
        "version": 1,
        "language": "auto",
        "current_mode": "quiet" if tuned else "balanced",
        "mode_order": ["quiet", "balanced", "turbo"],
        "modes": default_modes(tuned),
        "gpu_pref": "",                 # eco | standard | ultimate | optimized ("" = nur anzeigen)
        "eco_after_reboot": "",         # Startzeit des Systems, bei der Eco vorgemerkt wurde
        "ultimate_enabled": True,       # unter Windows funktioniert der MUX-Wechsel (Neustart)
        "optimized_ac_target": "standard",
        "screen_mode": "max",           # auto | min | max
        "overdrive": None,              # None = Firmware-Wert nicht anfassen
        "dim": 100,
        "splendid": "Default",
        "color_temp": "Neutral",
        "gamut": "DCIP3",
        "slash": {"brightness": "Dunkel", "mode": "Dark", "interval": 0,
                  "off_on_battery": True, "off_on_lid": True,
                  "show_on_boot": True, "show_on_shutdown": True,
                  "show_on_sleep": False, "battery_warning": True},
        "kbd": {"mode": "Statisch", "color": "#ffffff", "brightness": "high",
                "power": {"awake": True, "boot": True, "sleep": False, "shutdown": False}},
        "overlay": False,
        "fn_lock": True,
        "fans_snap": True,
        "igpu_floor": {"enabled": True, "mhz": 1000},
        "charge_limit": 80,
        "autostart": True,
        "updates": {"auto": True, "skip_version": "", "last_check": 0},
        "keybinds": {
            "KEY_PROG3": {"action": "toggle_window", "command": ""},   # ROG / Armoury-Taste
            "KEY_PROG4": {"action": "toggle_window", "command": ""},   # M4
            "KEY_PROG1": {"action": "toggle_window", "command": ""},
            "KEY_FN_F5": {"action": "cycle_mode", "command": ""},      # Fn+F5 Lüftertaste
            "KEY_F23": {"action": "none", "command": ""},              # Copilot
        },
        "automation": {
            "mode_on_ac": "",
            "mode_on_battery": "",
            "auto_eco_battery": False,
            "slash_off_battery": True,
        },
        "oled": {"panel_shift": False, "protect": False, "saved": {}},
    }


def _merge(dst, src):
    for k, v in src.items():
        if k in dst and isinstance(dst[k], dict) and isinstance(v, dict) and k not in ("modes", "keybinds", "saved"):
            _merge(dst[k], v)
        else:
            dst[k] = v
    return dst


class Config:
    def __init__(self, tuned=None):
        self.defaults = defaults(tuned)
        self.data = copy.deepcopy(self.defaults)
        self.dir = config_dir()
        self.file = self.dir / "config.json"
        self.load()

    def load(self):
        try:
            with open(self.file, encoding="utf-8") as f:
                stored = json.load(f)
            if isinstance(stored, dict):
                _merge(self.data, stored)
        except FileNotFoundError:
            self.save()
        except (OSError, ValueError) as e:
            print(f"[config] could not read {self.file}: {e} – using defaults")
        self._sanitize()

    def _sanitize(self):
        d = self.data
        if not isinstance(d.get("modes"), dict) or not d["modes"]:
            d["modes"] = copy.deepcopy(self.defaults["modes"])
        for mid, m in self.defaults["modes"].items():
            d["modes"].setdefault(mid, copy.deepcopy(m))
        for mid, m in d["modes"].items():
            for key, value in self.defaults["modes"]["balanced"].items():
                m.setdefault(key, copy.deepcopy(value))
            for fan in FANS:
                if not isinstance(m["curves"].get(fan), list) or len(m["curves"][fan]) != 8:
                    m["curves"][fan] = copy.deepcopy(BALANCED_CURVES[fan])
        d["mode_order"] = [m for m in d.get("mode_order", []) if m in d["modes"]]
        for mid in d["modes"]:
            if mid not in d["mode_order"]:
                d["mode_order"].append(mid)
        if d.get("current_mode") not in d["modes"]:
            d["current_mode"] = self.defaults["current_mode"]
        if d.get("language") not in LANGUAGE_CHOICES:
            d["language"] = "auto"
        if d.get("screen_mode") not in ("auto", "min", "max"):
            d["screen_mode"] = "max"
        if d.get("gpu_pref") not in ("", "eco", "standard", "ultimate", "optimized"):
            d["gpu_pref"] = ""
        kbd = d.get("kbd") if isinstance(d.get("kbd"), dict) else copy.deepcopy(self.defaults["kbd"])
        d["kbd"] = kbd
        if kbd.get("mode") not in KBD_MODES:
            kbd["mode"] = "Statisch"
        if kbd.get("brightness") == "medium":           # ältere Windows-Version
            kbd["brightness"] = "med"
        if kbd.get("brightness") not in KBD_LEVELS:
            kbd["brightness"] = "high"
        if not isinstance(kbd.get("color"), str) or not re.fullmatch(r"#?[0-9a-fA-F]{6}", kbd["color"]):
            kbd["color"] = "#ffffff"
        if not kbd["color"].startswith("#"):
            kbd["color"] = "#" + kbd["color"]
        if not isinstance(kbd.get("power"), dict):
            kbd["power"] = copy.deepcopy(self.defaults["kbd"]["power"])
        try:
            d["charge_limit"] = max(40, min(100, int(d.get("charge_limit", 80))))
        except (TypeError, ValueError):
            d["charge_limit"] = 80
        try:
            d["dim"] = max(10, min(100, int(d.get("dim", 100))))
        except (TypeError, ValueError):
            d["dim"] = 100

    def save(self):
        try:
            self.dir.mkdir(parents=True, exist_ok=True)
            tmp = self.file.with_suffix(".tmp")
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.data, f, indent=2, ensure_ascii=False)
            os.replace(tmp, self.file)
        except OSError as e:
            print(f"[config] could not save {self.file}: {e}")

    def __getitem__(self, key):
        return self.data[key]

    def __setitem__(self, key, value):
        self.data[key] = value
        self.save()

    @property
    def mode(self):
        return self.data["modes"][self.data["current_mode"]]

    def mode_by_id(self, mid):
        return self.data["modes"][mid]

    def add_custom_mode(self, base_mid):
        base = self.data["modes"][base_mid]
        n = 1
        while f"custom{n}" in self.data["modes"]:
            n += 1
        mid = f"custom{n}"
        m = copy.deepcopy(base)
        m["name"] = f"Benutzerdefiniert {n}"
        self.data["modes"][mid] = m
        self.data["mode_order"].append(mid)
        self.save()
        return mid

    def reset_curves(self, mid):
        default = self.defaults["modes"].get(mid)
        if default:
            self.data["modes"][mid]["curves"] = copy.deepcopy(default["curves"])
        self.save()


def stored_language():
    try:
        with open(config_dir() / "config.json", encoding="utf-8") as f:
            value = json.load(f).get("language", "auto")
    except (OSError, ValueError, AttributeError):
        return "auto"
    return value if value in LANGUAGE_CHOICES else "auto"
