"""Qt widgets in the G-Helper / Avocontrol look."""
import re
import sys
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QHBoxLayout, QLabel, QSizePolicy, QToolButton, QWidget

FORE = "#F0F0F0"
COLORS = {"eco": "#06B48A", "standard": "#3AAEEF", "turbo": "#FF2020", "custom": "#FF8000",
          "gray": "#A8A8A8", "chart_bg": "#232323", "chart_grid": "#464646", "avocado": "#6DB33F"}


def resource_dirs():
    here = Path(__file__).resolve().parent
    dirs = [here / "icons", here.parent.parent / "avocontrol" / "icons"]
    if getattr(sys, "_MEIPASS", None):
        dirs.insert(0, Path(sys._MEIPASS) / "avocontrol_win" / "icons")
    return dirs


def logo_svg_path():
    here = Path(__file__).resolve().parent
    for p in ([Path(sys._MEIPASS) / "avocontrol_win" / "io.github.breitmann177.Avocontrol.svg"] if getattr(sys, "_MEIPASS", None) else []) + \
             [here / "logo.svg", here.parent.parent / "data" / "io.github.breitmann177.Avocontrol.svg"]:
        if p.exists():
            return p
    return None


_icon_cache = {}


def tinted_icon(name, color=FORE, size=32):
    key = (name, color, size)
    if key in _icon_cache:
        return _icon_cache[key]
    pm = QPixmap()
    for d in resource_dirs():
        if (d / f"{name}.png").exists() and pm.load(str(d / f"{name}.png")):
            break
    if pm.isNull():
        icon = QIcon()
    else:
        pm = pm.scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        out = QPixmap(pm.size())
        out.fill(Qt.transparent)
        p = QPainter(out)
        p.drawPixmap(0, 0, pm)
        p.setCompositionMode(QPainter.CompositionMode_SourceIn)
        p.fillRect(out.rect(), QColor(color))
        p.end()
        icon = QIcon(out)
    _icon_cache[key] = icon
    return icon


RECT_RE = re.compile(r'<rect\s+([^>]*)/>')
ATTR_RE = re.compile(r'(\w+)="([^"]*)"')


def logo_rects(svg_text):
    """The avocado logo is pixel art made of <rect> elements: → [(x, y, w, h, rx, fill)]."""
    rects = []
    for m in RECT_RE.finditer(svg_text):
        a = dict(ATTR_RE.findall(m.group(1)))
        try:
            rects.append((float(a["x"]), float(a["y"]), float(a["width"]), float(a["height"]),
                          float(a.get("rx", 0)), a.get("fill", "#000000")))
        except (KeyError, ValueError):
            continue
    return rects


def logo_pixmap(size=64):
    path = logo_svg_path()
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    if path is None:
        return pm
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing, False)
    scale = size / 32
    for x, y, w, h, rx, fill in logo_rects(path.read_text(encoding="utf-8")):
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(fill))
        r = QRectF(x * scale, y * scale, w * scale, h * scale)
        if rx:
            p.setRenderHint(QPainter.Antialiasing, True)
            p.drawRoundedRect(r, rx * scale, rx * scale)
            p.setRenderHint(QPainter.Antialiasing, False)
        else:
            p.drawRect(r)
    p.end()
    return pm


def app_icon():
    icon = QIcon()
    for s in (16, 24, 32, 48, 64, 128, 256):
        icon.addPixmap(logo_pixmap(s))
    return icon


