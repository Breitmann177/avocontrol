"""Logik der Windows-Ausgabe – gleiche Schnittstelle wie avocontrol/controller.py der Linux-Ausgabe,
damit die Oberfläche 1:1 dieselbe bleibt.

Hardwarezugriffe laufen nacheinander in einem Arbeits-Thread; Ergebnisse kommen über ``post``
(führt eine Funktion im Qt-Thread aus) zurück. Ereignisse (``emit``) gibt es nur im Qt-Thread.
"""
import logging
import queue
import re
import threading
import time
from dataclasses import dataclass

from . import acpi as A
from . import i18n, winapi
from .config import FAN_MAX_RPM, FANS
from .display import Display
from .i18n import N_, _
from .keyboard import Slash

log = logging.getLogger("avocontrol")

GPU_LABELS = {"eco": N_("Eco"), "standard": N_("Standard"), "ultimate": N_("Ultimativ"),
              "optimized": N_("Optimiert"), None: "–"}
BUILTIN_MODE_NAMES = (N_("Leise"), N_("Ausbalanciert"), N_("Turbo"))
CUSTOM_MODE_NAME = re.compile(r"Benutzerdefiniert (\d+)")

# Leistungsgrenzen: Armoury-Attributname der Linux-Ausgabe → ATKACPI-Geräte (erstes unterstütztes)
LIMIT_DEVICES = {
    "ppt_pl1_spl": (A.PPT_APUA3,),
    "ppt_pl2_sppt": (A.PPT_APUA0,),
    "ppt_apu_sppt": (A.PPT_CROSS9F, A.PPT_TOTAL9A),
    "nv_dynamic_boost": (A.PPT_GPUC0,),
}
GPU_SWITCH_TIMEOUT = 25           # s, bis Windows die dGPU entfernt bzw. wieder eingebunden hat
HIDDEN_POLL_S = 30                # s zwischen zwei Akku-Abfragen, solange kein Fenster offen ist


def gpu_label(mode):
    return _(GPU_LABELS[mode]) if mode in GPU_LABELS and mode else (str(mode) if mode else "–")


@dataclass
class Telemetry:
    cpu_temp: float = None
    gpu_temp: float = None
    cpu_fan: int = None
    gpu_fan: int = None
    mid_fan: int = None
    battery: float = None
    bat_watts: float = None
    bat_status: str = None
    on_ac: bool = True
    charge_limit: int = None


