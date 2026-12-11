import os
import sys
import unittest
from unittest import mock

from avocontrol_win import install


class CleanEnvironment(unittest.TestCase):
    """Avocontrol darf nichts aus dem _MEI-Ordner des Setups erben (sonst sperrt es ihn, das Setup bleibt offen)."""

    def test_removes_pyinstaller_traces(self):
        mei = os.path.join(os.sep, "Temp", "_MEI1234")            # plattformneutral (os.pathsep ist ; oder :)
        system = os.path.join(os.sep, "Windows", "System32")
        env = {
            "PATH": os.pathsep.join([mei, system, os.path.join(mei, "PySide6")]),
            "QT_PLUGIN_PATH": os.path.join(mei, "PySide6", "plugins"),
            "_MEIPASS2": mei, "_PYI_APPLICATION_HOME_DIR": mei, "PYINSTALLER_RESET_ENVIRONMENT": "1",
            "TEMP": r"C:\Temp", "USERNAME": "yigit",
        }
        with mock.patch.object(sys, "_MEIPASS", mei, create=True):
            out, changed = install.clean_environment(env)
        self.assertEqual(out["PATH"], system)
        self.assertEqual(out["TEMP"], r"C:\Temp")
        self.assertEqual(out["USERNAME"], "yigit")
        for gone in ("QT_PLUGIN_PATH", "_MEIPASS2", "_PYI_APPLICATION_HOME_DIR", "PYINSTALLER_RESET_ENVIRONMENT"):
            self.assertNotIn(gone, out)
        self.assertIn("PATH", changed)

    def test_unfrozen_keeps_everything(self):
        env = {"PATH": "/usr/bin", "QT_PLUGIN_PATH": "/opt/qt"}
        if hasattr(sys, "_MEIPASS"):
            self.skipTest("frozen")
        self.assertEqual(install.clean_environment(env), (env, []))


if __name__ == "__main__":
    unittest.main()
