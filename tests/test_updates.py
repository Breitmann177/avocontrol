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


class AsusBios(unittest.TestCase):
    RESPONSE = {"Result": {"Obj": [
        {"Name": "BIOS Update(Windows)", "Files": [{"Title": "BIOS Update for Windows", "Version": "306",
                                                     "DownloadUrl": {"Global": "win"}}]},
        {"Name": "BIOS", "Files": [
            {"Title": "BIOS for ASUS EZ Flash Utility", "Version": "306", "ReleaseDate": "2026/12/01",
             "DownloadUrl": {"Global": "https://dlcdnets.asus.com/GU606APAS306.zip"}},
            {"Title": "BIOS for ASUS EZ Flash Utility", "Version": "304", "DownloadUrl": {"Global": "old"}}]},
        {"Name": "Firmware", "Files": [{"Title": "ROG Keyboard Firmware Update tool", "Version": "V5.9.1.001",
                                         "DownloadUrl": {"Global": "kbd"}}]}]}}

    def dmi(self, name):
        return {"sys_vendor": "ASUSTeK COMPUTER INC.", "bios_version": "GU606AP.304",
                "product_name": "ROG Zephyrus G16 GU606AP"}[name]

    def test_new_bios_is_found_with_the_ez_flash_file(self):
        seen = []

        def urlopen(req, timeout=0):
            seen.append(req.full_url)
            return io.BytesIO(json.dumps(self.RESPONSE).encode())
        with mock.patch.object(updates, "_dmi", side_effect=self.dmi), \
                mock.patch.object(updates.urllib.request, "urlopen", urlopen):
            res = updates.asus_updates()
        self.assertEqual(res["installed"], "304")
        self.assertEqual(res["bios"]["latest"], "306")
        self.assertTrue(res["bios"]["new"])
        self.assertTrue(res["bios"]["url"].endswith("GU606APAS306.zip"))
        self.assertEqual(res["firmware"][0]["version"], "5.9.1.001")
        self.assertIn("model=GU606AP", seen[0])
        self.assertIn("systemCode=rog", seen[0])

    def test_not_an_asus_laptop(self):
        with mock.patch.object(updates, "_dmi", return_value="LENOVO"):
            self.assertIsNone(updates.asus_updates())

    def test_bios_zip_is_extracted_flat(self):
        import zipfile
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("GU606AP/../../GU606AP.306", b"cap")
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(updates.urllib.request, "urlopen", lambda req, timeout=0: io.BytesIO(buf.getvalue())):
            folder = updates.download_bios({"latest": "306", "url": "https://x/GU606APAS306.zip"}, tmp)
            self.assertEqual([p.name for p in folder.iterdir()], ["GU606AP.306"])
