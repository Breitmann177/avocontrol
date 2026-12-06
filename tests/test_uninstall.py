"""uninstall.sh gibt den iGPU-Mindesttakt zurück, bevor der Helfer entfernt wird."""
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class Uninstall(unittest.TestCase):
    def test_restores_igpu_floor_before_removing_helper(self):
        text = (ROOT / "uninstall.sh").read_text()
        restore = text.index('"action": "restore"')
        removal = text.index("sudo rm -rf /opt/avocontrol /usr/libexec/avocontrol")
        self.assertLess(restore, removal)
        self.assertIn("pkill -u \"$USER\" -f 'python3 -m avocontrol'", text[:restore])

    def test_scripts_parse(self):
        for name in ("install.sh", "uninstall.sh", "data/90-avocontrol-env"):
            subprocess.run(["bash", "-n", str(ROOT / name)], check=True)


if __name__ == "__main__":
    unittest.main()
