"""Persistente Einstellungen (~/.config/avocontrol/config.json)."""
import copy
import json
import os
import re
from pathlib import Path

from .i18n import CHOICES as LANGUAGE_CHOICES

APP_ID = "io.github.breitmann177.Avocontrol"
APP_NAME = "Avocontrol"
VERSION = "1.9.0"
GHELPER_BASE = "0.291.0"           # G-Helper-Version, deren Oberfläche nachgebaut ist

CONFIG_DIR = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "avocontrol"
CONFIG_FILE = CONFIG_DIR / "config.json"
# Vor der Umbenennung hieß das Programm „G-Helper Linux“: dessen Einstellungen beim ersten Start übernehmen.
LEGACY_CONFIG_FILE = CONFIG_DIR.parent / "g-helper-linux" / "config.json"


def _source_file():
    return CONFIG_FILE if CONFIG_FILE.exists() or not LEGACY_CONFIG_FILE.exists() else LEGACY_CONFIG_FILE

# Skala der Lüfterkurven-Diagramme (G-Helper zeigt % der Maximaldrehzahl als RPM)
FAN_MAX_RPM = {"cpu": 6400, "gpu": 6400, "mid": 10000}
FANS = ("cpu", "gpu", "mid")

# ---------------------------------------------------------------------------
# Profil "Leise" des GU606AP (Zephyrus G16 2026) – nur dort voreingestellt.
# Andere Modelle starten mit den Werkskurven/-grenzen der Firmware.
# ---------------------------------------------------------------------------
QUIET_CURVES = {
    "cpu": [[30, 0], [50, 0], [60, 0], [65, 0], [70, 2600], [80, 3000], [90, 3300], [100, 3600]],
    "gpu": [[30, 0], [50, 0], [60, 0], [65, 0], [70, 2900], [80, 3250], [90, 3500], [100, 3750]],
    "mid": [[30, 0], [50, 0], [60, 0], [65, 0], [70, 3400], [80, 4000], [90, 4500], [100, 5000]],
}

# Ausbalanciert: moderat; Turbo: früh und bis 100 %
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


def _mode(name, base, power_mode, boost, limits, pl1, pl2, cross, dyn, temp, curves_on, curves):
    return {
        "name": name,
        "base": base,                 # quiet | balanced | performance (Plattformprofil)
        "power_mode": power_mode,     # → EPP
        "cpu_boost": boost,           # → intel_pstate/no_turbo (+ EPP-Verschiebung)
        "limits_enabled": limits,
        "pl1": pl1, "pl2": pl2, "cross": cross, "dyn_boost": dyn, "temp_limit": temp,
        "curves_enabled": curves_on,
        "curves": copy.deepcopy(curves),
        "hyst_up": 1, "hyst_down": 1,
    }


def _board():
    try:
        with open("/sys/class/dmi/id/board_name") as f:
            return f.read().strip()
    except OSError:
        return ""


TUNED_BOARD = _board().startswith("GU606")      # Modell, für das die Voreinstellungen gemacht sind


def _default_modes():
    if TUNED_BOARD:
        return {
            "quiet": _mode("Leise", "quiet", "Balanced", "Disabled",
                           True, 80, 80, 50, 10, 97, True, QUIET_CURVES),
            "balanced": _mode("Ausbalanciert", "balanced", "Balanced", "Enabled",
                              False, 55, 65, 45, 15, 95, False, BALANCED_CURVES),
            "turbo": _mode("Turbo", "performance", "Performance", "Aggressive",
                           False, 110, 140, 90, 25, 100, True, TURBO_CURVES),
        }
    # Alle anderen: nur Plattformprofil + EPP, Lüfter und Watt bleiben bei der Firmware,
    # bis man selbst Kurven/Grenzen setzt (wie G-Helper beim ersten Start).
    return {
        "quiet": _mode("Leise", "quiet", "Power Saver", "Enabled",
                       False, 35, 45, 35, 5, 95, False, QUIET_CURVES),
        "balanced": _mode("Ausbalanciert", "balanced", "Balanced", "Enabled",
                          False, 55, 65, 45, 15, 95, False, BALANCED_CURVES),
        "turbo": _mode("Turbo", "performance", "Performance", "Aggressive",
                       False, 80, 100, 80, 25, 100, False, TURBO_CURVES),
    }


