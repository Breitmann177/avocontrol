import os
import tempfile
import unittest
from unittest import mock

from avocontrol_win import acpi as A
from avocontrol_win import controller as ctl_mod
from avocontrol_win import winapi
from avocontrol_win.config import Config
from avocontrol_win.controller import Controller


class FakeKeyboard:
    devices = None

    def __init__(self):
        self.calls = []
        self.power = []

    def available(self):
        return True

    def rgb(self):
        return True

    def apply(self, mode, color, brightness=None):
        self.calls.append((mode, color, brightness))
        return True

    def set_power(self, power):
        self.power.append(dict(power))
        return True


class FakeSlash:
    def __init__(self, *_a, **_k):
        pass

    def supported(self):
        return False


class ControllerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        os.environ["AVOCONTROL_CONFIG_DIR"] = self.tmp.name
        self.nvidia = True
        # nichts am echten Windows ändern
        patches = {
            "set_power_mode": lambda *_a: True, "set_cpu_boost": lambda *_a: True,
            "nvidia_present": lambda: self.nvidia, "gpu_apps": lambda: [],
            "internal_display": lambda: None, "refresh_rates": lambda _n: (None, []),
            "power_status": lambda: (True, 80), "battery_rate": lambda: (None, None),
            "gpu_temperature": lambda: 50, "autostart_enabled": lambda: True,
            "set_autostart": lambda _e: True, "boot_id": lambda: "boot-1", "board_name": lambda: "GU606AP",
        }
        self.patchers = [mock.patch.object(winapi, k, v) for k, v in patches.items()]
        self.patchers += [mock.patch.object(ctl_mod, "Slash", FakeSlash),
                          mock.patch.object(ctl_mod, "GPU_SWITCH_TIMEOUT", 2)]
        for p in self.patchers:
            p.start()
        self.acpi = A.FakeAcpi()
        self.kbd = FakeKeyboard()
        self.ctl = Controller(Config(tuned=True), self.acpi, self.kbd)
        self.reboots = []
        self.ctl.ask_reboot = self.reboots.append
        self.ctl.startup(apply=False)
        self.idle()

    def tearDown(self):
        self.idle()
        for p in self.patchers:
            p.stop()
        os.environ.pop("AVOCONTROL_CONFIG_DIR", None)
        self.tmp.cleanup()

    def idle(self, n=3):
        for _ in range(n):
            self.ctl.wait_idle(15)

    def test_mode_writes_firmware_mode_curves_and_limits(self):
        self.ctl.set_mode("quiet")
        self.idle()
        self.assertEqual(self.acpi.get(A.PERFORMANCE_MODE), A.MODE_SILENT)
        m = self.ctl.cfg.mode
        if m["curves_enabled"]:
            self.assertEqual(self.acpi.curves[A.CPU_FAN_CURVE], bytes(A.build_curve(m["curves"]["cpu"], 6400)))
        if m["limits_enabled"]:
            self.assertEqual(self.acpi.get(A.PPT_APUA3), int(m["pl1"]))
            self.assertEqual(self.acpi.get(A.PPT_TEMP9E), int(m["temp_limit"]))

    def test_cycle_mode(self):
        order = self.ctl.cfg["mode_order"]
        self.ctl.cfg["current_mode"] = order[-1]
        self.ctl.cycle_mode()
        self.assertEqual(self.ctl.cfg["current_mode"], order[0])

    def test_gpu_eco_and_standard(self):
        self.assertEqual(self.ctl.gpu_hw, "standard")
        self.nvidia = False
        self.ctl.set_gpu("eco")
        self.idle()
        self.assertEqual(self.acpi.gpu_mode(), "eco")
        self.assertEqual(self.ctl.gpu_hw, "eco")
        self.assertFalse(self.ctl.gpu_busy)
        self.nvidia = True
        self.ctl.set_gpu("standard")
        self.idle()
        self.assertEqual(self.acpi.gpu_mode(), "standard")
        self.assertEqual(self.ctl.gpu_hw, "standard")
        self.assertEqual(self.reboots, [])

    def test_eco_asks_when_gpu_in_use(self):
        asked = []
        self.ctl.ask_eco_busy = lambda names, retry, schedule: asked.append(names)
        with mock.patch.object(winapi, "gpu_apps", lambda: ["game.exe"]):
            self.ctl.set_gpu("eco")
            self.idle()
        self.assertEqual(asked, ["game.exe"])
        self.assertEqual(self.acpi.gpu_mode(), "standard")

    def test_ultimate_needs_reboot_and_stays_pending(self):
        self.ctl.set_gpu("ultimate")
        self.idle()
        self.assertEqual(self.acpi.get(A.GPU_MUX_ROG), 0)
        self.assertEqual(len(self.reboots), 1)
        self.assertEqual(self.ctl.gpu_hw, "standard")        # läuft bis zum Neustart weiter
        self.assertEqual(self.ctl.gpu_pending, "ultimate")

    def test_optimized_follows_power(self):
        self.ctl.cfg["gpu_pref"] = "optimized"
        self.nvidia = False
        self.ctl.power_changed(False)
        self.idle(5)
        self.assertEqual(self.acpi.gpu_mode(), "eco")

    def test_screen_mode_picks_rates(self):
        calls = []
        self.ctl.rates, self.ctl.current_hz = [60, 120, 240], 240
        with mock.patch.object(winapi, "internal_display", lambda: r"\\.\DISPLAY1"), \
                mock.patch.object(winapi, "set_refresh_rate", lambda _n, hz: calls.append(hz) or True), \
                mock.patch.object(winapi, "refresh_rates", lambda _n: (240, [60, 120, 240])):
            self.ctl.set_screen("min")
            self.idle()
            self.ctl.on_ac = False
            self.ctl.set_screen("auto")
            self.idle()
        self.assertEqual(calls, [60, 60])

    def test_charge_limit_and_keyboard(self):
        self.ctl.set_charge_limit(65)
        self.ctl.set_kbd(color="#00ff00")
        self.idle()
        self.assertEqual(self.acpi.get(A.BATTERY_LIMIT), 65)
        self.assertEqual(self.kbd.calls[-1][:2], ("Statisch", "#00ff00"))
        self.ctl.charge_full()
        self.idle()
        self.assertEqual(self.acpi.get(A.BATTERY_LIMIT), 100)
        self.assertEqual(self.ctl.cfg["charge_limit"], 65)

    def test_keyboard_power(self):
        self.ctl.set_kbd_power("sleep", True)
        self.idle()
        self.assertTrue(self.kbd.power[-1]["sleep"])

    def test_telemetry(self):
        t = self.ctl._read_telemetry(True)
        self.assertEqual(t.cpu_temp, 52)
        self.assertEqual(t.cpu_fan, 2600)
        self.assertEqual(t.gpu_temp, 50)
        self.assertEqual(t.battery, 80)

    def test_tray_only_reads_battery_every_30_seconds(self):
        """Im Infobereich: keine Sensoren, kein WMI, kein nvidia-smi (weckt die RTX) – nur alle 30 s der Akku."""
        calls = {"wmi": 0, "smi": 0, "power": 0, "acpi": 0}

        def count(key, value):
            def f(*_a):
                calls[key] += 1
                return value
            return f
        fan_rpm = self.acpi.fan_rpm

        def counted_fan_rpm(fan):
            calls["acpi"] += 1
            return fan_rpm(fan)
        self.ctl.visible = lambda: False
        self.ctl._ticks = 0
        with mock.patch.object(winapi, "battery_rate", count("wmi", (None, None))), \
                mock.patch.object(winapi, "gpu_temperature", count("smi", 50)), \
                mock.patch.object(winapi, "power_status", count("power", (True, 80))), \
                mock.patch.object(self.acpi, "fan_rpm", counted_fan_rpm):
            for _ in range(60):
                self.ctl._last_tick = ctl_mod.time.monotonic()      # kein „Aufwachen nach Standby“
                self.ctl.tick()
                self.idle(1)
            self.assertEqual(calls, {"wmi": 0, "smi": 0, "power": 2, "acpi": 0})
            self.assertEqual(self.ctl.telemetry.battery, 80)
            self.ctl.visible = lambda: True
            self.ctl.tick()
            self.idle()
            self.assertEqual(calls["wmi"], 1)
            self.assertGreater(calls["acpi"], 0)


if __name__ == "__main__":
    unittest.main()