STYLE = """
QWidget#root, QDialog { background: #1C1C1C; color: #F0F0F0; }
QWidget { font-family: "Segoe UI", "Inter", sans-serif; font-size: 13px; color: #F0F0F0; }
QLabel[role="title"] { font-weight: 700; }
QLabel[role="dim"] { color: #A8A8A8; }
QLabel[role="warn"] { color: #FFB020; }
QToolButton[tile="true"] {
  background: #2E2E2E; border: 1px solid #2A2A2A; border-top-color: #3F3F3F; border-radius: 5px;
  padding: 4px 2px; min-height: 58px;
}
QToolButton[tile="true"][secondary="true"] { background: #242424; }
QToolButton[tile="true"][short="true"] { min-height: 30px; }
QToolButton[tile="true"]:hover { background: #363636; }
QToolButton[tile="true"]:disabled { color: #808080; background: #262626; }
QToolButton[tile="true"]:checked { border-width: 2px; padding: 3px 1px; }
QToolButton[tile="true"][accent="eco"]:checked { border-color: #06B48A; }
QToolButton[tile="true"][accent="standard"]:checked { border-color: #3AAEEF; }
QToolButton[tile="true"][accent="turbo"]:checked { border-color: #FF2020; }
QToolButton[tile="true"][accent="custom"]:checked { border-color: #FF8000; }
QToolButton[tile="true"][busy="true"] { border: 2px dashed #A8A8A8; }
QPushButton {
  background: #2E2E2E; border: 1px solid #2A2A2A; border-top-color: #3F3F3F; border-radius: 4px;
  padding: 5px 10px;
}
QPushButton:hover { background: #363636; }
QPushButton:disabled { color: #808080; }
QComboBox {
  background: #2E2E2E; border: 1px solid #3A3A3A; border-radius: 4px; padding: 4px 8px; min-height: 18px;
}
QComboBox QAbstractItemView { background: #262626; selection-background-color: #3F3F3F; }
QCheckBox::indicator { width: 15px; height: 15px; border: 1px solid #6A6A6A; border-radius: 3px; background: #262626; }
QCheckBox::indicator:checked { background: #3AAEEF; border-color: #3AAEEF; }
QSlider::groove:horizontal { height: 4px; background: #464646; border-radius: 2px; }
QSlider::sub-page:horizontal { background: #3AAEEF; border-radius: 2px; }
QSlider::handle:horizontal { background: #F0F0F0; width: 14px; margin: -6px 0; border-radius: 7px; }
QFrame[role="banner"] { background: #3A2A10; border: 1px solid #6A4A10; border-radius: 4px; }
QMenu { background: #262626; border: 1px solid #3A3A3A; }
QMenu::item { padding: 5px 18px; }
QMenu::item:selected { background: #3F3F3F; }
QMenu::item:checked { color: #6DB33F; }
"""


class Tile(QToolButton):
    def __init__(self, text, icon_name, accent, secondary=False, short=False):
        super().__init__()
        self.setText(text)
        self.setProperty("tile", True)
        self.setProperty("secondary", secondary)
        self.setProperty("short", short)
        self.setProperty("busy", False)
        self.setCheckable(True)
        self.set_accent(accent)
        self.icon_name = icon_name
        if icon_name:
            self.setIcon(tinted_icon(icon_name))
            self.setIconSize(QSize(24, 24))
        self.setToolButtonStyle(Qt.ToolButtonTextUnderIcon if not short else Qt.ToolButtonTextOnly)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setCursor(Qt.PointingHandCursor)

    def set_accent(self, accent):
        self.setProperty("accent", accent)
        self._restyle()

    def set_busy(self, busy):
        self.setProperty("busy", bool(busy))
        self._restyle()

    def _restyle(self):
        self.style().unpolish(self)
        self.style().polish(self)


def section_header(icon_name, title):
    """→ (row widget, title label, right label)."""
    row = QWidget()
    lay = QHBoxLayout(row)
    lay.setContentsMargins(2, 8, 2, 2)
    ic = QLabel()
    ic.setPixmap(tinted_icon(icon_name, size=16).pixmap(16, 16))
    t = QLabel(title)
    t.setProperty("role", "title")
    right = QLabel("")
    right.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
    lay.addWidget(ic)
    lay.addWidget(t)
    lay.addStretch(1)
    lay.addWidget(right)
    return row, t, right


