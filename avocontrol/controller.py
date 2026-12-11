"""Zentrale Logik: verbindet Konfiguration, Hardware und UI (wie G-Helpers Program/Modes)."""
import copy
import json
import os
import re
import sys
import time
from pathlib import Path

from gi.repository import Gio, GLib

from . import hardware as hw
from . import oled
from . import i18n
from .config import DEFAULTS, FANS, pwm_to_rpm, rpm_to_pwm
from .display import Display
from .i18n import N_, _

EPP_SCALE = ["power", "balance_power", "balance_performance", "performance"]
POWER_MODE_EPP = {"Power Saver": 1, "Balanced": 2, "Performance": 3}
BOOST_EPP_SHIFT = {"Disabled": 0, "Enabled": 0, "Aggressive": 1, "Efficient Enabled": -1, "Efficient Aggressive": 0}

GPU_LABELS = {"eco": N_("Nur iGPU"), "standard": N_("iGPU + dGPU"), "ultimate": N_("Nur dGPU"), None: "–"}
# Names of the built-in modes as stored in config.json (stable identifiers, shown translated).
IGPU_FLOOR_MIN_HZ = 200               # ab dieser Bildrate (240-Hz-Panels) braucht die iGPU einen Mindesttakt
EPP_SETTLE_MS = 1500                  # wait for the platform-profile change to finish before re-checking EPP
BUILTIN_MODE_NAMES = (N_("Leise"), N_("Ausbalanciert"), N_("Turbo"))
CUSTOM_MODE_NAME = re.compile(r"Benutzerdefiniert (\d+)")


def gpu_label(mode):
    return _(GPU_LABELS.get(mode, "–")) if mode in GPU_LABELS else str(mode)


AUTOSTART = Path.home() / ".config/autostart/avocontrol.desktop"


