"""OLED-Pflege unter Windows – Schonbildschirm wie avocontrol/oled.py (Linux).

Schwarzer Grund mit einer sehr dunklen, weichen Welle, die langsam über das Bild wandert
(eine Runde in 40 s), höchstens 12 % Helligkeit, keine Farben, kein Blinken, 10 Bilder/s.
Taste, Klick oder Mausbewegung bricht ab; nach 2 Minuten geht der Bildschirm aus.
"""
import math
import time

from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QCursor, QPainter
from PySide6.QtWidgets import QLabel, QWidget

from . import winapi
from .i18n import _

REFRESH_SECONDS = 120
REFRESH_MAX_LEVEL = 0.12
REFRESH_FPS = 10
REFRESH_BANDS = 48


def refresh_frame(t, w, h):
    """Muster zum Zeitpunkt t → Liste von (r, g, b, x, y, breite, höhe), wie unter Linux."""
    rects = [(0, 0, 0, 0, 0, w, h)]
    band = max(1, math.ceil(w / REFRESH_BANDS))
    for i in range(REFRESH_BANDS):
        x = i * band
        if x >= w:
            break
        phase = (x + band / 2) / w - t / 40.0
        level = REFRESH_MAX_LEVEL * (1 + math.sin(2 * math.pi * phase)) / 2
        if level > 0.004:
            rects.append((level, level, level, x, 0, min(band, w - x), h))
    return rects


def protection_status(cfg_oled):
    parts = []
    if cfg_oled.get("protect"):
        parts.append(_("OLED-Schutz-Einstellungen aktiv"))
    if not parts:
        parts.append(_("Keine Software-Schutzfunktion aktiv"))
    parts.append(_("Native Panel-Funktionen: MyASUS → OLED Care"))
    return " · ".join(parts)


class PixelRefreshWindow(QWidget):
    def __init__(self, on_done=None, seconds=REFRESH_SECONDS):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.on_done, self.seconds = on_done, seconds
        self.start = time.monotonic()
        self.finished = False
        self.setCursor(QCursor(Qt.BlankCursor))
        self.setMouseTracking(True)
        self._origin = None
        self.hint = QLabel(_("Schonbildschirm läuft (2 Minuten), danach geht der Bildschirm aus. "
                             "Taste, Klick oder Mausbewegung bricht ab."), self)
        self.hint.setStyleSheet("background: rgba(0,0,0,190); color: #f0f0f0; padding: 10px 18px; border-radius: 10px;")
        self.hint.adjustSize()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(1000 // REFRESH_FPS)
        QTimer.singleShot(5000, self.hint.hide)
        scr = self.screen().geometry() if self.screen() else None
        if scr is not None:
            self.setGeometry(scr)
        self.showFullScreen()
        self.activateWindow()
        self.grabKeyboard()

    def resizeEvent(self, e):           # noqa: N802
        self.hint.move((self.width() - self.hint.width()) // 2, self.height() - self.hint.height() - 40)
        super().resizeEvent(e)

    def _tick(self):
        if time.monotonic() - self.start >= self.seconds:
            self.stop(True)
            return
        self.update()

    def paintEvent(self, _e):           # noqa: N802
        p = QPainter(self)
        for r, g, b, x, y, w, h in refresh_frame(time.monotonic() - self.start, self.width(), self.height()):
            p.fillRect(QRectF(x, y, w, h), QColor.fromRgbF(r, g, b))
        p.end()

    def keyPressEvent(self, _e):        # noqa: N802
        self.stop(False)

    def mousePressEvent(self, _e):      # noqa: N802
        self.stop(False)

    def mouseMoveEvent(self, e):        # noqa: N802
        pos = e.position()
        if self._origin is None:
            self._origin = pos
        elif abs(pos.x() - self._origin.x()) + abs(pos.y() - self._origin.y()) > 12:
            self.stop(False)

    def stop(self, completed):
        if self.finished:
            return
        self.finished = True
        self.timer.stop()
        self.releaseKeyboard()
        self.close()
        if completed:
            QTimer.singleShot(500, winapi.display_off)
        if self.on_done:
            self.on_done(completed)
