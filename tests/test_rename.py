"""Settings of the former "G-Helper Linux" are taken over after the rename to Avocontrol."""
import importlib
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


class LegacyConfig(unittest.TestCase):
    def load(self, tmp):
        with mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": tmp}):
            import avocontrol.config as config
            return importlib.reload(config)

    def test_old_settings_are_copied(self):
        with tempfile.TemporaryDirectory() as tmp:
            old = Path(tmp) / "g-helper-linux"
            old.mkdir()
            (old / "config.json").write_text('{"current_mode": "turbo", "gpu_pref": "eco", "language": "de"}')
            config = self.load(tmp)
            self.assertEqual(config.stored_language(), "de")
            cfg = config.Config()
            self.assertEqual(cfg["current_mode"], "turbo")
            new = json.loads((Path(tmp) / "avocontrol" / "config.json").read_text())
            self.assertEqual(new["gpu_pref"], "eco")
            self.assertTrue((old / "config.json").exists())       # old file left untouched

    def test_new_settings_win(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name, mode in (("g-helper-linux", "turbo"), ("avocontrol", "quiet")):
                d = Path(tmp) / name
                d.mkdir()
                (d / "config.json").write_text(json.dumps({"current_mode": mode}))
            self.assertEqual(self.load(tmp).Config()["current_mode"], "quiet")


class DesktopEntry(unittest.TestCase):
    def test_desktop_file_matches_app_id(self):
        from avocontrol.config import APP_ID
        desktop = ROOT / "data" / f"{APP_ID}.desktop"
        text = desktop.read_text()
        self.assertIn(f"Icon={APP_ID}\n", text)
        self.assertIn(f"StartupWMClass={APP_ID}\n", text)
        self.assertTrue((ROOT / "data" / f"{APP_ID}.svg").exists())


if __name__ == "__main__":
    unittest.main()