class Controller:
    def __init__(self, cfg, acpi, keyboard, post=None, dry_run=False):
        self.cfg = cfg
        self.acpi = acpi
        self.kbd = keyboard
        self.slash = Slash(keyboard.devices, long=winapi.board_name().upper().startswith(
            ("GA405", "GU405", "GU606", "GX651")))
        self.dry_run = dry_run
        self.post = post or (lambda fn: fn())
        self.display = Display()
        self.listeners = []
        self.gpu_hw = None
        self.gpu_pending = None
        self.gpu_busy = False
        self._boot_mux = None
        self.on_ac = True
        self.rates, self.current_hz = [], None
        self.telemetry = Telemetry(charge_limit=cfg["charge_limit"])
        self.toast = lambda msg: log.info("toast: %s", msg)
        self.osd = lambda title, body="": None
        self.ask_reboot = lambda msg: None
        self.ask_logout = lambda msg: None
        self.ask_eco_busy = lambda names, retry, schedule: None
        self.ask_restart_app = lambda: None
        self.visible = lambda: True       # die App meldet, ob gerade ein Fenster offen ist (Sensorabfrage)
        self.ask_gamma_unlock = lambda: None
        self._queue = queue.Queue()
        self._tele_busy = False
        self._last_tick = time.monotonic()
        self._ticks = 0
        self._gpu_temp_at = 0
        self._oneshot = False
        threading.Thread(target=self._worker, name="avocontrol-hw", daemon=True).start()
        self.caps = self._capabilities()
        log.info("[hw] %s · fans %s · dGPU %s · RGB %s · Slash %s", winapi.model_title(), self.caps["fans"],
                 self.caps["dgpu"], self.caps["aura"], self.caps["slash"])

    # ------------------------------------------------------------------ Ausstattung
    def _capabilities(self):
        a = self.acpi
        con = a.connected
        fans = [f for f in FANS if con and a.supported(A.FAN_IDS[f])]
        armoury = {}
        for name, devices in LIMIT_DEVICES.items():
            if con and any(a.supported(d) for d in devices):
                armoury[name] = {}
        dgpu = con and (a.supported(A.GPU_ECO_ROG) or a.supported(A.GPU_MUX_ROG))
        return {
            "dgpu": dgpu or winapi.nvidia_present(),
            "mux": con and a.has_mux(),
            "fans": fans or ["cpu", "gpu"],
            "fan_curves": con and any(a.supported(A.CURVE_IDS[f]) or a.supported(A.FAN_IDS[f]) for f in FANS),
            "armoury": armoury,
            "tcc": con and a.supported(A.PPT_TEMP9E),
            "rapl": False,
            "aura": self.kbd.rgb(),
            "kbd_led": self.kbd.available() or (con and a.supported(A.TUF_KB_BRIGHTNESS)),
            "fn_lock": con and a.supported(A.FN_LOCK),
            "slash": self.slash.supported(),
            "boot_sound": con and a.supported(A.BOOT_SOUND),
            "connected": con,
        }

    # ------------------------------------------------------------------ Ereignisse / Thread
    def connect(self, fn):
        self.listeners.append(fn)

    def emit(self, event, data=None):
        for fn in list(self.listeners):
            fn(event, data)

    def submit(self, fn, done=None):
        self._queue.put((fn, done))

    def _worker(self):
        while True:
            fn, done = self._queue.get()
            try:
                result = fn()
            except Exception as e:      # noqa: BLE001 – Arbeits-Thread am Leben halten, Fehler melden
                log.exception("hardware call failed")
                result = e
            if done is not None:
                self.post(lambda d=done, r=result: d(r))

    def wait_idle(self, timeout=10):
        ev = threading.Event()
        self._queue.put((ev.set, None))
        return ev.wait(timeout)

    # ------------------------------------------------------------------ Start
    def startup(self, apply=True):
        self.on_ac, _pct = winapi.power_status()
        self.on_ac = self.on_ac is not False
        self.refresh_display()
        self.refresh_gpu(self._apply_eco_after_reboot if apply else None, first=True)
        if not apply or self.dry_run:
            return
        if self.cfg["autostart"] and not winapi.autostart_enabled():
            winapi.set_autostart(True)
        self.apply_mode()
        self.apply_charge_limit()
        self.apply_kbd()
        self.apply_kbd_power()
        if self.cfg["fn_lock"] and self.caps["fn_lock"]:
            self.set_fn_lock(True, quiet=True)
        if self.cfg["overdrive"] is not None and self.acpi.overdrive_supported():
            self.submit(lambda: self.acpi.set_overdrive(self.cfg["overdrive"]))
        self.apply_screen()
        c = self.cfg
        if c["dim"] != 100 or c["splendid"] != "Default" or c["color_temp"] != "Neutral":
            self.set_color(apply_only=True)
        if c["gamut"] != "DCIP3":
            self.set_gamut(c["gamut"])
        if self.caps["slash"]:
            self.apply_slash(with_options=True)
        if c["oled"].get("protect"):
            self.submit(lambda: None)        # Werte sind gesetzt; beim Ausschalten werden sie zurückgeholt

    # ------------------------------------------------------------------ Modi
    def mode_name(self, mid=None):
        name = self.cfg.mode_by_id(mid or self.cfg["current_mode"])["name"]
        if name in BUILTIN_MODE_NAMES:
            return _(name)
        m = CUSTOM_MODE_NAME.fullmatch(name)
        if m:
            return _("Benutzerdefiniert {n}").format(n=m.group(1))
        return name

    def mode_label(self, mid=None):
        mid = mid or self.cfg["current_mode"]
        m = self.cfg.mode_by_id(mid)
        plus = "+" if (m["limits_enabled"] or m["curves_enabled"]) and mid != "turbo" else ""
        watt = f" {m['pl1']}W" if m["limits_enabled"] else ""
        return f"{self.mode_name(mid)}{plus}{watt}"

    def set_language(self, choice):
        if choice not in i18n.CHOICES or choice == self.cfg["language"]:
            return False
        before = i18n.resolve(self.cfg["language"])
        self.cfg["language"] = choice
        if i18n.resolve(choice) != before:
            self.ask_restart_app()
        return True

    def set_mode(self, mid, osd=True):
        if mid not in self.cfg["modes"]:
            return
        self.cfg["current_mode"] = mid
        self.apply_mode()
        self.emit("mode", mid)
        if osd:
            self.osd(_("Leistungsmodus"), self.mode_label())

    def cycle_mode(self):
        order = self.cfg["mode_order"]
        cur = self.cfg["current_mode"]
        self.set_mode(order[(order.index(cur) + 1) % len(order)] if cur in order else order[0])

    def apply_mode(self, mid=None):
        m = dict(self.cfg.mode_by_id(mid or self.cfg["current_mode"]))
        if self.dry_run:
            self.emit("applied", None)
            return

        def run():
            res = {}
            if self.acpi.connected:
                res["mode"] = self.acpi.set_performance_mode(m["base"])
            res["power"] = winapi.set_power_mode(m["power_mode"])
            res["boost"] = winapi.set_cpu_boost(m["cpu_boost"])
            if self.acpi.connected and (m["curves_enabled"] or m["limits_enabled"]):
                time.sleep(0.5)          # die Firmware lädt mit dem Modus ihre eigenen Kurven/Grenzen
                if m["curves_enabled"]:
                    res["fans"] = self._write_curves(m)
                if m["limits_enabled"]:
                    res["limits"] = self._write_limits(m)
            log.info("mode %s (%s): %s", m["name"], m["base"], res)
            return res
        self.submit(run, lambda _r: self.emit("applied", None))

    def apply_limits(self):
        m = dict(self.cfg.mode)
        if m["limits_enabled"] and not self.dry_run:
            self.submit(lambda: self._write_limits(m), lambda _r: self.emit("mode_label", None))
        self.emit("mode_label", self.cfg["current_mode"])

    def apply_fans(self):
        """Kurven an (schreiben) oder aus (Firmware-Modus neu setzen lädt die Werkskurven)."""
        m = dict(self.cfg.mode)
        if self.dry_run:
            self.emit("mode_label", None)
            return
        if m["curves_enabled"]:
            self.submit(lambda: self._write_curves(m))
        else:
            self.apply_mode()
        self.emit("mode_label", self.cfg["current_mode"])

    def _write_curves(self, m):
        ok = True
        for fan in self.caps["fans"]:
            curve = A.build_curve(m["curves"][fan], FAN_MAX_RPM[fan])
            ok &= self.acpi.set_fan_curve(fan, curve) == 1
        return ok

    def _write_limits(self, m):
        a = self.acpi
        written = {}
        pl1, pl2 = int(m["pl1"]), max(int(m["pl1"]), int(m["pl2"]))
        if a.supported(A.PPT_APUA3):
            written["pl1"] = a.set(A.PPT_APUA3, pl1)
        if a.supported(A.PPT_APUA0):
            written["pl2"] = a.set(A.PPT_APUA0, pl2)
        for dev in LIMIT_DEVICES["ppt_apu_sppt"]:
            if a.supported(dev):
                written["cross"] = a.set(dev, int(m["cross"]))
                break
        if a.supported(A.PPT_GPUC0) and self.gpu_hw in ("standard", "ultimate"):
            written["dyn_boost"] = a.set(A.PPT_GPUC0, int(m["dyn_boost"]))
        if a.supported(A.PPT_TEMP9E):
            written["temp"] = a.set(A.PPT_TEMP9E, int(m["temp_limit"]))
        return written

    def factory_curves_rpm(self, mid):
        base = self.cfg.mode_by_id(mid)["base"]
        cache = getattr(self, "_factory", {})
        if base in cache:
            return cache[base]
        out = {}
        if self.acpi.connected:
            for fan in self.caps["fans"]:
                buf = self.acpi.fan_curve(fan, base)
                if buf:
                    out[fan] = A.parse_curve(buf, FAN_MAX_RPM[fan])
        cache[base] = out
        self._factory = cache
        return out

    def reset_curves(self, mid):
        factory = self.factory_curves_rpm(mid)
        if factory:
            for fan, pts in factory.items():
                self.cfg.mode_by_id(mid)["curves"][fan] = [list(p) for p in pts]
            self.cfg.save()
        else:
            self.cfg.reset_curves(mid)

    # ------------------------------------------------------------------ GPU
    def refresh_gpu(self, cb=None, first=False):
        def run():
            return self.acpi.gpu_mode() if self.acpi.connected else None

        def done(mode):
            if isinstance(mode, Exception):
                mode = None
            mux = None if mode is None else (0 if mode == "ultimate" else 1)
            if first or self._boot_mux is None:
                self._boot_mux = mux
            if mode is None and self.caps["dgpu"]:
                mode = "standard" if winapi.nvidia_present() else "eco"
            # Der MUX gilt erst nach dem Neustart: angezeigt wird der laufende Zustand, der neue als „vorgemerkt“
            if mux is not None and self._boot_mux is not None and mux != self._boot_mux:
                self.gpu_pending = mode
                mode = "ultimate" if self._boot_mux == 0 else ("standard" if mode == "ultimate" else mode)
            else:
                self.gpu_pending = None
            self.gpu_hw = mode
            self.emit("gpu", self.gpu_hw)
            if cb:
                cb()
        self.submit(run, done)

    def gpu_label(self):
        return gpu_label(self.gpu_hw)

    def gpu_block_reason(self, ui_mode):
        if not self.acpi.connected:
            return _("ASUS-Treiber (ATKACPI) nicht gefunden.")
        if ui_mode == "ultimate":
            if not self.caps["mux"]:
                return _("Dieses Modell hat keinen MUX-Schalter.")
            if not self.cfg.data.get("ultimate_enabled", True):
                return _("Ultimativ ist deaktiviert – wird auf diesem System nicht genutzt.")
        return None

    def _schedule_eco_after_reboot(self):
        self.cfg["eco_after_reboot"] = winapi.boot_id()
        self.emit("gpu", self.gpu_hw)
        self.ask_reboot(_("Eco ist vorgemerkt. Avocontrol versucht den Wechsel beim ersten Start nach dem Neustart erneut."))

    def _apply_eco_after_reboot(self):
        scheduled = self.cfg["eco_after_reboot"]
        if not scheduled or scheduled == winapi.boot_id() or self.gpu_busy:
            return
        self.cfg["eco_after_reboot"] = ""
        if self.gpu_hw != "eco":
            self._switch_gpu("eco", from_auto=True)

    def set_gpu(self, ui_mode, from_auto=False):
        why = self.gpu_block_reason(ui_mode)
        if why:
            if not from_auto:
                self.toast(why)
            self.emit("gpu", self.gpu_hw)
            return
        if not from_auto and self.cfg["eco_after_reboot"]:
            self.cfg["eco_after_reboot"] = ""
        if ui_mode == "optimized":
            self.cfg["gpu_pref"] = "optimized"
            target = self.cfg["optimized_ac_target"] if self.on_ac else "eco"
            self.emit("gpu", self.gpu_hw)
            if target != self.gpu_hw and self.gpu_hw != "ultimate":
                self._switch_gpu(target, from_auto=from_auto)
            return
        if not from_auto:
            self.cfg["gpu_pref"] = ui_mode
        if ui_mode != self.gpu_hw or self.gpu_pending:
            self._switch_gpu(ui_mode, from_auto=from_auto)
        else:
            self.emit("gpu", self.gpu_hw)

    def _switch_gpu(self, target, from_auto=False):
        if self.gpu_busy:
            self.toast(_("GPU-Umschaltung läuft bereits …"))
            return
        if self.dry_run:
            self.gpu_hw = target
            self.emit("gpu", target)
            return
        # Eco wie unter Linux nur, wenn keine Programme die RTX festhalten (Spiele, Browser mit
        # Hardwarebeschleunigung, KI-Modelle …). Windows würde ihnen die Grafikkarte sonst entziehen.
        if target == "eco" and self.gpu_hw == "standard" and not from_auto:
            def checked(apps):
                if isinstance(apps, Exception):
                    apps = []
                if apps:
                    self.ask_eco_busy(", ".join(apps), lambda: self._switch_gpu("eco"),
                                      self._schedule_eco_after_reboot)
                    self.emit("gpu", self.gpu_hw)
                else:
                    self._do_switch(target)
            self.submit(winapi.gpu_apps, checked)
            return
        if target == "eco" and from_auto:
            # nvidia-smi dauert bis zu Sekunden → im Arbeits-Thread fragen, nicht im Qt-Thread
            def auto_checked(apps):
                if apps and not isinstance(apps, Exception):
                    log.info("auto eco skipped: GPU in use")
                    return
                if not self.gpu_busy and self.gpu_hw != "eco":
                    self._do_switch("eco")
            self.submit(winapi.gpu_apps, auto_checked)
            return
        self._do_switch(target)

    def _do_switch(self, target):
        prev = self.gpu_hw
        self.gpu_busy = True
        self.emit("gpu_busy", target)

        def run():
            a = self.acpi
            if target == "ultimate":
                a.set_gpu_eco(False)
                time.sleep(0.5)
                return "reboot" if a.set_mux(False) == 1 else "failed"
            if prev == "ultimate" or self._boot_mux == 0:
                ok = a.set_mux(True) == 1
                if target == "eco":
                    a.set_gpu_eco(True)
                return "reboot" if ok else "failed"
            if self.gpu_pending == "ultimate":           # vorgemerktes Ultimativ zurücknehmen
                a.set_mux(True)
            if a.set_gpu_eco(target == "eco") < 0:
                return "failed"
            want_nvidia = target == "standard"
            deadline = time.monotonic() + GPU_SWITCH_TIMEOUT
            while time.monotonic() < deadline:
                time.sleep(0.5)
                if a.gpu_mode() == target and winapi.nvidia_present() == want_nvidia:
                    time.sleep(1.0 if want_nvidia else 0)    # Treiber fertig laden lassen
                    return "ok"
            return "ok" if a.gpu_mode() == target else "failed"

        def finish(result):
            self.gpu_busy = False
            if isinstance(result, Exception):
                result = "failed"
            log.info("gpu %s -> %s: %s", prev, target, result)

            def after():
                if result == "reboot":
                    self.ask_reboot(_("Der GPU-Modus wird nach einem Neustart umgeschaltet."))
                elif result == "failed":
                    self.toast(_("GPU-Modus konnte nicht auf {mode} gewechselt werden").format(mode=gpu_label(target)))
                elif self.cfg.mode["limits_enabled"]:
                    self.apply_mode()          # Dynamic Boost wirkt nur mit eingeschalteter dGPU
                if result == "ok":
                    self.osd(_("GPU Modus"), gpu_label(target))
            self.refresh_gpu(after)
        self.submit(run, finish)

    # ------------------------------------------------------------------ Bildschirm
    def refresh_display(self):
        name = winapi.internal_display()
        self.current_hz, self.rates = winapi.refresh_rates(name) if name else (None, [])
        return self.current_hz

    def screen_rates(self):
        rates = self.rates or [60, 120]
        return min(rates), max(rates)

    def set_screen(self, mode):
        self.cfg["screen_mode"] = mode
        self.apply_screen()

    def apply_screen(self):
        mode = self.cfg["screen_mode"]
        if len(self.rates) < 2:
            self.emit("screen", self.current_hz)
            return
        lo, hi = min(self.rates), max(self.rates)
        hz = {"auto": hi if self.on_ac else lo, "min": lo, "max": hi}.get(mode, hi)

        def run():
            name = winapi.internal_display()
            ok = winapi.set_refresh_rate(name, hz) if not self.dry_run else True
            self.refresh_display()
            return ok

        def done(ok):
            if ok is not True:
                self.toast(_("Bildschirm: {message}").format(message=f"{hz}Hz"))
            self.emit("screen", self.current_hz)
        self.submit(run, done)

    def set_color(self, dim=None, splendid=None, temp=None, apply_only=False):
        c = self.cfg
        if not apply_only:
            if dim is not None:
                c.data["dim"] = int(dim)
            if splendid is not None:
                c.data["splendid"] = splendid
            if temp is not None:
                c.data["color_temp"] = temp
            c.save()
        if self.dry_run:
            return
        ok, msg = self.display.set_color(c["dim"], c["splendid"], c["color_temp"])
        if not ok:
            self.toast(_("Darstellung: {message}").format(message=msg))
        elif self.display.limited and not winapi.gamma_unlocked():
            if not getattr(self, "_gamma_asked", False):
                self._gamma_asked = True
                self.ask_gamma_unlock()

    def unlock_gamma(self):
        def done(ok):
            if ok is True:
                self.set_color(apply_only=True)
                self.toast(_("Dimmen freigeschaltet"))
            else:
                self.toast(_("Freigabe abgebrochen"))
        self.submit(winapi.unlock_gamma, done)

    def reassert_color(self):
        if self.dry_run or (self.cfg["dim"] == 100 and self.cfg["splendid"] == "Default"
                            and self.cfg["color_temp"] == "Neutral"):
            return
        if self.display.gamma_drifted():
            self.set_color(apply_only=True)

    def set_gamut(self, gamut):
        self.cfg["gamut"] = gamut
        if self.dry_run:
            return

        def done(res):
            if isinstance(res, Exception) or not res[0]:
                self.toast(_("Farbraum: {message}").format(message=res if isinstance(res, Exception) else res[1]))
        self.submit(lambda: self.display.set_gamut(gamut), done)

    # ------------------------------------------------------------------ Slash / Tastatur
    def apply_slash(self, with_options=False):
        if not self.caps["slash"] or self.dry_run:
            return
        s = dict(self.cfg["slash"])
        brightness = s["brightness"]
        if not self.on_ac and self.cfg["automation"]["slash_off_battery"]:
            brightness = "Aus"
        wake = not getattr(self, "_slash_woken", False)
        self._slash_woken = True
        opts = {k: bool(s.get(k)) for k in ("off_on_battery", "off_on_lid", "show_on_boot", "show_on_sleep",
                                             "battery_warning")} if with_options or wake else None
        battery = self.telemetry.battery

        def done(ok):
            if ok is not True:
                self.toast(_("Slash Lighting") + ": HID")
        self.submit(lambda: self.slash.apply(s["mode"], brightness, s.get("interval", 0), wake, battery, opts), done)

    def set_slash(self, **kw):
        s = self.cfg["slash"]
        s.update(kw)
        self.cfg["slash"] = s
        option_keys = {"off_on_battery", "off_on_lid", "show_on_boot", "show_on_sleep", "battery_warning"}
        self.apply_slash(with_options=bool(option_keys & set(kw)))

    def apply_kbd(self, with_brightness=True):
        if not (self.caps["aura"] or self.caps["kbd_led"]) or self.dry_run:
            return
        k = dict(self.cfg["kbd"])
        level = k.get("brightness", "high") if with_brightness else None

        def done(ok):
            if ok is False and self.caps["aura"]:
                self.toast(_("Tastatur") + ": HID")
        self.submit(lambda: self.kbd.apply(k.get("mode"), k.get("color", "#ffffff"), level), done)

    def set_kbd(self, mode=None, color=None, brightness=None):
        k = self.cfg["kbd"]
        if mode:
            k["mode"] = mode
        if color:
            k["color"] = color
        if brightness:
            k["brightness"] = brightness
        self.cfg["kbd"] = k
        self.apply_kbd(with_brightness=bool(brightness))

    def apply_kbd_power(self):
        if not self.caps["aura"] or self.dry_run:
            return
        power = dict(self.cfg["kbd"].get("power", {}))
        self.submit(lambda: self.kbd.set_power(power))

    def set_kbd_power(self, key, active):
        k = self.cfg["kbd"]
        k.setdefault("power", {})[key] = active
        self.cfg["kbd"] = k
        self.apply_kbd_power()

    # ------------------------------------------------------------------ OLED-Pflege
    def set_panel_shift(self, enabled):
        o = self.cfg["oled"]
        o["panel_shift"] = enabled
        self.cfg["oled"] = o

    def set_oled_protect(self, enabled):
        o = self.cfg["oled"]
        o["protect"] = enabled
        if not self.dry_run:
            o["saved"] = winapi.oled_protection(enabled, dict(o.get("saved") or {}))
        self.cfg["oled"] = o

    def set_fn_lock(self, enabled, quiet=False):
        self.cfg["fn_lock"] = enabled
        if not self.caps["fn_lock"]:
            if not quiet:
                self.toast(_("Dieses Modell bietet keine FN-Lock-Schnittstelle – bitte Fn+Esc drücken"))
            self.emit("fn_lock", enabled)
            return
        if not self.dry_run:
            self.submit(lambda: self.acpi.set_fn_lock(enabled))
        self.emit("fn_lock", enabled)
        if not quiet:
            self.osd(_("FN-Lock"), _("an") if enabled else _("aus"))

    def set_boot_sound(self, enabled):
        if self.caps["boot_sound"] and not self.dry_run:
            self.submit(lambda: self.acpi.set_boot_sound(enabled))

    def boot_sound(self):
        return self.acpi.boot_sound() if self.caps["boot_sound"] else None

    # ------------------------------------------------------------------ Akku
    def set_charge_limit(self, value):
        self.cfg["charge_limit"] = max(40, min(100, int(value)))
        self._oneshot = False
        self.apply_charge_limit()

    def apply_charge_limit(self, value=None):
        v = self.cfg["charge_limit"] if value is None else value
        self.telemetry.charge_limit = self.cfg["charge_limit"]
        if self.acpi.connected and not self.dry_run:
            self.submit(lambda: self.acpi.set_charge_limit(v))

    def charge_full(self):
        """Einmalig auf 100 % laden; danach (voll oder Netzteil ab) gilt wieder die Begrenzung."""
        self._oneshot = True
        self.apply_charge_limit(100)
        self.toast(_("Einmalig auf 100% aufladen"))

    # ------------------------------------------------------------------ Autostart
    def set_autostart(self, enabled):
        self.cfg["autostart"] = bool(enabled)
        winapi.set_autostart(enabled)

    def autostart_enabled(self):
        return winapi.autostart_enabled()

    def set_igpu_floor(self, enabled):
        f = self.cfg["igpu_floor"]
        f["enabled"] = enabled
        self.cfg["igpu_floor"] = f

    # ------------------------------------------------------------------ Dienste
    def services_running(self):
        return len(winapi.asus_services_running())

    def set_services(self, start, cb=None):
        self.submit(lambda: winapi.set_asus_services(start), lambda _r: cb and cb())

    # ------------------------------------------------------------------ Strom / Standby / Takt
    def power_changed(self, on_ac):
        if on_ac == self.on_ac:
            return
        self.on_ac = on_ac
        auto = self.cfg["automation"]
        target = auto["mode_on_ac"] if on_ac else auto["mode_on_battery"]
        if target and target in self.cfg["modes"] and target != self.cfg["current_mode"]:
            self.set_mode(target)
        else:
            self.apply_mode()          # die Firmware setzt Grenzen beim Netzteilwechsel teils zurück
        if self.cfg["screen_mode"] == "auto":
            self.apply_screen()
        pref = self.cfg["gpu_pref"]
        if pref == "optimized":
            self.set_gpu("optimized", from_auto=True)
        elif auto["auto_eco_battery"] and not on_ac and self.gpu_hw == "standard":
            self.set_gpu("eco", from_auto=True)
        if auto["slash_off_battery"] and self.caps["slash"]:
            self.apply_slash()
        if self._oneshot and not on_ac:
            self._oneshot = False
            self.apply_charge_limit()
        self.emit("power", on_ac)
        self.osd(_("Stromquelle"), _("Netzteil") if on_ac else _("Akku"))

    def after_resume(self):
        log.info("resume – reapplying settings")
        self._slash_woken = False
        self.apply_mode()
        self.apply_charge_limit(100 if self._oneshot else None)
        self.apply_kbd()
        self.refresh_display()
        self.apply_screen()
        self.set_color(apply_only=True) if self.cfg["dim"] != 100 or self.cfg["splendid"] != "Default" \
            or self.cfg["color_temp"] != "Neutral" else None
        if self.caps["slash"]:
            self.apply_slash()
        self.refresh_gpu()

    def _read_telemetry(self, want_gpu_temp, light=False):
        """light: nur Netzteil und Akkustand (eine billige Kernel-Abfrage) – für die Zeit im Infobereich.
        Sensoren, WMI und nvidia-smi bleiben dann aus; nvidia-smi würde die schlafende RTX aufwecken."""
        a = self.acpi
        t = Telemetry(charge_limit=self.cfg["charge_limit"])
        if light:
            on_ac, pct = winapi.power_status()
            t.on_ac = on_ac is not False
            t.battery = pct
            return t
        if a.connected:
            t.cpu_temp = a.temperature("cpu")
            for fan in FANS:
                if fan in self.caps["fans"]:
                    setattr(t, f"{fan}_fan", a.fan_rpm(fan))
        if want_gpu_temp:
            t.gpu_temp = winapi.gpu_temperature()
        else:
            t.gpu_temp = self.telemetry.gpu_temp if self.gpu_hw in ("standard", "ultimate") else None
        on_ac, pct = winapi.power_status()
        t.on_ac = on_ac is not False
        t.battery = pct
        t.bat_watts, t.bat_status = winapi.battery_rate()
        return t

    def tick(self):
        """Sekundentakt aus dem Qt-Timer."""
        now = time.monotonic()
        gap = now - self._last_tick
        self._last_tick = now
        self._ticks += 1
        if gap > 30:                      # der Takt stand: der Laptop hat geschlafen
            self.after_resume()
        # Im Infobereich nur alle HIDDEN_POLL_S Sekunden kurz Akku/Netzteil lesen – wie G-Helper, das Sensoren
        # nur bei offenem Fenster abfragt. Netzteil-Wechsel meldet Windows ohnehin sofort (WM_POWERBROADCAST).
        light = not self.visible()
        if light and self._ticks % HIDDEN_POLL_S:
            return
        if self._tele_busy:
            return
        self._tele_busy = True
        want_gpu = not light and self.gpu_hw in ("standard", "ultimate") and now - self._gpu_temp_at >= 5 \
            and not self.gpu_busy
        if want_gpu:
            self._gpu_temp_at = now

        def done(t):
            self._tele_busy = False
            if isinstance(t, Exception):
                return
            self.telemetry = t
            self.power_changed(t.on_ac)
            if self._oneshot and t.battery is not None and t.battery >= 100:
                self._oneshot = False
                self.apply_charge_limit()
            if self._ticks % 60 == 0 and self.cfg["slash"]["mode"] == "Ladezustand":
                self.apply_slash()
            if self._ticks % 5 == 0 and not self.gpu_busy:
                self._check_gpu_external()
            self.emit("telemetry", t)
        self.submit(lambda: self._read_telemetry(want_gpu, light), done)

    def _check_gpu_external(self):
        """Andere Programme (G-Helper, Armoury Crate) können die GPU umschalten → Anzeige nachführen."""
        def run():
            return self.acpi.gpu_mode() if self.acpi.connected else None

        def done(mode):
            if isinstance(mode, Exception) or mode is None or self.gpu_busy:
                return
            shown = self.gpu_pending or self.gpu_hw
            if mode != shown and not (mode == "standard" and shown == "ultimate" and self.gpu_pending is None
                                      and self._boot_mux == 0):
                self.refresh_gpu()
        self.submit(run, done)