class CurveChart(QWidget):
    """Fan curve editor: 8 draggable points, x = temperature (°C), y = speed (RPM)."""
    changed = Signal()

    T_MIN, T_MAX = 20, 110

    def __init__(self, title, max_rpm, color=COLORS["standard"]):
        super().__init__()
        self.title = title
        self.max_rpm = max_rpm
        self.color = QColor(color)
        self.points = [[30, 0]] * 8
        self.factory = None
        self.drag = None
        self.snap = True
        self.setMinimumSize(420, 190)
        self.setMouseTracking(True)

    def set_points(self, pts, factory=None):
        self.points = [list(p) for p in pts]
        self.factory = [list(p) for p in factory] if factory else None
        self.update()

    def _area(self):
        return QRectF(44, 24, self.width() - 70, self.height() - 50)

    def _to_px(self, t, rpm):
        a = self._area()
        x = a.left() + (t - self.T_MIN) / (self.T_MAX - self.T_MIN) * a.width()
        y = a.bottom() - rpm / self.max_rpm * a.height()
        return QPointF(x, y)

    def _from_px(self, pos):
        a = self._area()
        t = self.T_MIN + (pos.x() - a.left()) / a.width() * (self.T_MAX - self.T_MIN)
        rpm = (a.bottom() - pos.y()) / a.height() * self.max_rpm
        if self.snap:
            t = round(t)
            rpm = round(rpm / 100) * 100
        return max(self.T_MIN, min(self.T_MAX, int(t))), max(0, min(self.max_rpm, int(rpm)))

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor(COLORS["chart_bg"]))
        a = self._area()
        f = QFont(self.font())
        f.setPointSizeF(8.5)
        p.setFont(f)
        p.setPen(QColor(FORE))
        p.drawText(QRectF(0, 2, self.width(), 18), Qt.AlignHCenter, self.title)
        grid = QPen(QColor(COLORS["chart_grid"]))
        for t in range(self.T_MIN, self.T_MAX + 1, 10):
            pt = self._to_px(t, 0)
            p.setPen(grid)
            p.drawLine(QPointF(pt.x(), a.top()), QPointF(pt.x(), a.bottom()))
            p.setPen(QColor(COLORS["gray"]))
            p.drawText(QRectF(pt.x() - 20, a.bottom() + 4, 40, 14), Qt.AlignHCenter, f"{t}°C")
        for i in range(0, 5):
            rpm = self.max_rpm * i / 4
            pt = self._to_px(self.T_MIN, rpm)
            p.setPen(grid)
            p.drawLine(QPointF(a.left(), pt.y()), QPointF(a.right(), pt.y()))
            p.setPen(QColor(COLORS["gray"]))
            p.drawText(QRectF(0, pt.y() - 7, 40, 14), Qt.AlignRight | Qt.AlignVCenter, f"{int(rpm)}")
        if self.factory:
            path = QPainterPath()
            for i, (t, r) in enumerate(self.factory):
                (path.moveTo if i == 0 else path.lineTo)(self._to_px(t, r))
            pen = QPen(QColor(COLORS["gray"]), 1, Qt.DashLine)
            p.setPen(pen)
            p.setBrush(Qt.NoBrush)
            p.drawPath(path)
        path = QPainterPath()
        for i, (t, r) in enumerate(self.points):
            (path.moveTo if i == 0 else path.lineTo)(self._to_px(t, r))
        p.setPen(QPen(self.color, 2))
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)
        p.setBrush(self.color)
        for i, (t, r) in enumerate(self.points):
            c = self._to_px(t, r)
            p.setPen(QPen(QColor(FORE), 1.5 if i == self.drag else 0))
            p.drawEllipse(c, 5, 5)
        p.end()

    def mousePressEvent(self, e):
        pos = e.position()
        best, dist = None, 14 ** 2
        for i, (t, r) in enumerate(self.points):
            c = self._to_px(t, r)
            d = (c.x() - pos.x()) ** 2 + (c.y() - pos.y()) ** 2
            if d < dist:
                best, dist = i, d
        self.drag = best
        self.update()

    def mouseMoveEvent(self, e):
        if self.drag is None:
            return
        t, r = self._from_px(e.position())
        i = self.drag
        lo = self.points[i - 1][0] + 1 if i > 0 else self.T_MIN
        hi = self.points[i + 1][0] - 1 if i < 7 else self.T_MAX
        t = max(lo, min(hi, t))
        self.points[i] = [t, r]
        # speeds never fall with rising temperature
        for j in range(i + 1, 8):
            self.points[j][1] = max(self.points[j][1], r)
        for j in range(0, i):
            self.points[j][1] = min(self.points[j][1], r)
        self.update()

    def mouseReleaseEvent(self, _e):
        if self.drag is not None:
            self.drag = None
            self.update()
            self.changed.emit()