DEFAULTS = {
    "version": 1,
    "language": "auto",             # auto (system language) | de | en
    "current_mode": "quiet" if TUNED_BOARD else "balanced",
    "user_mode": "",                # zuletzt in Avocontrol gewählt – gilt beim Start (fremde Wechsel nur pro Sitzung)
    "mode_order": ["quiet", "balanced", "turbo"],
    "modes": _default_modes(),
    "gpu_pref": "",                 # eco | standard | ultimate | optimized ("" = nur Hardware anzeigen)
    "eco_after_reboot": "",
    "ultimate_enabled": False,      # Ultimativ (MUX) bewusst deaktiviert → Button grau
    "optimized_ac_target": "standard",
    "screen_mode": "max",           # auto | min | max (niedrigste / höchste Rate des Panels)
    "dim": 100,
    "splendid": "Default",
    "color_temp": "Cold",
    "gamut": "DCIP3",
    "slash": {"brightness": "Dunkel", "mode": "Dark", "interval": 0,
              "off_on_battery": True, "off_on_lid": True,
              "show_on_boot": True, "show_on_shutdown": True,
              "show_on_sleep": False, "battery_warning": True},
    "kbd": {"mode": "Statisch", "color": "#ffffff", "brightness": "high"},
    "overlay": False,
    "fn_lock": True,
    "fans_snap": True,
    # Flüssige 240 Hz: iGPU-Mindesttakt in Eco/Standard bei hoher Bildrate (sonst ursprünglicher Wert)
    "igpu_floor": {"enabled": True, "mhz": 1000},
    "autostart": True,
    "updates": {"auto": True, "skip_version": ""},   # wie G-Helper: alle 12 h prüfen und fragen
    "keybinds": {
        "KEY_PROG3": {"action": "toggle_window", "command": ""},   # ROG / Armoury-Taste
        "KEY_PROG4": {"action": "toggle_window", "command": ""},   # M4
        "KEY_PROG1": {"action": "toggle_window", "command": ""},
        "KEY_FN_F5": {"action": "cycle_mode", "command": ""},      # Fn+F5 Lüftertaste
        "KEY_F23": {"action": "none", "command": ""},              # Copilot
    },
    "automation": {
        "mode_on_ac": "",            # leer = nicht umschalten
        "mode_on_battery": "",
        "auto_eco_battery": False,
        "slash_off_battery": True,
    },
    "oled": {
        "panel_shift": False,        # Pixel Shift der oberen Leiste (GNOME-Erweiterung), nur auf Wunsch
        "protect": False,            # OLED-Schutz (GNOME-Einstellungen)
        "saved": {},                 # Originalwerte, die der OLED-Schutz überschrieben hat
    },
    "factory": {},                   # Werkskurven je Plattformprofil (PWM), automatisch erfasst
    "tcc_default": None,             # ursprünglicher TCC-Offset
}


def _merge(dst, src):
    for k, v in src.items():
        if k in dst and isinstance(dst[k], dict) and isinstance(v, dict) and k not in ("modes", "keybinds", "factory"):
            _merge(dst[k], v)
        else:
            dst[k] = v
    return dst


class Config:
    def __init__(self):
        self.data = copy.deepcopy(DEFAULTS)
        self.load()

    def load(self):
        try:
            source = _source_file()
            with open(source) as f:
                stored = json.load(f)
            _merge(self.data, stored)
            if source != CONFIG_FILE:
                self.save()
        except FileNotFoundError:
            self.save()
        except (OSError, json.JSONDecodeError) as e:
            print(f"[config] could not read {CONFIG_FILE}: {e} – using defaults")
        # fehlende Standardmodi ergänzen
        for mid, m in DEFAULTS["modes"].items():
            self.data["modes"].setdefault(mid, copy.deepcopy(m))
        for mid in self.data["modes"]:
            if mid not in self.data["mode_order"]:
                self.data["mode_order"].append(mid)
        if self.data["current_mode"] not in self.data["modes"]:
            self.data["current_mode"] = DEFAULTS["current_mode"]
        if self.data.get("user_mode") not in self.data["modes"]:
            self.data["user_mode"] = self.data["current_mode"]
        # alte Versionen speicherten feste Hz ("60"/"240") → min/max, passt für jedes Panel
        sm = str(self.data.get("screen_mode", "max"))
        if sm.isdigit():
            self.data["screen_mode"] = "min" if int(sm) <= 60 else "max"
        if self.data.get("language") not in LANGUAGE_CHOICES:
            self.data["language"] = "auto"
        # A broken keyboard colour (hand-edited file) must not stop the app from starting.
        kbd = self.data.get("kbd")
        if not isinstance(kbd, dict):
            self.data["kbd"] = kbd = copy.deepcopy(DEFAULTS["kbd"])
        if not isinstance(kbd.get("color"), str) or not re.fullmatch(r"#?[0-9a-fA-F]{6}", kbd["color"]):
            kbd["color"] = DEFAULTS["kbd"]["color"]

    def save(self):
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        tmp = CONFIG_FILE.with_suffix(".tmp")
        with open(tmp, "w") as f:
            json.dump(self.data, f, indent=2, ensure_ascii=False)
        os.replace(tmp, CONFIG_FILE)

    # bequeme Zugriffe ------------------------------------------------------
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
        default = DEFAULTS["modes"].get(mid)
        if default:
            self.data["modes"][mid]["curves"] = copy.deepcopy(default["curves"])
        self.save()


def stored_language():
    """Language preference from config.json without creating the file (used before the UI exists)."""
    try:
        with open(_source_file()) as f:
            value = json.load(f).get("language", "auto")
    except (OSError, ValueError, AttributeError):
        return "auto"
    return value if value in LANGUAGE_CHOICES else "auto"


def rpm_to_pwm(fan, rpm):
    return max(0, min(255, round(min(rpm, FAN_MAX_RPM[fan]) / FAN_MAX_RPM[fan] * 255)))


def pwm_to_rpm(fan, pwm):
    return round(pwm / 255 * FAN_MAX_RPM[fan] / 50) * 50
