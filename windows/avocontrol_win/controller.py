"""Application logic of the Windows edition, independent of the user interface.

Hardware calls run one after another on a worker thread; results are handed back through
``post`` (the UI passes a function that runs a callable on its own thread).
"""
import logging
import queue
import threading
import time

from . import acpi as A
from . import winapi
from .config import FAN_MAX_RPM, FANS

log = logging.getLogger("avocontrol")

GPU_MODES = ("eco", "standard", "ultimate", "optimized")


class Controller:
    def __init__(self, cfg, acpi, keyboard, post=None):
        self.cfg = cfg
        self.acpi = acpi
        self.kbd = keyboard
        self.post = post or (lambda fn: fn())
        self.listeners = []
        self.gpu_state = None          # eco | standard | ultimate | None
        self.gpu_busy = False
        self.display = None
        self.rates = []
        self.current_hz = None
        self.on_ac = None
        self.fans = [f for f in FANS if acpi.connected and acpi.fan_rpm(f) is not None] or ["cpu", "gpu"]
        self._queue = queue.Queue()
        threading.Thread(target=self._worker, name="avocontrol-hw", daemon=True).start()

    # ------------------------------------------------------------------ plumbing
    def connect(self, fn):
        self.listeners.append(fn)

    def emit(self, event, data=None):
        for fn in list(self.listeners):
            self.post(lambda fn=fn: fn(event, data))

    def submit(self, fn, done=None):
        self._queue.put((fn, done))

    def _worker(self):
        while True:
            fn, done = self._queue.get()
            try:
                result = fn()
            except Exception as e:      # noqa: BLE001 – keep the worker alive, report the error
                log.exception("hardware call failed")
                result = e
            if done is not None:
                self.post(lambda d=done, r=result: d(r))

    def wait_idle(self, timeout=10):
        """Block until all queued hardware calls ran (tests, --selftest)."""
        ev = threading.Event()
        self._queue.put((ev.set, None))
        return ev.wait(timeout)

    # ------------------------------------------------------------------ startup
    def startup(self, apply=True):
        on_ac, _pct = winapi.power_status()
        self.on_ac = on_ac
        self.refresh_display()
        self.refresh_gpu()
        if not apply:
            return
        self.apply_mode()
        self.apply_charge_limit()
        self.apply_kbd()
        self.apply_screen()
        if self.cfg["overdrive"] is not None:
            self.set_overdrive(self.cfg["overdrive"])
        if self.cfg["gpu_pref"] == "optimized":
            self.apply_optimized()

    # ------------------------------------------------------------------ performance modes
    def mode_label(self, mid=None):
        from .i18n import _
        m = self.cfg["modes"][mid or self.cfg["current_mode"]]
        return _(m["name"])

    def set_mode(self, mid):
        if mid not in self.cfg["modes"]:
            return
        self.cfg["current_mode"] = mid
        self.apply_mode(mid)
        self.emit("mode", mid)

    def cycle_mode(self):
        order = self.cfg["mode_order"]
        cur = self.cfg["current_mode"]
        nxt = order[(order.index(cur) + 1) % len(order)] if cur in order else order[0]
        self.set_mode(nxt)

    def apply_mode(self, mid=None):
        m = dict(self.cfg["modes"][mid or self.cfg["current_mode"]])

        def run():
            results = {}
            if self.acpi.connected:
                results["mode"] = self.acpi.set_performance_mode(m["base"])
            results["power"] = winapi.set_power_mode(m["power_mode"])
            results["boost"] = winapi.set_cpu_boost(m["cpu_boost"])
            if self.acpi.connected and (m["curves_enabled"] or m["limits_enabled"]):
                time.sleep(0.5)          # the firmware loads its own curves/limits with the mode
                if m["curves_enabled"]:
                    results["fans"] = self._write_curves(m)
                if m["limits_enabled"]:
                    results["limits"] = self._write_limits(m)
            log.info("mode %s (%s): %s", m["name"], m["base"], results)
            return results
        self.submit(run)

    def _write_curves(self, m):
        ok = True
        for fan in FANS:
            if fan == "mid" and "mid" not in self.fans:
                continue
            curve = A.build_curve(m["curves"][fan], FAN_MAX_RPM[fan])
            ok &= self.acpi.set_fan_curve(fan, curve) == 1
        return ok

    def _write_limits(self, m):
        a = self.acpi
        written = {}
        if a.supported(A.PPT_APUA0):
            written["pl1"] = a.set(A.PPT_APUA3, int(m["pl1"]))
            written["pl2"] = a.set(A.PPT_APUA0, max(int(m["pl1"]), int(m["pl2"])))
        for key, dev in (("cross", A.PPT_CROSS9F), ("cross_old", A.PPT_TOTAL9A)):
            if a.supported(dev):
                written[key] = a.set(dev, int(m["cross"]))
        if a.supported(A.PPT_GPUC0) and self.gpu_state != "eco":
            written["dyn_boost"] = a.set(A.PPT_GPUC0, int(m["dyn_boost"]))
        if a.supported(A.PPT_TEMP9E):
            written["temp"] = a.set(A.PPT_TEMP9E, int(m["temp_limit"]))
        return written

    def limits_supported(self):
        return {"pl": self.acpi.supported(A.PPT_APUA0),
                "cross": self.acpi.supported(A.PPT_CROSS9F) or self.acpi.supported(A.PPT_TOTAL9A),
                "dyn_boost": self.acpi.supported(A.PPT_GPUC0),
                "temp": self.acpi.supported(A.PPT_TEMP9E)}

    def factory_curves(self, mid):
        """Firmware curves for the mode's base, [[temp, rpm] x8] per fan (missing fans left out)."""
        base = self.cfg["modes"][mid]["base"]
        out = {}
        for fan in self.fans:
            buf = self.acpi.fan_curve(fan, base) if self.acpi.connected else None
            if buf:
                out[fan] = A.parse_curve(buf, FAN_MAX_RPM[fan])
        return out

    # ------------------------------------------------------------------ GPU
    def refresh_gpu(self, done=None):
        def run():
            return self.acpi.gpu_mode()

        def finish(state):
            if not isinstance(state, Exception):
                self.gpu_state = state
            self.emit("gpu", self.gpu_state)
            if done:
                done(self.gpu_state)
        self.submit(run, finish)

    def has_dgpu(self):
        return self.gpu_state is not None

    def gpu_needs_reboot(self, target):
        """True if switching to target changes the MUX (Ultimate on or off)."""
        if target == "optimized":
            target = "eco" if self.on_ac is False else "standard"
        return (target == "ultimate") != (self.gpu_state == "ultimate")

    def set_gpu(self, target, done=None):
        """Eco/Standard switch live; Ultimate changes the MUX and needs a reboot (caller asks first).

        done(result) gets "ok", "reboot", "eco_failed" or "unsupported".
        """
        if target not in GPU_MODES or self.gpu_busy:
            return
        self.cfg["gpu_pref"] = target
        if target == "optimized":
            target = "eco" if self.on_ac is False else "standard"
        prev = self.gpu_state
        self.gpu_busy = True
        self.emit("gpu_busy", target)

        def run():
            a = self.acpi
            if not a.connected or prev is None:
                return "unsupported"
            if target == "ultimate":
                if not a.has_mux():
                    return "unsupported"
                a.set_gpu_eco(False)
                time.sleep(0.5)
                if a.get(A.GPU_ECO_ROG) == 1:
                    return "eco_failed"
                a.set_mux(False)
                return "reboot"
            if prev == "ultimate":
                a.set_mux(True)
                if target == "eco":
                    a.set_gpu_eco(True)
                return "reboot"
            a.set_gpu_eco(target == "eco")
            for _i in range(20):      # Windows needs a moment to remove/add the dGPU
                time.sleep(0.5)
                if a.gpu_mode() == target:
                    break
            if target == "eco" and a.gpu_mode() != "eco":
                return "eco_failed"
            return "ok"

        def finish(result):
            self.gpu_busy = False
            if isinstance(result, Exception):
                result = "unsupported"
            log.info("gpu %s -> %s: %s", prev, target, result)
            self.refresh_gpu()
            if result == "ok" and self.cfg["modes"][self.cfg["current_mode"]]["limits_enabled"]:
                self.apply_mode()      # Dynamic Boost only applies with the dGPU on
            if done:
                done(result)
        self.submit(run, finish)

    def apply_optimized(self):
        if self.cfg["gpu_pref"] != "optimized" or self.gpu_busy or self.gpu_state in (None, "ultimate"):
            return
        target = "eco" if self.on_ac is False else "standard"
        if target != self.gpu_state:
            self.set_gpu("optimized")

    # ------------------------------------------------------------------ screen
    def refresh_display(self):
        self.display = winapi.internal_display()
        self.current_hz, self.rates = winapi.refresh_rates(self.display)
        return self.current_hz

    def rate_for(self, mode, on_ac=None):
        if not self.rates:
            return None
        lo = next((r for r in self.rates if r >= 60), self.rates[0])
        hi = self.rates[-1]
        if mode == "auto":
            on_ac = self.on_ac if on_ac is None else on_ac
            return lo if on_ac is False else hi
        return lo if mode == "min" else hi

    def set_screen(self, mode):
        self.cfg["screen_mode"] = mode
        self.apply_screen()

    def apply_screen(self):
        hz = self.rate_for(self.cfg["screen_mode"])
        if hz is None:
            return

        def run():
            ok = winapi.set_refresh_rate(self.display, hz)
            self.refresh_display()
            return ok
        self.submit(run, lambda _r: self.emit("screen", self.current_hz))

    def overdrive_supported(self):
        return self.acpi.overdrive_supported()

    def set_overdrive(self, on):
        self.cfg["overdrive"] = bool(on)
        self.submit(lambda: self.acpi.set_overdrive(on))

    # ------------------------------------------------------------------ battery
    def set_charge_limit(self, value):
        self.cfg["charge_limit"] = max(40, min(100, int(value)))
        self.apply_charge_limit()

    def apply_charge_limit(self, value=None):
        v = self.cfg["charge_limit"] if value is None else value
        if self.acpi.connected:
            self.submit(lambda: self.acpi.set_charge_limit(v))

    def charge_full(self):
        """Charge to 100 % once; the stored limit applies again at the next start."""
        self.apply_charge_limit(100)
        self.emit("charge_full", 100)

    # ------------------------------------------------------------------ keyboard
    def set_kbd(self, mode=None, color=None, brightness=None):
        k = dict(self.cfg["kbd"])
        if mode is not None:
            k["mode"] = mode
        if color is not None:
            k["color"] = color
        if brightness is not None:
            k["brightness"] = brightness
        self.cfg["kbd"] = k
        self.apply_kbd()

    def apply_kbd(self):
        k = dict(self.cfg["kbd"])
        self.submit(lambda: self.kbd.apply(k["mode"], k["color"], k["brightness"]))

    # ------------------------------------------------------------------ power / resume
    def on_power_poll(self, on_ac, resumed=False):
        """Called every few seconds by the UI with the AC state."""
        changed = on_ac is not None and on_ac != self.on_ac
        self.on_ac = on_ac
        if resumed:
            log.info("resume detected – reapplying settings")
            self.apply_mode()
            self.apply_charge_limit()
            self.apply_kbd()
            self.refresh_gpu()
        if changed or resumed:
            if self.cfg["screen_mode"] == "auto":
                self.apply_screen()
            self.apply_optimized()
            self.emit("power", on_ac)

    # ------------------------------------------------------------------ telemetry
    def telemetry(self):
        a = self.acpi
        t = {"cpu_temp": None, "gpu_temp": None, "fans": {}, "discharge": None}
        if a.connected:
            t["cpu_temp"] = a.temperature("cpu")
            if self.gpu_state in ("standard", "ultimate"):
                t["gpu_temp"] = a.temperature("gpu")
            for fan in self.fans:
                t["fans"][fan] = a.fan_rpm(fan)
            t["discharge"] = a.battery_discharge()
        t["on_ac"], t["battery"] = winapi.power_status()
        return t

    # ------------------------------------------------------------------ autostart
    def set_autostart(self, enabled):
        self.cfg["autostart"] = bool(enabled)
        return winapi.set_autostart(enabled)
