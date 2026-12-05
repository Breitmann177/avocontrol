"""Update check: version comparison, terminal command, safe extraction of the release archive."""
import io
import json
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from avocontrol import updates  # noqa: E402


class Versions(unittest.TestCase):
    def test_compare(self):
        self.assertTrue(updates.is_newer("v1.7.0", "1.6.0"))
        self.assertTrue(updates.is_newer("v1.10.0", "1.9.3"))
        self.assertFalse(updates.is_newer("v1.6.0", "1.6.0"))
        self.assertFalse(updates.is_newer("v1.5.0", "1.6.0"))

    def test_release_parsing_picks_the_archive(self):
        rel = updates._parse_release({"tag_name": "v2.0.0", "html_url": "u", "assets": [
            {"name": "other.zip", "browser_download_url": "x"},
            {"name": "Avocontrol.tar.gz", "browser_download_url": "y"}]})
        self.assertEqual((rel["tag"], rel["asset"]), ("v2.0.0", "y"))
        self.assertIsNone(updates._parse_release({"message": "Not Found"}))


class Terminal(unittest.TestCase):
    def test_first_available_terminal_runs_bash(self):
        with mock.patch.object(updates.shutil, "which", side_effect=lambda p: "/usr/bin/konsole" if p == "konsole" else None):
            argv = updates.terminal_command("cd '/tmp/a b' && ./install.sh", "Enter")
        self.assertEqual(argv[:4], ["konsole", "-e", "bash", "-c"])
        self.assertIn("./install.sh", argv[4])

    def test_no_terminal(self):
        with mock.patch.object(updates.shutil, "which", return_value=None):
            self.assertIsNone(updates.terminal_command("true", "x"))


class Download(unittest.TestCase):
    def archive(self, members):
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w:gz") as tar:
            for name, data in members:
                info = tarfile.TarInfo(name)
                info.size = len(data)
                tar.addfile(info, io.BytesIO(data))
        return buf.getvalue()

    def fetch(self, data, tmp):
        def fake_urlopen(req, timeout=0):
            return io.BytesIO(data)
        with mock.patch.object(updates, "CACHE", Path(tmp)), \
                mock.patch.object(updates.urllib.request, "urlopen", fake_urlopen):
            return updates.download_release({"tag": "v9.9.9", "asset": "https://example/Avocontrol.tar.gz", "via": "web"})

    def test_extracts_and_finds_installer(self):
        data = self.archive([("avocontrol/install.sh", b"#!/bin/sh\n"), ("avocontrol/README.md", b"x")])
        with tempfile.TemporaryDirectory() as tmp:
            folder = self.fetch(data, tmp)
            self.assertTrue((folder / "install.sh").exists())

    def test_older_downloads_are_removed(self):
        data = self.archive([("avocontrol/install.sh", b"#!/bin/sh\n")])
        with tempfile.TemporaryDirectory() as tmp:
            old = Path(tmp) / "v1.0.0" / "avocontrol"
            old.mkdir(parents=True)
            self.fetch(data, tmp)
            self.assertFalse(old.exists())
            self.assertEqual([d.name for d in Path(tmp).iterdir()], ["v9.9.9"])

    def test_rejects_paths_outside_the_folder(self):
        data = self.archive([("../../evil.sh", b"x"), ("avocontrol/install.sh", b"#!/bin/sh\n")])
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(tarfile.TarError):
                self.fetch(data, tmp)
            self.assertFalse((Path(tmp).parent / "evil.sh").exists())


class Firmware(unittest.TestCase):
    def test_fwupd_json(self):
        out = json.dumps({"Devices": [{"Name": "System Firmware", "Version": "301",
                                       "Releases": [{"Version": "305"}]}]})
        with mock.patch.object(updates.shutil, "which", return_value="/usr/bin/fwupdmgr"), \
                mock.patch.object(updates.subprocess, "run",
                                  return_value=mock.Mock(stdout=out, returncode=0)):
            self.assertEqual(updates.firmware_updates(), ["System Firmware: 301 → 305"])


if __name__ == "__main__":
    unittest.main()
