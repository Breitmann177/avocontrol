import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

from avocontrol_win import config as C

REPO = Path(__file__).resolve().parents[2]


class ConfigTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        os.environ["AVOCONTROL_CONFIG_DIR"] = self.tmp.name

    def tearDown(self):
        os.environ.pop("AVOCONTROL_CONFIG_DIR", None)
        self.tmp.cleanup()

    def test_defaults_written(self):
        cfg = C.Config(tuned=False)
        self.assertTrue(cfg.file.exists())
        self.assertEqual(cfg["current_mode"], "balanced")
        self.assertEqual(cfg["charge_limit"], 80)

    def test_tuned_board(self):
        self.assertTrue(C.tuned_board("GU606AP"))
        self.assertFalse(C.tuned_board("GA403UV"))
        self.assertEqual(C.Config(tuned=True)["current_mode"], "quiet")

    def test_broken_values_are_repaired(self):
        Path(self.tmp.name, "config.json").write_text(json.dumps({
            "current_mode": "nope", "language": "fr", "screen_mode": "120",
            "kbd": {"color": "red", "mode": "x", "brightness": 7}, "charge_limit": "abc",
            "modes": {"balanced": {"name": "Ausbalanciert"}}}), encoding="utf-8")
        cfg = C.Config(tuned=False)
        self.assertIn(cfg["current_mode"], cfg["modes"])
        self.assertEqual(cfg["language"], "auto")
        self.assertEqual(cfg["screen_mode"], "max")
        self.assertEqual({k: cfg["kbd"][k] for k in ("color", "mode", "brightness")},
                         {"color": "#ffffff", "mode": "Statisch", "brightness": "high"})
        self.assertIn("awake", cfg["kbd"]["power"])
        self.assertEqual(cfg["charge_limit"], 80)
        self.assertIn("curves", cfg["modes"]["balanced"])

    def test_unreadable_file_uses_defaults(self):
        Path(self.tmp.name, "config.json").write_text("{not json", encoding="utf-8")
        self.assertEqual(C.Config(tuned=False)["charge_limit"], 80)

    def test_curve_presets_match_linux_edition(self):
        sys.path.insert(0, str(REPO))
        try:
            from avocontrol import config as linux
        finally:
            sys.path.remove(str(REPO))
        self.assertEqual(C.QUIET_CURVES, linux.QUIET_CURVES)
        self.assertEqual(C.BALANCED_CURVES, linux.BALANCED_CURVES)
        self.assertEqual(C.TURBO_CURVES, linux.TURBO_CURVES)
        self.assertEqual(C.FAN_MAX_RPM, linux.FAN_MAX_RPM)

    def test_version_matches_linux_edition(self):
        from avocontrol_win import VERSION
        text = (REPO / "avocontrol" / "config.py").read_text(encoding="utf-8")
        self.assertTrue(f'VERSION = "{VERSION}"' in text, "Linux and Windows VERSION differ")


if __name__ == "__main__":
    unittest.main()
