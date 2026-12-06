"""iGPU-Mindesttakt für flüssige 240 Hz: Helfer-Operation auf einem nachgebauten sysfs und
die ereignisgesteuerte Logik im Controller (kein Hardwarezugriff)."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from test_i18n import load_helper  # noqa: E402


def w(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


class FakeSysfs:
    """/sys/class/drm mit card0 (optional NVIDIA) und card1 = Intel xe/i915 am eDP."""

    def __init__(self, root, driver="xe", edp_card="card1", edp_vendor="0x8086", connected=True):
        self.root = Path(root)
        drm = self.root / "drm"
        drv = self.root / "drivers" / driver
        drv.mkdir(parents=True)
        dev = drm / "card1" / "device"
        w(dev / "vendor", "0x8086\n")
        os.symlink(drv, dev / "driver")
        if driver == "xe":
            for gt, engines in (("gt0", ("rcs", "bcs", "ccs")), ("gt1", ("vcs", "vecs"))):
                base = dev / "tile0" / gt
                for e in engines:
                    (base / "engines" / e).mkdir(parents=True)
                f = base / "freq0"
                for name, val in (("min_freq", "550"), ("max_freq", "2500"), ("rpn_freq", "100"), ("rpe_freq", "500")):
                    w(f / name, val + "\n")
            self.min = dev / "tile0" / "gt0" / "freq0" / "min_freq"
            self.media_min = dev / "tile0" / "gt1" / "freq0" / "min_freq"
        else:
            c = drm / "card1"
            for name, val in (("gt_min_freq_mhz", "300"), ("gt_max_freq_mhz", "1300"),
                              ("gt_RPn_freq_mhz", "100"), ("gt_RP1_freq_mhz", "350")):
                w(c / name, val + "\n")
            self.min = c / "gt_min_freq_mhz"
        if edp_card != "card1":
            w(drm / edp_card / "device" / "vendor", edp_vendor + "\n")
        w(drm / f"{edp_card}-eDP-1" / "status", "connected\n" if connected else "disconnected\n")
        self.drm = drm


class HelperOp(unittest.TestCase):
    def setUp(self):
        self.h = load_helper()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        run = Path(self.tmp.name) / "run"
        self.orig = run / "igpu_min_freq"
        mock.patch.object(self.h, "RUN_DIR", str(run)).start()
        mock.patch.object(self.h, "IGPU_ORIG_FILE", str(self.orig)).start()
        self.sleep = mock.patch.object(self.h.time, "sleep").start()
        self.addCleanup(mock.patch.stopall)

    def fs(self, **kw):
        f = FakeSysfs(self.tmp.name, **kw)
        mock.patch.object(self.h, "DRM_ROOT", str(f.drm)).start()
        return f

    def test_xe_boost_uses_render_gt_and_remembers_original(self):
        f = self.fs()
        self.assertEqual(self.h.op_igpu_min_freq({"action": "boost", "value": 1000}), "boost 1000")
        self.assertEqual(f.min.read_text(), "1000")
        self.assertEqual(f.media_min.read_text().strip(), "550")       # Media-GT unberührt
        self.assertEqual(self.orig.read_text(), "500")                 # kleinerer von min (550) / RPe (500)

    def test_second_boost_keeps_first_original(self):
        f = self.fs()
        self.h.op_igpu_min_freq({"action": "boost", "value": 1000})
        self.h.op_igpu_min_freq({"action": "boost", "value": 1200})
        self.assertEqual(f.min.read_text(), "1200")
        self.assertEqual(self.orig.read_text(), "500")

    def test_restore_writes_original_and_forgets_it(self):
        f = self.fs()
        self.h.op_igpu_min_freq({"action": "boost", "value": 1000})
        self.assertEqual(self.h.op_igpu_min_freq({"action": "restore"}), "restored 500")
        self.assertEqual(f.min.read_text(), "500")
        self.assertFalse(self.orig.exists())

    def test_restore_without_boost_changes_nothing(self):
        f = self.fs()
        self.assertEqual(self.h.op_igpu_min_freq({"action": "restore"}), "unchanged")
        self.assertEqual(f.min.read_text().strip(), "550")

    def test_value_outside_hardware_range_is_refused(self):
        f = self.fs()
        for bad in (99999, 50, "viel", None):
            with self.assertRaises(self.h.OpError):
                self.h.op_igpu_min_freq({"action": "boost", "value": bad})
        self.assertEqual(f.min.read_text().strip(), "550")
        self.assertFalse(self.orig.exists())

    def test_unknown_action_is_refused(self):
        self.fs()
        with self.assertRaises(self.h.OpError):
            self.h.op_igpu_min_freq({"action": "max"})

    def test_i915_is_supported(self):
        f = self.fs(driver="i915")
        self.h.op_igpu_min_freq({"action": "boost", "value": 1000})
        self.assertEqual(f.min.read_text(), "1000")
        self.assertEqual(self.orig.read_text(), "300")

    def test_panel_on_nvidia_does_nothing(self):
        f = self.fs(edp_card="card0", edp_vendor="0x10de")
        self.assertEqual(self.h.op_igpu_min_freq({"action": "boost", "value": 1000}), "no-igpu")
        self.assertEqual(f.min.read_text().strip(), "550")

    def test_disconnected_panel_does_nothing(self):
        self.fs(connected=False)
        self.assertEqual(self.h.op_igpu_min_freq({"action": "boost", "value": 1000}), "no-igpu")

    def test_original_is_lowest_reading_over_time(self):
        f = self.fs()
        readings = iter(["600", "600", "550", "550", "500", "550"] + ["550"] * 20)
        real_read = self.h._read

        def fake_read(path):
            return next(readings) if path == str(f.min) else real_read(path)
        with mock.patch.object(self.h, "_read", side_effect=fake_read):
            # RPe-Datei auf 600 setzen: nur die schwankende min-Anzeige erreicht 500
            (f.min.parent / "rpe_freq").write_text("600\n")
            self.h.op_igpu_min_freq({"action": "boost", "value": 1000})
        self.assertEqual(self.orig.read_text(), "500")
        self.assertEqual(self.sleep.call_count, self.h.IGPU_ORIG_SAMPLES - 1)

    def test_registered_and_translated(self):
        self.assertIs(self.h.OPS["igpu_min_freq"], self.h.op_igpu_min_freq)
        self.assertIn("ungültige Aktion {value}", self.h.EN)


class ControllerLogic(unittest.TestCase):
    def make(self, gpu="eco", hz=240, enabled=True):
        from avocontrol.controller import Controller
        ctl = Controller.__new__(Controller)
        ctl.dry_run = False
        ctl.cfg = {"igpu_floor": {"enabled": enabled, "mhz": 1000}}
        ctl.gpu_hw = gpu
        ctl._igpu_state = None
        ctl.display = mock.Mock()
        ctl.display.get_refresh.return_value = hz
        ctl.helper = mock.Mock(installed=True)
        ctl.helper.submit.side_effect = lambda ops, cb=None: cb and cb([{"op": ops[0]["op"], "ok": True, "msg": "x"}])
        ctl.toast = mock.Mock()
        return ctl

    def sent(self, ctl):
        return [c.args[0][0] for c in ctl.helper.submit.call_args_list]

    def test_eco_240_boosts_1000(self):
        ctl = self.make()
        ctl.sync_igpu_floor()
        self.assertEqual(self.sent(ctl), [{"op": "igpu_min_freq", "action": "boost", "value": 1000}])

    def test_standard_240_boosts_too(self):
        ctl = self.make(gpu="standard")
        ctl.sync_igpu_floor()
        self.assertEqual(self.sent(ctl), [{"op": "igpu_min_freq", "action": "boost", "value": 1000}])

    def test_60hz_ultimate_unknown_or_disabled_restore(self):
        for kw in ({"hz": 60}, {"gpu": "standard", "hz": 60}, {"gpu": "ultimate"}, {"gpu": None}, {"enabled": False}):
            ctl = self.make(**kw)
            ctl.sync_igpu_floor()
            self.assertEqual(self.sent(ctl), [{"op": "igpu_min_freq", "action": "restore"}], kw)

    def test_no_helper_call_when_nothing_changes(self):
        ctl = self.make()
        ctl.sync_igpu_floor()
        ctl.sync_igpu_floor()
        ctl.sync_igpu_floor(240)
        self.assertEqual(len(self.sent(ctl)), 1)

    def test_resume_forces_rewrite(self):
        ctl = self.make()
        ctl.sync_igpu_floor()
        ctl.sync_igpu_floor(force=True)
        self.assertEqual(len(self.sent(ctl)), 2)

    def test_events_switch_between_states(self):
        ctl = self.make()
        ctl.sync_igpu_floor()                       # Eco 240 → boost
        ctl.display.get_refresh.return_value = 60
        ctl.sync_igpu_floor()                       # 60 Hz → restore
        ctl.gpu_hw = "standard"
        ctl.sync_igpu_floor()                       # Standard bei 60 Hz → bleibt restore, kein Aufruf
        ctl.display.get_refresh.return_value = 240
        ctl.sync_igpu_floor()                       # Standard bei 240 Hz → boost
        ctl.gpu_hw = "eco"
        ctl.sync_igpu_floor()                       # Eco bei 240 Hz → bleibt boost, kein Aufruf
        ctl.gpu_hw = "ultimate"
        ctl.sync_igpu_floor()                       # Ultimativ → restore
        self.assertEqual([s["action"] for s in self.sent(ctl)], ["boost", "restore", "boost", "restore"])

    def test_failed_helper_call_is_retried_on_next_event(self):
        ctl = self.make()
        ctl.helper.submit.side_effect = lambda ops, cb=None: cb([{"op": "igpu_min_freq", "ok": False, "msg": "x"}])
        ctl.sync_igpu_floor()
        ctl.sync_igpu_floor()
        self.assertEqual(len(self.sent(ctl)), 2)

    def test_toggle_off_restores(self):
        ctl = self.make()
        ctl.cfg = mock.MagicMock()
        floor = {"enabled": True, "mhz": 1000}
        ctl.cfg.__getitem__.side_effect = lambda k: floor
        ctl.sync_igpu_floor()
        ctl.set_igpu_floor(False)
        self.assertEqual([s["action"] for s in self.sent(ctl)], ["boost", "restore"])
        ctl.cfg.save.assert_called()

    def test_dry_run_and_missing_helper_do_nothing(self):
        ctl = self.make()
        ctl.dry_run = True
        ctl.sync_igpu_floor()
        ctl = self.make()
        ctl.helper.installed = False
        ctl.sync_igpu_floor()
        self.assertEqual(self.sent(ctl), [])

    def test_default_config_enabled_1000(self):
        from avocontrol.config import DEFAULTS
        self.assertEqual(DEFAULTS["igpu_floor"], {"enabled": True, "mhz": 1000})


if __name__ == "__main__":
    unittest.main()