class Controller:
    def __init__(self, cfg, dry_run=False):
        self.cfg = cfg
        self.dry_run = dry_run
        self.helper = hw.RootHelper(dry_run)
        self.sensors = hw.Sensors()
        self.display = Display()
        self.caps = hw.capabilities()
        print(f"[hw] {hw.model_title()} · CPU {self.caps['cpu_vendor'] or '?'} · fans {self.caps['fans'] or '–'}"
              f" · dGPU {'yes' if self.caps['dgpu'] else 'no'} · RGB {'yes' if self.caps['aura'] else 'no'}")
        self.listeners = []
        self.gpu_hw = None              # tatsächlicher GPU-Modus
        self.cardwire = os.environ.get("AVOCONTROL_GPU_BACKEND") == "cardwire"
        self.cardwire_power = None
        # NVIDIA-Treiber per Kernel-Parameter gesperrt (oder NVIDIA-Karte da, aber Treiber fehlt)
        # → nur Eco ist sicher. AMD-dGPU oder Eco-Modus (Karte vom Bus) sind davon nicht betroffen.
        self.nvidia_ok = not hw.nvidia_blacklisted() and (not self.caps["nvidia"] or hw.nvidia_driver_loaded())
        self.gpu_busy = False
        self._gpu_token = None
        self.gpu_pending = None          # Modus, der beim Abmelden fertig geschaltet wird
        self.on_ac = True
        self.telemetry = self.sensors.read()
        self.toast = lambda msg: print("[toast]", msg)
        self.osd = lambda title, body="": None
        self.ask_reboot = lambda msg: None
        self.ask_logout = lambda msg: None
        self.ask_eco_busy = lambda names, retry, schedule: None
        self.ask_restart_app = lambda: None
        self._upower = None
        self._igpu_state = None          # zuletzt an den Helfer gegebener iGPU-Mindesttakt: boost | restore
        self._monitors_debounce = None

    # ------------------------------------------------------------- Ereignisse
    def connect(self, fn):
        self.listeners.append(fn)

    def emit(self, event, data=None):
        for fn in list(self.listeners):
            fn(event, data)

    def _report(self, results, what):
        errs = [f"{r.get('op')}: {r.get('msg')}" for r in results if not r.get("ok")]
        if errs:
            self.toast(f"{what}: " + "; ".join(errs[:3]))
        return not errs

    # ------------------------------------------------------------------ Start
    def startup(self, apply=True):
        if apply and not self.dry_run:
            self._oled_startup()
        t = self.sensors.read()
        self.telemetry, self.on_ac = t, t.on_ac
        self._capture_factory()
        self._watch_power()
        self.refresh_gpu(self._apply_eco_after_reboot if apply and not self.dry_run else None)
        if not apply:
            return
        # Ältere Versionen starteten erst 3 s nach dem Anmelden (X-GNOME-Autostart-Delay)
        if self.cfg["autostart"] and (not self.autostart_enabled()
                                      or "Autostart-Delay" in AUTOSTART.read_text(errors="replace")):
            self.set_autostart(True)
        if self.helper.installed or self.dry_run:
            self._restore_user_mode()
            self.apply_mode()
            self._adopt_kbd_brightness()
            self.apply_kbd()
            GLib.timeout_add_seconds(8, hw.once(self._apply_kbd_keep_current))
            if self.cfg["fn_lock"] and self.caps["fn_lock"]:
                self.set_fn_lock(True, quiet=True)
        else:
            self.toast(_("Helfer nicht installiert – bitte install.sh ausführen (Modus wird nicht automatisch gesetzt)"))
        self.apply_screen()
        c = self.cfg
        if c["dim"] != 100 or c["splendid"] != "Default" or c["color_temp"] != "Neutral":
            self.set_color(apply_only=True)
        if c["gamut"] == "sRGB":
            self.set_gamut("sRGB")
        if hw.slash_supported():
            self.apply_slash()

    # ------------------------------------------------------------------ Modi
    def mode_name(self, mid=None):
        """Display name of a mode: built-in and numbered custom modes are translated,
        names the user typed are shown unchanged."""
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
        """auto | de | en – saved immediately; texts change after restarting the app."""
        if choice not in i18n.CHOICES or choice == self.cfg["language"]:
            return False
        before = i18n.resolve(self.cfg["language"])
        self.cfg["language"] = choice
        if i18n.resolve(choice) != before:
            self.ask_restart_app()
        return True

    def set_mode(self, mid, osd=True, source="user"):
        """source: user (Oberfläche, Tray, Avocontrol-Taste) | auto (Netzteil-Automatik) | extern (…).
        Nur eine Wahl des Nutzers wird als Startmodus gemerkt."""
        if mid not in self.cfg["modes"]:
            return
        if mid != self.cfg["current_mode"] or source == "user":
            print(f"[mode] {source}: {self.cfg['current_mode']} → {mid}", flush=True)
        if source == "user":
            self.cfg["user_mode"] = mid
        self.cfg["current_mode"] = mid
        self.apply_mode()
        self.emit("mode", mid)
        if osd:
            self.osd(_("Leistungsmodus"), self.mode_label())

    def _sync_external_profile(self):
        """tuned (Fedoras Energiemodus / tuned-adm) und asusd (Netzteilwechsel) setzen das
        Energieprofil an G-Helper vorbei. Die Firmware setzt dabei die Lüfterkurven zurück, und
        G-Helper zeigt einen anderen Modus an, als wirklich aktiv ist. Ein fremder Wechsel wird
        deshalb übernommen: passender G-Helper-Modus samt Grenzen, EPP und Lüfterkurven.
        Die GPU wird dabei nie angefasst."""
        prof = hw.platform_profile()
        if self.dry_run or prof not in ("quiet", "balanced", "performance"):
            return
        now = time.monotonic()
        modes = self.cfg["modes"]
        if prof == modes[self.cfg["current_mode"]]["base"]:
            self._ext_profile = None
            return
        if now - getattr(self, "_mode_applied_at", 0) < 5:
            return                          # eigener Wechsel wird gerade geschrieben
        if getattr(self, "_ext_profile", None) != prof:
            self._ext_profile, self._ext_since = prof, now
            return                          # erst reagieren, wenn der Wert 2 s stabil ist
        if now - self._ext_since < 2:
            return
        self._ext_profile = None
        order = [m for m in self.cfg["mode_order"] if m in modes] + list(modes)
        mid = next((m for m in order if modes[m]["base"] == prof), None)
        if mid:
            self.set_mode(mid, source=f"extern ({prof})")
        else:
            self.apply_mode()

    def _restore_user_mode(self):
        """Beim Start gilt der zuletzt in Avocontrol gewählte Modus (bzw. die Netzteil-Automatik).
        Fremde Wechsel – Fn+F5 schaltet das Profil im Kernel weiter, tuned, Firmware – werden während
        der Sitzung übernommen, aber nicht über einen Neustart hinweg: sonst startet ein einmaliger
        Wechsel auf „performance“ danach jedes Mal im Turbo."""
        modes = self.cfg["modes"]
        auto = self.cfg["automation"]
        target = auto["mode_on_ac"] if self.on_ac else auto["mode_on_battery"]
        if target not in modes:
            target = self.cfg["user_mode"]
        if target in modes and target != self.cfg["current_mode"]:
            print(f"[mode] start: {self.cfg['current_mode']} → {target} (last chosen)", flush=True)
            self.cfg["current_mode"] = target

    def cycle_mode(self):
        order = self.cfg["mode_order"]
        cur = self.cfg["current_mode"]
        nxt = order[(order.index(cur) + 1) % len(order)] if cur in order else order[0]
        self.set_mode(nxt)

    def _epp_for(self, m):
        idx = POWER_MODE_EPP.get(m["power_mode"], 2) + BOOST_EPP_SHIFT.get(m["cpu_boost"], 0)
        return EPP_SCALE[max(0, min(3, idx))]

    def _limit_ops(self, m):
        ops = []
        if not m["limits_enabled"]:
            default = self.cfg["tcc_default"]
            if self.caps["tcc"] and default is not None:
                ops.append({"op": "temp_limit", "value": self._tjmax() - default})
            return ops
        arm = self.caps["armoury"]

        def armoury(name, value):
            # Jedes Modell hat eigene Grenzen (z. B. 35 W Zenbook vs. 140 W Strix) → in den Bereich klemmen
            info = arm[name]
            if info.get("min") is not None:
                value = max(info["min"], value)
            if info.get("max") is not None:
                value = min(info["max"], value)
            ops.append({"op": "armoury", "name": name, "value": value})
        if "ppt_pl1_spl" in arm:
            armoury("ppt_pl1_spl", m["pl1"])
        if "ppt_pl2_sppt" in arm:
            armoury("ppt_pl2_sppt", m["pl2"])
        # "Cross Loading Processor Power" = ASUS-Attribut 0x001200B0 (Kernel: ppt_apu_sppt).
        # Auf Kerneln ohne dieses Attribut wird der Wert nur gespeichert.
        if "ppt_apu_sppt" in arm:
            armoury("ppt_apu_sppt", m["cross"])
        # Nur bei sicher laufender dGPU – nicht bei Eco und nicht bei unbekanntem Zustand.
        if "nv_dynamic_boost" in arm and self.gpu_hw in ("standard", "ultimate"):
            armoury("nv_dynamic_boost", m["dyn_boost"])
        if self.caps["rapl"]:
            ops.append({"op": "rapl", "pl1": m["pl1"], "pl2": m["pl2"]})
        if self.caps["tcc"]:
            ops.append({"op": "temp_limit", "value": m["temp_limit"]})
        return ops

    def _fan_ops(self, m):
        if not self.caps["fan_curves"]:
            return []
        ops = []
        for fan in self.caps["fans"]:            # nur Lüfter, die das Modell wirklich hat
            if m["curves_enabled"]:
                pts = [[t, rpm_to_pwm(fan, r)] for t, r in m["curves"][fan]]
                ops.append({"op": "fan_curve", "fan": fan, "points": pts, "enable": True})
            else:
                ops.append({"op": "fan_curve", "fan": fan, "enable": False})
        return ops

    def apply_mode(self, mid=None):
        mid = mid or self.cfg["current_mode"]
        m = self.cfg.mode_by_id(mid)
        if self.cfg["tcc_default"] is None:
            off = hw.tcc_offset()
            if off is not None:
                self.cfg["tcc_default"] = off
        ops = [{"op": "platform_profile", "value": m["base"]}]
        if self.caps["epp"]:              # z. B. amd-pstate im passive-Modus hat kein EPP
            ops.append({"op": "epp", "value": self._epp_for(m)})
        if self.caps["boost"]:
            ops.append({"op": "cpu_boost", "enabled": m["cpu_boost"] != "Disabled"})
        ops += self._limit_ops(m) + self._fan_ops(m)
        self._mode_applied_at = time.monotonic()

        def done(res):
            self._report(res, _("Leistungsmodus"))
            if not m["curves_enabled"]:
                self._capture_factory()
            self.emit("applied", mid)
            if self.caps["epp"] and not self.dry_run:
                GLib.timeout_add(EPP_SETTLE_MS, self._reassert_epp, mid)
        self.helper.submit(ops, done)

    def _reassert_epp(self, mid):
        """Changing the platform profile makes the kernel (e.g. Intel's SoC power slider) reset the EPP
        shortly afterwards – usually to "performance". Write the mode's EPP once more after the change
        has settled, but only if it actually differs and the mode is still the current one."""
        if mid == self.cfg["current_mode"]:
            want = self._epp_for(self.cfg.mode_by_id(mid))
            if hw.epp() != want:
                self.helper.submit([{"op": "epp", "value": want}], lambda r: self._report(r, _("Leistungsmodus")))
        return False

    def apply_limits(self):
        m = self.cfg.mode
        self.helper.submit(self._limit_ops(m), lambda r: self._report(r, _("Leistungsgrenzen")))
        self.emit("mode_label", self.cfg["current_mode"])

    def apply_fans(self):
        m = self.cfg.mode
        self.helper.submit(self._fan_ops(m), lambda r: (self._report(r, _("Lüfterkurve")), self._capture_factory()))
        self.emit("mode_label", self.cfg["current_mode"])

    @staticmethod
    def _tjmax():
        cc = hw.find_hwmon("coretemp")
        if cc:
            for lab in cc.glob("temp*_label"):
                if (hw.read(lab) or "").startswith("Package"):
                    v = hw.read_int(str(lab).replace("_label", "_crit"))
                    if v:
                        return v // 1000
        return 100

    # -- Werkskurven
    def _capture_factory(self):
        got = self.sensors.read_curves_pwm()
        if not got:
            return
        curves, custom = got
        prof = hw.platform_profile()
        if custom or not curves or not prof:
            return
        fac = self.cfg["factory"]
        fac[prof] = curves
        self.cfg["factory"] = fac

    def factory_curves_rpm(self, mid):
        m = self.cfg.mode_by_id(mid)
        fac = self.cfg["factory"].get(m["base"])
        if fac:
            return {fan: [[t, pwm_to_rpm(fan, p)] for t, p in fac[fan]] for fan in fac}
        dm = DEFAULTS["modes"].get(mid) or DEFAULTS["modes"]["balanced"]
        return copy.deepcopy(dm["curves"])

    def reset_curves(self, mid):
        m = self.cfg.mode_by_id(mid)
        fac = self.factory_curves_rpm(mid)
        for fan in FANS:
            if fan in fac:
                pts = sorted(fac[fan])
                # streng steigende Temperaturen sicherstellen (Firmware-Kurven beginnen oft bei 0 °C)
                for i in range(1, 8):
                    if pts[i][0] <= pts[i - 1][0]:
                        pts[i][0] = pts[i - 1][0] + 1
                    pts[i][1] = max(pts[i][1], pts[i - 1][1])
                m["curves"][fan] = pts
        self.cfg.save()

    # ------------------------------------------------------------------- GPU
    def refresh_gpu(self, cb=None):
        def done(res):
            mode, pending, power = (None, None, None) if isinstance(res, Exception) else res
            self.gpu_hw = mode
            self.cardwire_power = power
            self.gpu_pending = pending if pending and pending != mode else None
            self.emit("gpu", self.gpu_hw)
            self.sync_igpu_floor()
            if cb:
                cb()
        if self.cardwire:
            def cardwire_state():
                mode = hw.cardwire_mode()
                return mode, None, hw.cardwire_power_state() if mode == "eco" else None
            hw.run_async(cardwire_state, done)
        else:
            hw.run_async(lambda: (hw.gpu_mode(), hw.gpu_pending_mode(), None), done)

    def gpu_label(self):
        if self.cardwire and self.gpu_hw == "eco":
            state = self.cardwire_power or _("unbekannt")
            return _("RTX-Zugriff gesperrt · {state}").format(state=state)
        return gpu_label(self.gpu_hw)

    def gpu_block_reason(self, ui_mode):
        """→ None, wenn der Modus wählbar ist, sonst ein Hinweistext (wird live geprüft)."""
        if ui_mode == "ultimate":
            if self.cardwire:
                return _("Für Ultimativ zuerst zum Firmware-Backend wechseln.")
            if not hw.armoury_attr("gpu_mux_mode"):
                return _("Dieses Modell hat keinen MUX-Schalter.")
            if not self.cfg.data.get("ultimate_enabled", False):
                return _("Ultimativ ist deaktiviert – wird auf diesem System nicht genutzt.")
        if ui_mode in ("eco", "optimized"):
            return None                  # Eco geht immer: sofort oder (falls der Desktop die Karte hält) beim Abmelden
        if hw.nvidia_blacklisted():
            return _("NVIDIA-Treiber ist per Kernel-Parameter (module_blacklist) gesperrt – nur Eco ist möglich.")
        if self.caps.get("nvidia") and not hw.nvidia_driver_loaded() and ui_mode != "standard":
            return _("NVIDIA-Treiber ist nicht geladen.")
        return None

    def _schedule_eco_after_reboot(self):
        boot = hw.read("/proc/sys/kernel/random/boot_id")
        if not boot:
            self.toast(_("Eco konnte nicht für den Neustart vorgemerkt werden."))
            return
        self.cfg["eco_after_reboot"] = boot
        self.emit("gpu", self.gpu_hw)
        self.ask_reboot(_("Eco ist vorgemerkt. Avocontrol versucht den Wechsel beim ersten Start nach dem Neustart erneut."))

    def _apply_eco_after_reboot(self):
        scheduled = self.cfg["eco_after_reboot"]
        boot = hw.read("/proc/sys/kernel/random/boot_id")
        if (not scheduled or not boot or scheduled == boot or self.cardwire
                or not self.helper.installed or self.gpu_busy):
            return
        self.cfg["eco_after_reboot"] = ""
        if self.gpu_hw != "eco":
            self._switch_gpu_live("eco")

    def set_gpu(self, ui_mode, from_auto=False):
        why = self.gpu_block_reason(ui_mode)
        if why:
            if from_auto:
                print("[gpu] automatic switch skipped:", why)
            else:
                self.toast(why)
            self.emit("gpu", self.gpu_hw)
            return
        if not from_auto and self.cfg["eco_after_reboot"]:
            self.cfg["eco_after_reboot"] = ""
        if ui_mode == "optimized":
            self.cfg["gpu_pref"] = "optimized"
            target = self.cfg["optimized_ac_target"] if self.on_ac else "eco"
            self.emit("gpu", self.gpu_hw)
            if target != self.gpu_hw:
                self._switch_gpu(target, from_auto=from_auto)
            return
        if not from_auto:
            self.cfg["gpu_pref"] = ui_mode
        if ui_mode != self.gpu_hw:
            self._switch_gpu(ui_mode, from_auto=from_auto)
        else:
            self.emit("gpu", self.gpu_hw)

    def _switch_gpu(self, target, from_auto=False, force_supergfx=False):
        if self.gpu_busy:
            self.toast(_("GPU-Umschaltung läuft bereits …"))
            return
        if self.cardwire and target in ("eco", "standard") and not self.dry_run:
            self._switch_gpu_live(target, from_auto)
            return
        # Eco <-> Standard immer direkt über den Root-Helfer (ohne Abmelden, ohne supergfxd).
        # Nur Ultimativ (MUX) läuft über supergfxctl und braucht einen Neustart.
        if self.caps.get("nvidia") and not force_supergfx and not self.dry_run \
                and target in ("eco", "standard") and self.gpu_hw != "ultimate":
            if target == "eco":
                self._eco_now(from_auto)
            else:
                self._standard_now()
            return
        if self.dry_run:
            self.toast(_("[dry-run] GPU → {target}").format(target=target))
            return
        self.gpu_busy = True
        self.emit("gpu_busy", target)
        # Watchdog: Die Arbeit läuft in einem Thread/Root-Helfer. Hängt sie (z. B. im Kernel),
        # gibt das GUI nach Ablauf frei und meldet den Fehler; ein spätes Ergebnis wird verworfen.
        token = object()
        self._gpu_token = token

        def finish():
            if self._gpu_token is not token:
                return False             # schon per Timeout beendet → spätes Ergebnis ignorieren
            self._gpu_token = None
            GLib.source_remove(watchdog)
            self.gpu_busy = False
            return True

        def on_timeout():
            if self._gpu_token is token:
                self._gpu_token = None
                self.gpu_busy = False
                self.toast(_("GPU-Umschaltung auf „{target}“ hat nach {seconds} s nicht reagiert und wurde abgebrochen.")
                           .format(target=gpu_label(target), seconds=hw.GPU_SWITCH_TIMEOUT))
                self.refresh_gpu()
            return False

        watchdog = GLib.timeout_add_seconds(hw.GPU_SWITCH_TIMEOUT + 5, on_timeout)

        if not hw.nvidia_driver_loaded():
            # Ohne NVIDIA-Treiber: Eco direkt über asus-armoury dgpu_disable (nur bei MUX = Hybrid)
            mux = hw.armoury_attr("gpu_mux_mode")
            if target != "eco" or (mux and mux["current"] == 0):
                finish()
                self.toast(_("Ohne NVIDIA-Treiber ist nur Eco möglich (MUX muss auf Hybrid stehen)."))
                self.refresh_gpu()
                return

            def done_eco(res):
                if not finish():
                    return
                if self._report(res, _("GPU")):
                    def check():
                        if self.gpu_hw != "eco":
                            self.toast(_("GPU: dgpu_disable wurde nicht übernommen – dGPU ist noch aktiv."))
                    self.refresh_gpu(check)
                else:
                    self.refresh_gpu()
            self.helper.submit([{"op": "armoury", "name": "dgpu_disable", "value": 1}], done_eco)
            return

        def done(res):
            if not finish():
                return
            if isinstance(res, Exception):
                self.toast(_("GPU-Umschaltung fehlgeschlagen: {error}").format(error=res))
            else:
                ok, msg, reboot, logout = res
                if not ok:
                    self.toast(_("GPU: {message}").format(message=msg))
                elif logout:
                    # supergfxd schaltet, sobald die Desktop-Sitzung die dGPU freigibt
                    self.gpu_pending = target
                    self.ask_logout(_("GPU Modus „{mode}“ ist vorgemerkt. Er wird beim Abmelden aktiv, weil der "
                                      "Desktop die NVIDIA-Karte gerade benutzt.").format(mode=gpu_label(target)))
                elif reboot or target == "ultimate" or self.gpu_hw == "ultimate":
                    self.ask_reboot(_("Für den GPU-Modus „{mode}“ ist ein Neustart erforderlich.")
                                    .format(mode=gpu_label(target)))
                elif msg:
                    self.osd(_("GPU Modus"), gpu_label(target))
            self.refresh_gpu()
        hw.run_async(hw.set_gpu_mode, done, target)

    # -- Eco sofort (wie unter Windows) ------------------------------------
    def _eco_now(self, from_auto=False):
        self._switch_gpu_live("eco", from_auto)

    def _standard_now(self):
        self._switch_gpu_live("standard")

    def _switch_gpu_live(self, target, from_auto=False):
        self.gpu_busy = True
        self.emit("gpu_busy", target)

        def done(res):
            r = res[0] if res else {}
            msg = r.get("msg", "")
            if msg.startswith("BUSY:"):
                try:
                    names = ", ".join(json.loads(msg[5:]))
                except ValueError:
                    names = msg[5:]
                if from_auto:
                    print("[gpu] Eco not possible – the dGPU is still used by:", names)
                ok = False
            else:
                ok = bool(res) and self._report(res, _("GPU"))

            def check():
                self.gpu_busy = False
                if ok and self.gpu_hw == target:
                    self.osd(_("GPU Modus"), self.gpu_label())
                elif ok:
                    self.toast(_("GPU-Wechsel durch Hardwarestatus noch nicht bestätigt."))
                self.emit("gpu", self.gpu_hw)
                if msg.startswith("BUSY:") and not from_auto:
                    self.ask_eco_busy(names, lambda: self.set_gpu("eco"), self._schedule_eco_after_reboot)
            self.refresh_gpu(check)

        op = {"op": "gpu_cardwire", "mode": target} if self.cardwire else {"op": "gpu_" + target}
        self.helper.submit([op], done)

    # ------------------------------------------------------------ Bildschirm
    def set_screen(self, mode):
        self.cfg["screen_mode"] = mode
        self.apply_screen()

    def screen_rates(self):
        rates = self.display.available_rates() or [60, 120]
        return min(rates), max(rates)

    def apply_screen(self):
        mode = self.cfg["screen_mode"]
        rates = self.display.available_rates()
        if len(rates) < 2:                 # nur eine Rate oder nicht ermittelbar → nichts umschalten
            cur = self.display.get_refresh()
            self.emit("screen", cur)
            self.sync_igpu_floor(cur)
            return
        lo, hi = min(rates), max(rates)
        # auto: Netzteil = höchste Rate des Panels (144/165/240 …), Akku = niedrigste
        hz = {"auto": hi if self.on_ac else lo, "min": lo, "max": hi}.get(mode, hi)
        cur = self.display.get_refresh()
        if cur != hz:
            ok, msg = self.display.set_refresh(hz)
            if not ok:
                self.toast(_("Bildschirm: {message}").format(message=msg))
        self.emit("screen", hz)
        self.sync_igpu_floor(hz if cur == hz else None)   # nach einem Wechsel meldet MonitorsChanged erneut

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
        ok, msg = self.display.set_color(c["dim"], c["splendid"], c["color_temp"])
        if not ok:
            self.toast(_("Darstellung: {message}").format(message=msg))

    def reassert_color(self):
        if self.display.gamma_drifted():
            self.set_color(apply_only=True)

    def set_gamut(self, gamut):
        self.cfg["gamut"] = gamut

        def done(res):
            if isinstance(res, Exception):
                self.toast(_("Farbraum: {message}").format(message=res))
            elif not res[0]:
                self.toast(_("Farbraum: {message}").format(message=res[1]))
        hw.run_async(self.display.set_gamut, done, gamut)

    # ----------------------------------------------------- Slash / Tastatur
    def apply_slash(self, with_options=False):
        """AniMatrixControl.SetSlash(): Modus/Helligkeit per HID über den Root-Helfer."""
        if not hw.slash_supported():
            return
        s = self.cfg["slash"]
        brightness, mode = s["brightness"], s["mode"]
        if not self.on_ac and self.cfg["automation"]["slash_off_battery"]:
            brightness = "Aus"
        wake = not getattr(self, "_slash_woken", False)
        self._slash_woken = True
        op = hw.slash_op(brightness, mode, s, wake=wake, battery=self.telemetry.battery,
                         with_options=with_options or wake)
        self.helper.submit([op], lambda r: self._report(r, _("Slash Lighting")))

    def set_slash(self, **kw):
        s = self.cfg["slash"]
        s.update(kw)
        self.cfg["slash"] = s
        option_keys = {"off_on_battery", "off_on_lid", "show_on_boot", "show_on_sleep", "battery_warning"}
        self.apply_slash(with_options=bool(option_keys & set(kw)))

    # Aura.cs: Statisch = AuraStatic 0, Atmend = AuraBreathe 1, Farbzyklus = AuraColorCycle 2, Stroboskop = AuraStrobe 10
    AURA_MODE = {"Statisch": 0, "Atmend": 1, "Farbzyklus": 2, "Stroboskop": 10}
    KBD_LEVEL = {"off": 0, "low": 1, "med": 2, "high": 3}

    def apply_kbd(self, with_brightness=True):
        """Tastaturfarbe, -modus und -helligkeit setzen (beim Start, nach Standby, bei Änderung)."""
        if not (self.caps["aura"] or self.caps["kbd_led"]):
            return                       # Modell ohne Tastaturbeleuchtung
        k = self.cfg["kbd"]
        c = str(k.get("color", "#ffffff")).lstrip("#")
        if not re.fullmatch(r"[0-9a-fA-F]{6}", c):
            c = "ffffff"
        op = {"op": "aura", "mode": self.AURA_MODE.get(k.get("mode"), 0),
              "r": int(c[0:2], 16), "g": int(c[2:4], 16), "b": int(c[4:6], 16), "speed": 0xEB}
        if with_brightness:
            op["brightness"] = self.KBD_LEVEL.get(k.get("brightness", "high"), 3)
            self._kbd_restoring = 4      # ~4 s Telemetrie-Ticks ignorieren
            self._kbd_seen = op["brightness"]
        self.helper.submit([op], lambda r: self._report(r, _("Tastatur")))

    def _adopt_kbd_brightness(self):
        """Eine schon eingeschaltete Beleuchtung (z. B. am Anmeldebildschirm per Fn-Taste) übernehmen, statt sie
        beim Start mit dem gespeicherten Wert zu überschreiben. Ist sie aus, gilt wie bisher der gespeicherte Wert."""
        lvl = hw.read_int(self.KBD_LED)
        name = self.LEVEL_NAME.get(lvl) if lvl else None
        k = self.cfg["kbd"]
        if name and k.get("brightness") != name:
            print(f"[kbd] start: keeping current brightness {name} instead of {k.get('brightness')}", flush=True)
            k["brightness"] = name
            self.cfg["kbd"] = k

    def _apply_kbd_keep_current(self):
        self._adopt_kbd_brightness()
        self.apply_kbd()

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

    # ------------------------------------------------------------- OLED-Pflege
    def _oled_startup(self):
        """Reste der alten Pixel-Shift-Funktion aufräumen und den gewählten Zustand des neuen
        Pixel Shift (nur obere Leiste) herstellen. Standard: aus – eingeschaltet wird nur auf Wunsch."""
        o = self.cfg["oled"]
        if "pixel_shift" in o:
            o.pop("pixel_shift")
            self.cfg["oled"] = o
        oled.remove_legacy_pixel_shift()
        if o.get("panel_shift") and oled.is_gnome() and oled.panel_shift_state() == "inactive":
            oled.set_panel_shift(True)

    def set_panel_shift(self, enabled):
        o = self.cfg["oled"]
        o["panel_shift"] = enabled
        self.cfg["oled"] = o
        ok, msg = oled.set_panel_shift(enabled)
        if not ok:
            self.toast(msg)
        elif enabled and oled.panel_shift_state() == "unknown":
            self.toast(_("Pixel Shift ist nach dem nächsten Ab- und Anmelden aktiv"))

    def set_oled_protect(self, enabled):
        o = self.cfg["oled"]
        o["protect"] = enabled
        o["saved"] = oled.set_protection(enabled, dict(o.get("saved") or {}))
        self.cfg["oled"] = o

    def set_fn_lock(self, enabled, quiet=False):
        self.cfg["fn_lock"] = enabled
        if not self.caps["fn_lock"]:
            if not quiet:
                self.toast(_("Dieser Kernel bietet keine FN-Lock-Schnittstelle – bitte Fn+Esc drücken"))
            self.emit("fn_lock", enabled)
            return
        self.helper.submit([{"op": "fn_lock", "enabled": enabled}],
                           lambda r: self._report(r, _("FN-Lock")))
        self.emit("fn_lock", enabled)
        if not quiet:
            self.osd(_("FN-Lock"), _("an") if enabled else _("aus"))

    # ----------------------------------------------------------------- Akku
    def set_charge_limit(self, value):
        value = int(value)

        def after_asusctl(res):
            self.helper.submit([{"op": "charge_limit", "value": value}],
                               lambda r: self._report(r, _("Ladebegrenzung")))
        if self.caps["asusctl"] and not self.dry_run:
            hw.run_async(hw.charge_limit_asusctl, after_asusctl, value)
        else:
            after_asusctl(None)

    def charge_full(self):
        def done(res):
            ok, msg = (False, str(res)) if isinstance(res, Exception) else res
            self.toast(_("Einmalig auf 100% aufladen") if ok else _("Akku: {message}").format(message=msg))
        hw.run_async(hw.charge_oneshot, done)

    def set_autostart(self, enabled):
        self.cfg["autostart"] = enabled
        if enabled:
            AUTOSTART.parent.mkdir(parents=True, exist_ok=True)
            AUTOSTART.write_text(
                "[Desktop Entry]\nType=Application\nName=Avocontrol\nExec=avocontrol --hidden\n"
                "Icon=io.github.breitmann177.Avocontrol\nX-GNOME-Autostart-enabled=true\n"
                "NoDisplay=false\nTerminal=false\n")
        elif AUTOSTART.exists():
            AUTOSTART.unlink()

    def autostart_enabled(self):
        return AUTOSTART.exists()

    # --------------------------------------------------- Stromquelle (UPower)
    def _watch_sleep(self):
        """Nach dem Aufwachen Tastatur, Slash und Modus erneut setzen (Firmware setzt sie teils zurück)."""
        try:
            bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
            bus.signal_subscribe("org.freedesktop.login1", "org.freedesktop.login1.Manager",
                                 "PrepareForSleep", "/org/freedesktop/login1", None,
                                 Gio.DBusSignalFlags.NONE, self._on_sleep)
        except GLib.Error as e:
            print(f"[sleep] logind not available: {e.message}")

    def _on_sleep(self, conn, sender, path, iface, signal, params):
        going_to_sleep = params.unpack()[0]
        if not going_to_sleep:
            GLib.timeout_add_seconds(2, self._after_resume)

    def _after_resume(self):
        self.sync_igpu_floor(force=True)   # GuC/SLPC kann den Mindesttakt beim Aufwachen zurücksetzen
        self.apply_mode()
        self.apply_kbd()
        GLib.timeout_add_seconds(6, hw.once(self.apply_kbd))
        self._slash_woken = False
        self.apply_slash()
        return False

    def _watch_monitors(self):
        """Bildrate, die außerhalb von Avocontrol geändert wird (GNOME-Einstellungen): Mutter meldet
        MonitorsChanged – nur dieses Signal, kein Abfragen."""
        try:
            bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
            bus.signal_subscribe(None, "org.gnome.Mutter.DisplayConfig", "MonitorsChanged",
                                 "/org/gnome/Mutter/DisplayConfig", None, Gio.DBusSignalFlags.NONE,
                                 self._on_monitors_changed)
        except GLib.Error as e:
            print(f"[display] MonitorsChanged not available: {e.message}")

    def _on_monitors_changed(self, *_args):
        if self._monitors_debounce:
            GLib.source_remove(self._monitors_debounce)

        def fire():
            self._monitors_debounce = None
            self.sync_igpu_floor()
            return False
        self._monitors_debounce = GLib.timeout_add(800, fire)

    # ------------------------------------------------------- iGPU-Mindesttakt
    def igpu_floor_wanted(self, hz=None):
        """Mindesttakt bei hoher Bildrate (240 Hz) des eingebauten Bildschirms in Eco und Standard –
        dort steuert die Intel-GPU den Bildschirm. Ultimativ (MUX auf dGPU): der Helfer findet dann
        keine Intel-Karte am eDP und ändert nichts."""
        f = self.cfg["igpu_floor"]
        if not f["enabled"] or self.gpu_hw not in ("eco", "standard"):
            return False
        if hz is None:
            hz = self.display.get_refresh()
        return bool(hz) and hz >= IGPU_FLOOR_MIN_HZ

    def sync_igpu_floor(self, hz=None, force=False):
        """Ereignisgesteuert (Start, GPU-Wechsel, Bildrate, Aufwachen, Schalter): Helfer nur aufrufen,
        wenn sich der Sollzustand ändert. Abschalten stellt den ursprünglichen Mindesttakt wieder her."""
        if self.dry_run or not self.helper.installed:
            return
        want = "boost" if self.igpu_floor_wanted(hz) else "restore"
        if want == self._igpu_state and not force:
            return
        self._igpu_state = want
        op = {"op": "igpu_min_freq", "action": want}
        if want == "boost":
            op["value"] = int(self.cfg["igpu_floor"]["mhz"])

        def done(res):
            if not self._report(res, _("iGPU-Mindesttakt")):
                self._igpu_state = None      # beim nächsten Ereignis erneut versuchen
            else:
                print(f"[igpu] {want}: {res[0].get('msg') if res else ''}")
        self.helper.submit([op], done)

    def set_igpu_floor(self, enabled):
        self.cfg["igpu_floor"]["enabled"] = bool(enabled)
        self.cfg.save()
        self.sync_igpu_floor()

    def _watch_power(self):
        self._watch_sleep()
        self._watch_monitors()
        try:
            self._upower = Gio.DBusProxy.new_for_bus_sync(
                Gio.BusType.SYSTEM, Gio.DBusProxyFlags.NONE, None,
                "org.freedesktop.UPower", "/org/freedesktop/UPower", "org.freedesktop.UPower", None)
            ob = self._upower.get_cached_property("OnBattery")
            if ob is not None:
                self.on_ac = not ob.unpack()
            self._upower.connect("g-properties-changed", self._on_upower)
        except GLib.Error as e:
            print(f"[power] UPower not available ({e.message}) – polling sysfs")
            self._upower = None

    def _on_upower(self, proxy, changed, _inv):
        changed = changed.unpack()
        if "OnBattery" in changed:
            self.power_changed(not changed["OnBattery"])

    def poll_power(self, on_ac):
        """Fallback, falls UPower fehlt: aus der Telemetrie aufgerufen."""
        if self._upower is None and on_ac != self.on_ac:
            self.power_changed(on_ac)

    def power_changed(self, on_ac):
        if on_ac == self.on_ac:
            return
        self.on_ac = on_ac
        auto = self.cfg["automation"]
        target = auto["mode_on_ac"] if on_ac else auto["mode_on_battery"]
        if target and target in self.cfg["modes"] and target != self.cfg["current_mode"]:
            self.set_mode(target, source="auto")
        else:
            self.apply_mode()  # Firmware setzt Grenzen beim Netzteilwechsel teils zurück
        if self.cfg["screen_mode"] == "auto":
            self.apply_screen()
        pref = self.cfg["gpu_pref"]
        if pref == "optimized":
            self.set_gpu("optimized")
        elif auto["auto_eco_battery"] and not on_ac and self.gpu_hw == "standard":
            self.set_gpu("eco", from_auto=True)
        if auto["slash_off_battery"] and hw.slash_supported():
            self.apply_slash()
        self.emit("power", on_ac)
        self.osd(_("Stromquelle"), _("Netzteil") if on_ac else _("Akku"))

    # ------------------------------------------------------------- Telemetrie
    KBD_LED = "/sys/class/leds/asus::kbd_backlight/brightness"
    LEVEL_NAME = {0: "off", 1: "low", 2: "med", 3: "high"}

    def _track_kbd_brightness(self):
        """Fn-Tasten ändern die Helligkeit am Kernel vorbei → Wert übernehmen und speichern."""
        lvl = hw.read_int(self.KBD_LED)
        if lvl is None:
            return
        last = getattr(self, "_kbd_seen", None)
        self._kbd_seen = lvl
        if last is None or lvl == last or getattr(self, "_kbd_restoring", 0) > 0:
            return
        name = self.LEVEL_NAME.get(lvl)
        k = self.cfg["kbd"]
        if name and k.get("brightness") != name:
            k["brightness"] = name
            self.cfg["kbd"] = k          # sofort in config.json

    def tick(self):
        """Sekundentakt. Muss immer True liefern: ein einziger Fehler (Sensor kurz nicht lesbar, …)
        würde sonst den GLib-Timer für immer beenden – Anzeigen und Netzteil-Automatik stünden still."""
        try:
            self._tick()
        except Exception as e:  # noqa: BLE001
            now = time.monotonic()
            if now - getattr(self, "_tick_error_at", 0) > 60:      # Log nicht fluten
                self._tick_error_at = now
                print(f"[tick] {type(e).__name__}: {e}", file=sys.stderr)
        return True

    def reassert_color_safe(self):
        try:
            self.reassert_color()
        except Exception as e:  # noqa: BLE001
            print(f"[color] {type(e).__name__}: {e}", file=sys.stderr)
        return True

    def _tick(self):
        self._ticks = getattr(self, "_ticks", 0) + 1
        if self.cardwire and not self.gpu_busy and self._ticks % 5 == 0:
            self.refresh_gpu()
        if getattr(self, "_kbd_restoring", 0) > 0:
            self._kbd_restoring -= 1
        self._track_kbd_brightness()
        self._sync_external_profile()
        if self._ticks % 60 == 0 and self.cfg["slash"]["mode"] == "Ladezustand":
            self.apply_slash()
        self.telemetry = t = self.sensors.read()
        self.poll_power(t.on_ac)
        blocked = hw.eco_blocked()        # nur ein stat() – NVIDIA-Treiber geladen/entladen?
        if blocked != getattr(self, "_eco_blocked", None):
            self._eco_blocked = blocked
            if not self.gpu_busy:
                self.emit("gpu", self.gpu_hw)
        self.emit("telemetry", t)

    # ------------------------------------------------------------- Dienste
    def service(self, name, action, cb=None):
        def done(res):
            self._report(res, _("Dienst {name}").format(name=name))
            if cb:
                cb()
        self.helper.submit([{"op": "service", "name": name, "action": action}], done)

    @staticmethod
    def service_state(name):
        ok, out = hw.run(["systemctl", "is-active", f"{name}.service"], timeout=5)
        return out.strip().splitlines()[0] if out.strip() else "unknown"

