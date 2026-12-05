"""OLED care: refresh pattern, saving/restoring GNOME settings, panel detection (no display needed)."""
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from gi.repository import GLib  # noqa: E402

from avocontrol import oled  # noqa: E402


def lit(rects, x, y):
    """Brightness of pixel (x, y): the last rectangle covering it wins (painter's order)."""
    value = 0.0
    for r, g, b, rx, ry, w, h in rects:
        if rx <= x < rx + w and ry <= y < ry + h:
            value = (r + g + b) / 3
    return value


class RefreshPattern(unittest.TestCase):
    def test_every_pixel_is_lit_and_dark(self):
        w, h = 320, 200
        for x, y in ((0, 0), (319, 199), (160, 100), (17, 151)):
            values = [lit(oled.refresh_frame(t / 2, w, h), x, y) for t in range(0, 2 * oled.REFRESH_SECONDS)]
            mean = sum(values) / len(values)
            self.assertGreater(max(values), 0.9, (x, y))
            self.assertLess(min(values), 0.1, (x, y))
            self.assertTrue(0.25 < mean < 0.6, (x, y, mean))   # neither burnt in white nor left dark

    def test_pixels_age_evenly(self):
        w, h = 320, 200
        means = []
        for x, y in ((0, 0), (319, 199), (160, 100), (17, 151), (300, 20)):
            values = [lit(oled.refresh_frame(t / 2, w, h), x, y) for t in range(0, 2 * oled.REFRESH_SECONDS)]
            means.append(sum(values) / len(values))
        self.assertLess(max(means) - min(means), 0.1, means)


class FakeSchema:
    def __init__(self, keys):
        self.keys = keys

    def has_key(self, key):
        return key in self.keys


class FakeSettings:
    def __init__(self, values):
        self.values = values
        self.props = mock.Mock(settings_schema=FakeSchema(values))

    def get_value(self, key):
        return self.values[key]

    def set_value(self, key, value):
        self.values[key] = value

    def reset(self, key):
        self.values[key] = None


class Protection(unittest.TestCase):
    def test_protection_saves_and_restores_user_values(self):
        session = FakeSettings({"idle-delay": GLib.Variant("u", 900)})
        iface = FakeSettings({"color-scheme": GLib.Variant("s", "default"),
                              "clock-show-seconds": GLib.Variant("b", True)})
        stores = {"org.gnome.desktop.session": session, "org.gnome.desktop.interface": iface}
        with mock.patch.object(oled, "_settings", side_effect=stores.get), \
                mock.patch.object(oled.Gio.Settings, "sync"):
            saved = oled.set_protection(True, {})
            self.assertEqual(session.values["idle-delay"].unpack(), 180)
            self.assertEqual(iface.values["color-scheme"].unpack(), "prefer-dark")
            oled.set_protection(True, saved)          # switching on twice keeps the original
            oled.set_protection(False, saved)
        self.assertEqual(session.values["idle-delay"].unpack(), 900)
        self.assertEqual(iface.values["color-scheme"].unpack(), "default")
        self.assertTrue(iface.values["clock-show-seconds"].unpack())
        self.assertEqual(saved, {})


class PanelDetection(unittest.TestCase):
    def test_samsung_oled_name_from_edid(self):
        edid = bytearray(128)
        edid[72:90] = b"\0\0\0\xfc\0" + b"ATNA60HU06-0\n "
        with mock.patch.object(oled.glob, "glob", return_value=["/sys/class/drm/card1-eDP-1/edid"]), \
                mock.patch("builtins.open", mock.mock_open(read_data=bytes(edid))):
            self.assertEqual(oled.panel_names(), ["ATNA60HU06-0"])
            self.assertTrue(oled.is_oled())


if __name__ == "__main__":
    unittest.main()
