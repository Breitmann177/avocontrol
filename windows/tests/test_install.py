import os
import tempfile
import unittest
import zipfile
from pathlib import Path

from avocontrol_win import install


class InstallTest(unittest.TestCase):
    def test_zip_entries_strip_top_folder_and_backslashes(self):
        with tempfile.TemporaryDirectory() as tmp:
            z = Path(tmp) / "a.zip"
            with zipfile.ZipFile(z, "w") as f:
                f.writestr("Avocontrol/Avocontrol.exe", b"x")
                f.writestr(r"Avocontrol\app\avocontrol_win\app.py", b"y")
                f.writestr("Avocontrol/../evil.txt", b"z")
            entries = install._entries(z)
            rels = sorted(str(r).replace("\\", "/") for r, _o, _n in entries)
            self.assertIn("Avocontrol.exe", rels)
            self.assertIn("app/avocontrol_win/app.py", rels)
            self.assertTrue(any(".." in Path(r).parts for r in rels))     # wird beim Installieren übersprungen

    def test_folder_entries_skip_pycache(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "app" / "__pycache__").mkdir(parents=True)
            (root / "app" / "__pycache__" / "x.pyc").write_bytes(b"1")
            (root / "Avocontrol.exe").write_bytes(b"2")
            rels = [str(r) for r, _o, _n in install._entries(root)]
            self.assertEqual(rels, ["Avocontrol.exe"])

    def test_command_runs_the_module(self):
        cmd = install.command(Path("C:/P/Avocontrol.exe"), "--hidden")
        self.assertTrue(cmd.endswith("-m avocontrol_win --hidden"))
        self.assertTrue(cmd.startswith('"'))

    def test_default_dir_is_per_user(self):
        self.assertIn(os.environ.get("LOCALAPPDATA", "AppData"), str(install.default_dir()))

    def test_target_folder_appends_avocontrol(self):
        self.assertEqual(install.target_folder("D:/Apps"), Path("D:/Apps/Avocontrol"))
        self.assertEqual(install.target_folder("D:/Apps/Avocontrol"), Path("D:/Apps/Avocontrol"))

    def test_foreign_folder_is_never_used(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertIsNone(install.check_target(root / "new"))
            (root / "foreign.txt").write_text("keep me")
            self.assertEqual(install.check_target(root), "folder_not_empty")
            with self.assertRaises(install.InstallError):
                install.install(root / "nothing.zip", folder=root)
            self.assertTrue((root / "foreign.txt").exists())
            (root / "app" / "avocontrol_win").mkdir(parents=True)
            (root / "Avocontrol.exe").write_bytes(b"")
            self.assertIsNone(install.check_target(root))      # eigene alte Installation darf ersetzt werden


if __name__ == "__main__":
    unittest.main()
