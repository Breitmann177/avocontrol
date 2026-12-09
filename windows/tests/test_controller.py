import os
import tempfile
import unittest

from avocontrol_win import acpi as A
from avocontrol_win.config import Config
from avocontrol_win.controller import Controller


class FakeKeyboard:
    def __init__(self):
        self.calls = []

    def apply(self, mode, color, brightness):
        self.calls.append((mode, color, brightness))
        return True


class ControllerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        os.environ["AVOCONTROL_CONFIG_DIR"] = self.tmp.name
        self.acpi = A.FakeAcpi()
        self.kbd = FakeKeyboard()
        self.ctl = Controller(Config(tuned=True), self.acpi, self.kbd)
        self.ctl.startup(apply=False)
        self.ctl.wait_idle()

    def tearDown(self):
        os.environ.pop("AVOCONTROL_CONFIG_DIR", None)
        self.tmp.cleanup()

    def test_mode_writes_firmware_curves_and_limits(self):
        self.ctl.set_mode("quiet")
        self.ctl.wait_idle()
        self.assertEqual(self.acpi.get(A.PERFORMANCE_MODE), A.MODE_SILENT)
        curve = self.acpi.curves[A.CPU_FAN_CURVE]
        self.assertEqual(list(curve[:8]), [30, 50, 60, 65, 70, 80, 90, 100])
        self.assertEqual(self.acpi.get(A.PPT_APUA3), 80)
        self.assertEqual(self.acpi.get(A.PPT_TEMP9E), 97)

    def test_cycle_mode(self):
        self.ctl.cfg["current_mode"] = "turbo"
        self.ctl.cycle_mode()
        self.assertEqual(self.ctl.cfg["current_mode"], "quiet")

    def test_gpu_eco_and_standard(self):
        results = []
        self.ctl.set_gpu("eco", done=results.append)
        self.ctl.wait_idle()
        self.ctl.wait_idle()
        self.assertEqual(results, ["ok"])
        self.assertEqual(self.acpi.gpu_mode(), "eco")
        self.assertEqual(self.ctl.gpu_state, "eco")
        self.ctl.set_gpu("standard", done=results.append)
        self.ctl.wait_idle()
        self.ctl.wait_idle()
        self.assertEqual(self.acpi.gpu_mode(), "standard")

    def test_ultimate_needs_reboot(self):
        self.assertTrue(self.ctl.gpu_needs_reboot("ultimate"))
        self.assertFalse(self.ctl.gpu_needs_reboot("eco"))
        results = []
        self.ctl.set_gpu("ultimate", done=results.append)
        self.ctl.wait_idle()
        self.assertEqual(results, ["reboot"])
        self.assertEqual(self.acpi.get(A.GPU_MUX_ROG), 0)

    def test_optimized_follows_power(self):
        self.ctl.cfg["gpu_pref"] = "optimized"
        self.ctl.on_power_poll(False)
        self.ctl.wait_idle()
        self.ctl.wait_idle()
        self.assertEqual(self.acpi.gpu_mode(), "eco")

    def test_screen_rates(self):
        self.ctl.rates = [48, 60, 120, 240]
        self.assertEqual(self.ctl.rate_for("min"), 60)
        self.assertEqual(self.ctl.rate_for("max"), 240)
        self.assertEqual(self.ctl.rate_for("auto", on_ac=False), 60)
        self.assertEqual(self.ctl.rate_for("auto", on_ac=True), 240)

    def test_charge_limit_and_keyboard(self):
        self.ctl.set_charge_limit(65)
        self.ctl.set_kbd(color="#00ff00")
        self.ctl.wait_idle()
        self.assertEqual(self.acpi.get(A.BATTERY_LIMIT), 65)
        self.assertEqual(self.kbd.calls[-1], ("Statisch", "#00ff00", "high"))
        self.ctl.charge_full()
        self.ctl.wait_idle()
        self.assertEqual(self.acpi.get(A.BATTERY_LIMIT), 100)
        self.assertEqual(self.ctl.cfg["charge_limit"], 65)

    def test_telemetry(self):
        t = self.ctl.telemetry()
        self.assertEqual(t["cpu_temp"], 52)
        self.assertEqual(t["fans"]["cpu"], 2600)


if __name__ == "__main__":
    unittest.main()
