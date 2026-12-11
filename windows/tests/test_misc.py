import ctypes
import unittest

from avocontrol_win import keyboard, updates, winapi


class WinapiTest(unittest.TestCase):
    def test_devmode_layout(self):
        self.assertEqual(ctypes.sizeof(winapi.DEVMODEW), 220)
        self.assertEqual(winapi.DEVMODEW.dmDisplayFrequency.offset, 184)

    def test_guid_roundtrip(self):
        for g in winapi.OVERLAYS.values():
            self.assertEqual(str(winapi.GUID.from_string(g)), g)


class KeyboardTest(unittest.TestCase):
    def test_aura_message(self):
        msg = keyboard.aura_message("Statisch", "#ff8000")
        self.assertEqual(msg[:8], bytes((0x5D, 0xB3, 0, 0, 0xFF, 0x80, 0x00, 0xEB)))
        self.assertEqual(msg[10:13], bytes((0xFF, 0x80, 0x00)))
        self.assertEqual(keyboard.aura_message("Stroboskop", "#000000")[3], 10)

    def test_brightness_message(self):
        self.assertEqual(keyboard.brightness_message("low"), bytes((0x5A, 0xBA, 0xC5, 0xC4, 1)))


class UpdatesTest(unittest.TestCase):
    def test_is_newer(self):
        self.assertTrue(updates.is_newer("v2.0.0", "1.9.0"))
        self.assertTrue(updates.is_newer("v1.10.0", "1.9.0"))
        self.assertFalse(updates.is_newer("v1.9.0", "1.9.0"))
        self.assertFalse(updates.is_newer("v1.8.1", "1.9.0"))

    def test_parse_release_picks_windows_asset(self):
        rel = updates._parse_release({"tag_name": "v1.9.0", "html_url": "https://x/r", "assets": [
            {"name": "Avocontrol.tar.gz", "browser_download_url": "https://x/linux"},
            {"name": "Avocontrol-Windows.zip", "browser_download_url": "https://x/zip"},
            {"name": "Avocontrol-Setup.exe", "browser_download_url": "https://x/win"}]})
        self.assertEqual(rel["asset"], "https://x/win")


if __name__ == "__main__":
    unittest.main()
