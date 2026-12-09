"""Bildschirm unter Windows: flackerfreies Dimmen, Darstellungsmodus und Farbtemperatur über
Gamma-Rampen (SetDeviceGammaRamp – dieselben Tonkurven wie die Linux-Ausgabe, avocontrol/display.py)
und Farbraum über die ASUS-ICC-Profile (ColorProfileAddDisplayAssociation, nur für diesen Benutzer).
"""
import math

from . import winapi

# Weißpunkt relativ zu D65 (Schwarzkörper-Näherung, normiert auf 6500 K)
COLOR_TEMPS = {
    "Cold": (0.94, 0.97, 1.00),      # ≈ 7000 K
    "Neutral": (1.00, 1.00, 1.00),   # 6500 K
    "Warm": (1.00, 0.93, 0.85),      # ≈ 5500 K
}
EYECARE = (1.00, 0.86, 0.70)         # ≈ 4500 K

SPLENDID = ["Default", "OLEDPremium", "Natural", "Vivid", "Cinema", "Gaming", "Competitive", "Eyecare"]
TEMPS = ["Cold", "Neutral", "Warm"]
GAMUTS = ["DCIP3", "sRGB", "Native", "Display P3"]


# Tonkurven als Stützpunkte (Eingang, Ausgang), monoton interpoliert. Alle Kurven gehen durch
# (0,0) und (1,1): Schwarz bleibt Schwarz, Weiß bleibt Weiß. Gleiche Kurve für alle drei Kanäle –
# eine Kurve pro Kanal ändert Kontrast und Helligkeitsverteilung, nicht die Farbsättigung.
TONE_POINTS = {
    # kräftiger Kontrast mit geschützten Schatten und weicher Schulter in den Lichtern
    "OLEDPremium": ((0, 0), (0.04, 0.036), (0.15, 0.128), (0.35, 0.325), (0.5, 0.5),
                    (0.7, 0.735), (0.88, 0.91), (1, 1)),
    # Kino: Mitten etwas tiefer (in Richtung Gamma 2,4 nach BT.1886), Schatten bleiben unterscheidbar
    "Cinema": ((0, 0), (0.05, 0.042), (0.2, 0.177), (0.5, 0.47), (0.8, 0.785), (1, 1)),
    # Gaming: leichter Kontrast, Mitten minimal angehoben für Detailzeichnung
    "Gaming": ((0, 0), (0.05, 0.05), (0.2, 0.2), (0.5, 0.515), (0.75, 0.775), (0.9, 0.915), (1, 1)),
    # Competitive: dunkle Bereiche deutlich angehoben (Gegner im Schatten), Lichter unverändert
    "Competitive": ((0, 0), (0.03, 0.06), (0.1, 0.16), (0.25, 0.33), (0.5, 0.57), (0.8, 0.83), (1, 1)),
}


def _pchip(points):
    """Monotone kubische Interpolation (Fritsch-Carlson) → Funktion v ↦ Ausgang."""
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    n = len(xs)
    h = [xs[i + 1] - xs[i] for i in range(n - 1)]
    d = [(ys[i + 1] - ys[i]) / h[i] for i in range(n - 1)]
    m = [d[0]] + [0.0] * (n - 2) + [d[-1]]
    for i in range(1, n - 1):
        if d[i - 1] * d[i] <= 0:
            m[i] = 0.0
        else:
            w1, w2 = 2 * h[i] + h[i - 1], h[i] + 2 * h[i - 1]
            m[i] = (w1 + w2) / (w1 / d[i - 1] + w2 / d[i])

    def f(v):
        if v <= xs[0]:
            return ys[0]
        if v >= xs[-1]:
            return ys[-1]
        i = max(k for k in range(n - 1) if xs[k] <= v)
        t = (v - xs[i]) / h[i]
        h00, h10 = 2 * t ** 3 - 3 * t ** 2 + 1, t ** 3 - 2 * t ** 2 + t
        h01, h11 = -2 * t ** 3 + 3 * t ** 2, t ** 3 - t ** 2
        return h00 * ys[i] + h10 * h[i] * m[i] + h01 * ys[i + 1] + h11 * h[i] * m[i + 1]
    return f


_TONE = {k: _pchip(v) for k, v in TONE_POINTS.items()}


def tone(splendid, v):
    """Tonkurve des Modus für den Eingang v (0…1)."""
    if splendid == "Vivid":
        return min(1.0, max(0.0, v - 0.05 * math.sin(2 * math.pi * v)))  # leichte S-Kurve (wie bisher)
    f = _TONE.get(splendid)
    return min(1.0, max(0.0, f(v))) if f else v      # Default/Natural/Manual/Eyecare: unverändert


def build_ramps(size, dim_pct, splendid, temp):
    dim = max(0.10, min(1.0, dim_pct / 100))
    if splendid == "Eyecare":
        wr, wg, wb = EYECARE
    elif splendid == "Natural":
        wr, wg, wb = COLOR_TEMPS["Neutral"]          # Natürlich: immer neutraler Weißpunkt (D65)
    else:
        wr, wg, wb = COLOR_TEMPS.get(temp, (1, 1, 1))
    ramps = ([], [], [])
    for i in range(size):
        v = tone(splendid, i / (size - 1))
        for ch, w in zip(ramps, (wr, wg, wb)):
            ch.append(int(min(1.0, v * w * dim) * 65535))
    return ramps


# --------------------------------------------------------------------------- Windows
class Display:
    """Gamma und Farbprofil des eingebauten Panels."""

    def __init__(self):
        self._wanted = None          # (dim, splendid, temp) zuletzt gesetzt
        self._ramps = None
        self.limited = False         # Windows hat starkes Dimmen abgelehnt (GdiIcmGammaRange fehlt)

    def set_color(self, dim_pct, splendid, temp):
        """→ (ok, msg). Lehnt Windows die Rampe ab (Dimmen unter ~50 % ohne Freigabe), wird die
        stärkste erlaubte Stufe gesetzt und ``limited`` gemeldet."""
        name = winapi.internal_display()
        if not name:
            return False, "internal display not found"
        ramps = build_ramps(256, dim_pct, splendid, temp)
        if winapi.set_gamma(name, ramps):
            self._wanted, self._ramps, self.limited = (dim_pct, splendid, temp), ramps, False
            return True, f"{dim_pct}%"
        # schrittweise heller, bis Windows die Rampe annimmt
        for d in range(int(dim_pct) + 5, 101, 5):
            ramps = build_ramps(256, d, splendid, temp)
            if winapi.set_gamma(name, ramps):
                self._wanted, self._ramps, self.limited = (dim_pct, splendid, temp), ramps, True
                return True, f"{d}%"
        return False, "SetDeviceGammaRamp"

    def gamma_drifted(self):
        """True, wenn jemand (Nachtmodus, Treiber, Standby) unsere Rampe überschrieben hat."""
        if self._ramps is None:
            return False
        name = winapi.internal_display()
        cur = winapi.get_gamma(name) if name else None
        if not cur:
            return False
        mid = 192
        return abs(cur[0][mid] - self._ramps[0][mid]) > 300 or abs(cur[2][mid] - self._ramps[2][mid]) > 300

    @staticmethod
    def set_gamut(gamut):
        """→ (ok, msg). ASUS-Profil des Farbraums als Standardprofil des Panels (nur dieser Benutzer)."""
        return winapi.set_gamut_profile(gamut)
