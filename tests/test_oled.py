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
    """Schonbildschirm: dunkel, farblos, ohne Blinken, gleichmäßige (geringe) Belastung."""

    W, H = 320, 200
    POINTS = ((0, 0), (319, 199), (160, 100), (17, 151), (300, 20))

    def test_never_brighter_than_limit_and_no_colour(self):
        for t in range(0, 2 * oled.REFRESH_SECONDS):
            for r, g, b, *_rest in oled.refresh_frame(t / 2, self.W, self.H):
                self.assertLessEqual(max(r, g, b), oled.REFRESH_MAX_LEVEL + 1e-9)
                self.assertTrue(r == g == b, "nur Graustufen")

    def test_no_flashing(self):
        # zwischen zwei Bildern (1/REFRESH_FPS s) ändert sich kein Pixel sprunghaft
        step = 1 / oled.REFRESH_FPS
        for x, y in self.POINTS:
            prev = None
            for k in range(int(40 / step)):
                v = lit(oled.refresh_frame(k * step, self.W, self.H), x, y)
                if prev is not None:
                    self.assertLess(abs(v - prev), 0.01, (x, y, k))
                prev = v

    def test_even_wear_over_one_cycle(self):
        means = []
        for x, y in self.POINTS:
            values = [lit(oled.refresh_frame(t / 4, self.W, self.H), x, y) for t in range(0, 160)]
            means.append(sum(values) / len(values))
        self.assertLess(max(means) - min(means), 0.01, means)
        self.assertLess(max(means), oled.REFRESH_MAX_LEVEL)


class PanelShift(unittest.TestCase):
    def _settings(self, enabled, disabled=()):
        s = mock.Mock()
        store = {"enabled-extensions": list(enabled), "disabled-extensions": list(disabled)}
        s.get_strv.side_effect = lambda k: list(store[k])
        s.set_strv.side_effect = lambda k, v: store.__setitem__(k, list(v))
        s.get_boolean.return_value = False
        return s, store

    def _run(self, enabled, *args):
        s, store = self._settings(*args)
        with mock.patch.object(oled, "is_gnome", return_value=True), \
                mock.patch.object(oled, "panel_shift_installed", return_value=True), \
                mock.patch.object(oled, "_settings", return_value=s), \
                mock.patch.object(oled.Gio.Settings, "sync"):
            ok, msg = oled.set_panel_shift(enabled)
        return ok, store

    def test_enable_and_disable(self):
        ok, store = self._run(True, ["a@b"])
        self.assertTrue(ok)
        self.assertEqual(store["enabled-extensions"], ["a@b", oled.PANELSHIFT_UUID])
        ok, store = self._run(False, ["a@b", oled.PANELSHIFT_UUID])
        self.assertEqual(store["enabled-extensions"], ["a@b"])
        self.assertIn(oled.PANELSHIFT_UUID, store["disabled-extensions"])

    def test_enabling_twice_keeps_one_entry(self):
        _ok, store = self._run(True, [oled.PANELSHIFT_UUID])
        self.assertEqual(store["enabled-extensions"].count(oled.PANELSHIFT_UUID), 1)

    def test_status_is_honest(self):
        with mock.patch.object(oled, "panel_shift_state", return_value="active"):
            text = oled.protection_status({"protect": False})
        self.assertIn("oberen Leiste", text)
        self.assertIn("nicht verfügbar", text)        # native Funktionen ehrlich ausgewiesen
        with mock.patch.object(oled, "panel_shift_state", return_value="inactive"):
            self.assertIn("Keine Software-Schutzfunktion", oled.protection_status({}))

    def test_extension_moves_only_top_bar_boxes(self):
        js = (Path(__file__).resolve().parents[1] / "data" / "gnome-extension" / oled.PANELSHIFT_UUID
              / "extension.js").read_text()
        self.assertNotIn("uiGroup", js.replace("Main.layoutManager.uiGroup", ""))
        self.assertIn("_leftBox", js)
        self.assertIn("/ scale", js)                  # ganze physische Pixel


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


class LegacyPixelShift(unittest.TestCase):
    """Pixel Shift was removed; an old install must be taken out of GNOME's enabled extensions."""

    def _run(self, enabled):
        shell = mock.Mock()
        shell.get_strv.return_value = list(enabled)
        with mock.patch.object(oled, "is_gnome", return_value=True), \
                mock.patch.object(oled, "_settings", return_value=shell), \
                mock.patch.object(oled.Gio, "bus_get_sync"):
            changed = oled.remove_legacy_pixel_shift()
        return changed, shell

    def test_old_extension_is_removed(self):
        changed, shell = self._run(["dash-to-dock@micxgx.gmail.com", oled.LEGACY_EXTENSION_UUID])
        self.assertTrue(changed)
        shell.set_strv.assert_called_once_with("enabled-extensions", ["dash-to-dock@micxgx.gmail.com"])

    def test_nothing_to_do(self):
        changed, shell = self._run(["dash-to-dock@micxgx.gmail.com"])
        self.assertFalse(changed)
        shell.set_strv.assert_not_called()


if __name__ == "__main__":
    unittest.main()
