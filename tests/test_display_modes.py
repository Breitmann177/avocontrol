"""Darstellungsmodi: Tonkurven ohne Detailverlust, alte Modi unverändert (keine Anzeige nötig)."""
import math
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from avocontrol import display  # noqa: E402


def old_build_ramps(size, dim_pct, splendid, temp):
    """Stand vor der Erweiterung (Commit 7216751) – Referenz für unveränderte Modi."""
    dim = max(0.10, min(1.0, dim_pct / 100))
    wr, wg, wb = display.EYECARE if splendid == "Eyecare" else display.COLOR_TEMPS.get(temp, (1, 1, 1))
    ramps = ([], [], [])
    for i in range(size):
        v = i / (size - 1)
        if splendid == "Vivid":
            v = min(1.0, max(0.0, v - 0.05 * math.sin(2 * math.pi * v)))
        for ch, w in zip(ramps, (wr, wg, wb)):
            ch.append(int(min(1.0, v * w * dim) * 65535))
    return ramps


class Modes(unittest.TestCase):
    def test_existing_modes_unchanged(self):
        for mode in ("Default", "Vivid", "Manual", "Eyecare"):
            for temp in display.TEMPS:
                for dim in (100, 70, 30):
                    self.assertEqual(display.build_ramps(256, dim, mode, temp),
                                     old_build_ramps(256, dim, mode, temp), (mode, temp, dim))

    def test_black_and_white_fixed_and_monotonic(self):
        for mode in display.SPLENDID:
            vals = [display.tone(mode, i / 1023) for i in range(1024)]
            self.assertAlmostEqual(vals[0], 0.0, places=6, msg=mode)
            self.assertAlmostEqual(vals[-1], 1.0, places=6, msg=mode)
            self.assertTrue(all(b >= a for a, b in zip(vals, vals[1:])), mode)

    def test_no_crushed_shadows_or_clipped_highlights(self):
        # benachbarte 1-%-Stufen in 0–10 % und 90–100 % bleiben mindestens 0,5 % auseinander
        for mode in display.SPLENDID:
            for lo, hi in ((0, 10), (90, 100)):
                vals = [display.tone(mode, p / 100) for p in range(lo, hi + 1)]
                gaps = [b - a for a, b in zip(vals, vals[1:])]
                self.assertGreater(min(gaps), 0.005, (mode, lo, [round(g, 4) for g in gaps]))

    def test_mode_character(self):
        t = display.tone
        self.assertGreater(t("Competitive", 0.05), 0.05 * 1.5)   # Schatten deutlich heller
        self.assertLess(t("Cinema", 0.5), 0.5)                   # Kino: tiefere Mitten
        self.assertLess(t("OLEDPremium", 0.25), 0.25)            # Premium: mehr Kontrast …
        self.assertGreater(t("OLEDPremium", 0.75), 0.75)         # … in beide Richtungen
        self.assertEqual(display.build_ramps(16, 100, "Natural", "Warm"),
                         display.build_ramps(16, 100, "Default", "Neutral"))   # Natürlich = neutral

    def test_all_modes_have_labels(self):
        from avocontrol.ui_main import SPLENDID_LABELS
        for mode in display.SPLENDID + ["Manual"]:
            self.assertIn(mode, SPLENDID_LABELS)


if __name__ == "__main__":
    unittest.main()
