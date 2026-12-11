"""Start behaviour: the user's chosen mode wins over foreign profile changes, and a keyboard
backlight that is already on is kept instead of being overwritten with the saved level."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def make_ctl(current="quiet", user="quiet", kbd="low", on_ac=True, automation=None):
    from avocontrol.controller import Controller
    from avocontrol.config import _default_modes
    ctl = Controller.__new__(Controller)
    ctl.dry_run = False
    ctl.cfg = {"current_mode": current, "user_mode": user, "modes": _default_modes(),
               "mode_order": ["quiet", "balanced", "turbo"],
               "automation": automation or {"mode_on_ac": "", "mode_on_battery": ""},
               "kbd": {"mode": "Statisch", "color": "#ffffff", "brightness": kbd}}
    ctl.on_ac = on_ac
    ctl.apply_mode = mock.Mock()
    ctl.emit = mock.Mock()
    ctl.osd = mock.Mock()
    ctl.mode_label = mock.Mock(return_value="x")
    return ctl


class ModeAtStart(unittest.TestCase):
    def test_user_choice_is_remembered(self):
        ctl = make_ctl()
        ctl.set_mode("balanced")
        self.assertEqual((ctl.cfg["current_mode"], ctl.cfg["user_mode"]), ("balanced", "balanced"))

    def test_foreign_change_applies_now_but_not_as_start_mode(self):
        ctl = make_ctl()
        ctl.set_mode("turbo", source="extern (performance)")
        self.assertEqual((ctl.cfg["current_mode"], ctl.cfg["user_mode"]), ("turbo", "quiet"))
        ctl._restore_user_mode()                      # nächster Start
        self.assertEqual(ctl.cfg["current_mode"], "quiet")

    def test_automation_change_is_not_a_user_choice(self):
        ctl = make_ctl()
        ctl.set_mode("turbo", source="auto")
        self.assertEqual(ctl.cfg["user_mode"], "quiet")

    def test_power_automation_still_wins_at_start(self):
        ctl = make_ctl(current="turbo", on_ac=False,
                       automation={"mode_on_ac": "", "mode_on_battery": "balanced"})
        ctl._restore_user_mode()
        self.assertEqual(ctl.cfg["current_mode"], "balanced")

    def test_external_sync_uses_extern_source(self):
        ctl = make_ctl()
        ctl._mode_applied_at = 0
        from avocontrol import controller as c
        with mock.patch.object(c.hw, "platform_profile", return_value="performance"), \
                mock.patch.object(c.time, "monotonic", side_effect=[100, 103, 103]):
            ctl._sync_external_profile()              # erster Blick: erst merken
            ctl._sync_external_profile()              # 3 s stabil → übernehmen
        self.assertEqual((ctl.cfg["current_mode"], ctl.cfg["user_mode"]), ("turbo", "quiet"))


class KeyboardAtStart(unittest.TestCase):
    def adopt(self, hw_level, saved):
        ctl = make_ctl(kbd=saved)
        from avocontrol import controller as c
        with mock.patch.object(c.hw, "read_int", return_value=hw_level):
            ctl._adopt_kbd_brightness()
        return ctl.cfg["kbd"]["brightness"]

    def test_light_switched_on_before_start_is_kept(self):
        self.assertEqual(self.adopt(2, "off"), "med")
        self.assertEqual(self.adopt(3, "low"), "high")

    def test_light_off_keeps_saved_level(self):
        self.assertEqual(self.adopt(0, "low"), "low")

    def test_no_keyboard_led_changes_nothing(self):
        self.assertEqual(self.adopt(None, "high"), "high")


class ConfigMigration(unittest.TestCase):
    def test_missing_user_mode_takes_current_mode(self):
        from avocontrol import config as cfgmod
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "config.json"
            f.write_text(json.dumps({"current_mode": "balanced"}))
            with mock.patch.object(cfgmod, "CONFIG_DIR", Path(d)), mock.patch.object(cfgmod, "CONFIG_FILE", f), \
                    mock.patch.object(cfgmod, "_source_file", return_value=f):
                c = cfgmod.Config()
            self.assertEqual(c["user_mode"], "balanced")


if __name__ == "__main__":
    unittest.main()
