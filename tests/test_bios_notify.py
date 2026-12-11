"""Neues ASUS-BIOS: Versionsanzeige rot und genau eine Meldung je BIOS-Version (wie der G-Helper-Hinweis)."""
import os
import sys
import unittest
from types import SimpleNamespace

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

try:
    from avocontrol.app import GHelperApp as App
except Exception:                     # noqa: BLE001 – ohne GTK (z. B. minimale CI) überspringen
    App = None


class FakeCfg(dict):
    def __setitem__(self, key, value):
        super().__setitem__(key, dict(value))


@unittest.skipIf(App is None, "GTK/libadwaita nicht verfügbar")
class BiosNotify(unittest.TestCase):
    def make(self):
        sent, marked = [], []
        fake = SimpleNamespace(
            cfg=FakeCfg(updates={"auto": True, "skip_version": ""}),
            main=SimpleNamespace(set_update_available=marked.append),
            send_notification=lambda nid, n: sent.append(nid))
        return fake, sent, marked

    def test_new_bios_notifies_once_per_version(self):
        fake, sent, marked = self.make()
        res = {"model": "GU606AP", "installed": "304",
               "bios": {"latest": "305", "date": "2027/01/10", "url": "https://example.invalid", "new": True}}
        App._bios_checked(fake, res)
        App._bios_checked(fake, res)          # nächster 12-Stunden-Check: keine zweite Meldung
        self.assertEqual(sent, ["avocontrol-bios"])
        self.assertEqual(marked, [True, True])
        self.assertEqual(fake.cfg["updates"]["bios_notified"], "305")
        res["bios"]["latest"] = "306"
        App._bios_checked(fake, res)
        self.assertEqual(sent, ["avocontrol-bios", "avocontrol-bios"])

    def test_current_bios_offline_or_no_asus_stays_quiet(self):
        fake, sent, marked = self.make()
        for res in (None, Exception("offline"), {"bios": None},
                    {"model": "GU606AP", "installed": "304", "bios": {"latest": "304", "new": False}}):
            App._bios_checked(fake, res)
        self.assertEqual((sent, marked), ([], []))


if __name__ == "__main__":
    unittest.main()
