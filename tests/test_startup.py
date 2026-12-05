"""Keyboard lighting is remembered by the helper and restored at boot; update check per distribution."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from test_i18n import load_helper  # noqa: E402


class KeyboardRestore(unittest.TestCase):
    def setUp(self):
        self.h = load_helper()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.h.ETC_DIR = self.tmp.name
        self.h.KBD_FILE = os.path.join(self.tmp.name, "keyboard.json")
        self.h.CHARGE_FILE = os.path.join(self.tmp.name, "charge_limit")

    def test_brightness_is_kept_when_only_colour_changes(self):
        self.h._save_kbd(0, 255, 0, 0, 0xEB, 1)
        self.h._save_kbd(0, 0, 255, 0, 0xEB, None)
        state = json.loads(Path(self.h.KBD_FILE).read_text())
        self.assertEqual((state["g"], state["brightness"]), (255, 1))

    def test_restore_applies_saved_keyboard(self):
        Path(self.h.KBD_FILE).write_text(json.dumps({"mode": 0, "r": 1, "g": 2, "b": 3, "speed": 0xEB, "brightness": 0}))
        with mock.patch.object(self.h, "op_aura", return_value="ok") as aura:
            self.assertEqual(self.h.restore(), 0)
        aura.assert_called_once()
        self.assertEqual(aura.call_args[0][0]["brightness"], 0)

    def test_restore_without_saved_state_does_nothing(self):
        with mock.patch.object(self.h, "op_aura") as aura:
            self.assertEqual(self.h.restore(), 0)
        aura.assert_not_called()


class UpdateCheck(unittest.TestCase):
    def test_apt_filters_kernel_packages(self):
        from avocontrol import hardware as hw
        out = ("Listing...\nlinux-image-generic/noble-updates 6.8.0-60 amd64 [upgradable from: 6.8.0-50]\n"
               "firefox/noble 140 amd64 [upgradable from: 139]\n")
        with mock.patch.object(hw, "package_manager", return_value="apt"), \
                mock.patch.object(hw, "run", return_value=(True, out)):
            lines, cmd = hw.check_updates()
        self.assertEqual(len(lines), 1)
        self.assertIn("linux-image-generic", lines[0])
        self.assertIn("apt", cmd)


class TickSurvivesErrors(unittest.TestCase):
    def test_tick_keeps_running_after_an_exception(self):
        from avocontrol.controller import Controller
        ctl = Controller.__new__(Controller)
        with mock.patch.object(Controller, "_tick", side_effect=OSError("sensor gone")):
            self.assertTrue(ctl.tick())
            self.assertTrue(ctl.tick())


if __name__ == "__main__":
    unittest.main()
