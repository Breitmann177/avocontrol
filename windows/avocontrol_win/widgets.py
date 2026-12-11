"""Qt-Widgets im Avocontrol-/G-Helper-Stil – Nachbau von avocontrol/widgets.py und avocontrol/style.css.

Farben und Maße stammen 1:1 aus style.css (GTK4). GTK rechnet min-height ohne Rahmen und
Innenabstand; die Höhen hier sind deshalb die sichtbaren Gesamthöhen der GTK-Elemente
(z. B. Kachel 60 + 2·2 Innenabstand + 2·1 Rahmen = 66 px).
"""
import math
import sys
from pathlib import Path

from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (QColor, QCursor, QFont, QFontMetrics, QIcon, QImage, QPainter, QPainterPath, QPen,
                           QPixmap)
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QCheckBox, QComboBox, QDialog, QFrame, QHBoxLayout,
                               QLabel, QLineEdit, QListView, QPushButton, QSizePolicy, QSlider, QStyle,
                               QStyledItemDelegate, QVBoxLayout, QWidget)

# RForm.cs / style.css
FORM_BACK = "#1C1C1C"
FORE_MAIN = "#F0F0F0"
BUTTON_MAIN = "#2E2E2E"
BUTTON_SECOND = "#242424"
BORDER_MAIN = "#373737"
BORDER_SECOND = "#2A2A2A"
DIM = "#A8A8A8"
COLORS = {
    "eco": "#06B48A", "standard": "#3AAEEF", "turbo": "#FF2020", "custom": "#FF8000",
    "gray": "#A8A8A8", "chart_bg": "#232323", "chart_grid": "#464646",
}
ACTIVE_TOP = {"eco": "#2BBF9C", "standard": "#58BAF1", "turbo": "#FF4141", "custom": "#FF9326", "gray": "#B9B9B9"}
FONT_FAMILY = "Segoe UI"
FONT_PX = 12


def font(px=FONT_PX, bold=False):
    f = QFont(FONT_FAMILY)
    f.setPixelSize(px)
    f.setBold(bold)
    f.setHintingPreference(QFont.PreferNoHinting)
    return f


# --------------------------------------------------------------------------- Ressourcen
def resource_dirs():
    here = Path(__file__).resolve().parent
    dirs = [here / "icons", here.parent.parent / "avocontrol" / "icons"]
    if getattr(sys, "_MEIPASS", None):
        dirs.insert(0, Path(sys._MEIPASS) / "avocontrol_win" / "icons")
    return dirs


def logo_svg_path():
    here = Path(__file__).resolve().parent
    cands = []
    if getattr(sys, "_MEIPASS", None):
        cands.append(Path(sys._MEIPASS) / "avocontrol_win" / "io.github.breitmann177.Avocontrol.svg")
    cands += [here / "logo.svg", here.parent.parent / "data" / "io.github.breitmann177.Avocontrol.svg"]
    return next((p for p in cands if p.exists()), None)


def _icon_file(name):
    for d in resource_dirs():
        p = d / f"{name}.png"
        if p.exists():
            return p
    return None


_tint_cache = {}


def tinted_pixmap(name, size=16, color=FORE_MAIN, opacity=1.0):
    """Original-Icon laden und wie ControlHelper.AdjustImage einfärben (RGB = Farbe, Alpha bleibt)."""
    dpr = QApplication.instance().devicePixelRatio() if QApplication.instance() else 1.0
    key = (name, size, color, opacity, dpr)
    if key in _tint_cache:
        return _tint_cache[key]
    path = _icon_file(name)
    px = round(size * dpr)
    out = QPixmap(px, px)
    out.fill(Qt.transparent)
    if path is not None:
        src = QImage(str(path)).scaled(px, px, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        p = QPainter(out)
        p.setOpacity(opacity)
        p.drawImage(0, 0, src)
        p.setCompositionMode(QPainter.CompositionMode_SourceIn)
        p.fillRect(out.rect(), QColor(color))
        p.end()
    out.setDevicePixelRatio(dpr)
    _tint_cache[key] = out
    return out


def icon(name, size=16, color=FORE_MAIN):
    lb = QLabel()
    lb.setPixmap(tinted_pixmap(name, size, color))
    lb.setFixedSize(size, size)
    lb.setAttribute(Qt.WA_TransparentForMouseEvents)
    lb.setStyleSheet("background: transparent;")
    lb._icon = (name, size, color)
    return lb


def logo_rects(svg_text):
    """Das Avocado-Logo ist Pixel-Art aus <rect>-Elementen → [(x, y, w, h, rx, fill)]."""
    import re
    rects = []
    for m in re.finditer(r'<rect\s+([^>]*)/>', svg_text):
        a = dict(re.findall(r'(\w+)="([^"]*)"', m.group(1)))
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
    ic = QIcon()
    for s in (16, 20, 24, 32, 40, 48, 64, 128, 256):
        ic.addPixmap(logo_pixmap(s))
    return ic


# --------------------------------------------------------------------------- Stylesheet
STYLE = f"""
* {{ font-family: "{FONT_FAMILY}"; font-size: {FONT_PX}px; color: {FORE_MAIN}; }}
QWidget#ghRoot, QDialog#ghRoot, QScrollArea#ghRoot > QWidget > QWidget {{ background: {FORM_BACK}; }}
QLabel {{ background: transparent; }}
QLabel[gh="title"] {{ font-weight: 700; }}
QLabel[gh="dim"] {{ color: {DIM}; }}
QLabel[gh="version"] {{ color: {DIM}; text-decoration: underline; }}
QLabel[gh="version-update"] {{ color: #FF2020; text-decoration: underline; }}
QLabel[gh="ok"] {{ color: #06B48A; font-weight: 700; }}
QLabel[gh="new"] {{ color: #FF2020; font-weight: 700; }}
QLabel[gh="caption"] {{ color: {DIM}; font-size: 11px; }}
QToolTip {{ background: #2E2E2E; color: {FORE_MAIN}; border: 1px solid {BORDER_MAIN}; padding: 4px 6px; }}
QLineEdit {{ background: {BUTTON_MAIN}; color: {FORE_MAIN}; border: 1px solid {BORDER_MAIN}; border-radius: 5px;
            min-height: 26px; padding: 0 6px; selection-background-color: #3AAEEF; }}
QLineEdit:disabled {{ color: #808080; background: #262626; }}
QScrollArea {{ border: none; background: {FORM_BACK}; }}
QScrollBar:vertical {{ background: transparent; width: 8px; margin: 0; }}
QScrollBar::handle:vertical {{ background: #4A4A4A; border-radius: 4px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: #5A5A5A; }}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{ height: 0; background: none; }}
QMenu {{ background: {BUTTON_MAIN}; border: 1px solid {BORDER_MAIN}; border-radius: 5px; padding: 4px; }}
QMenu::item {{ padding: 6px 22px 6px 22px; border-radius: 4px; }}
QMenu::item:selected {{ background: #3AAEEF; color: #FFFFFF; }}
QMenu::separator {{ height: 1px; background: {BORDER_MAIN}; margin: 4px 6px; }}
QMenu::indicator {{ width: 12px; height: 12px; left: 6px; }}
QListView#ghDropList {{ background: {BUTTON_MAIN}; border: 1px solid {BORDER_MAIN}; border-radius: 5px;
                       outline: none; padding: 4px; }}
QColorDialog, QColorDialog QWidget {{ background: {FORM_BACK}; }}
QColorDialog QPushButton {{ background: {BUTTON_MAIN}; border: 1px solid {BORDER_MAIN}; border-radius: 5px;
                           padding: 5px 12px; }}
QColorDialog QLineEdit, QColorDialog QSpinBox {{ background: {BUTTON_MAIN}; border: 1px solid {BORDER_MAIN}; }}
"""


def set_role(w, role):
    w.setProperty("gh", role)
    w.style().unpolish(w)
    w.style().polish(w)


def label(text, css=None, wrap=False, align=Qt.AlignLeft | Qt.AlignVCenter):
    lb = QLabel(text)
    lb.setAlignment(align)
    lb.setWordWrap(wrap)
    if css:
        role = {"gh-section-title": "title", "gh-dim-label": "dim", "gh-section-right": None, "gh-value": None,
                "gh-status-ok": "ok", "gh-status-new": "new", "caption": "caption"}.get(css, css)
        if role:
            lb.setProperty("gh", role)
    return lb


def hbox(parent=None, spacing=0, margins=(0, 0, 0, 0)):
    lay = QHBoxLayout(parent)
    lay.setSpacing(spacing)
    lay.setContentsMargins(*margins)
    return lay


def vbox(parent=None, spacing=0, margins=(0, 0, 0, 0)):
    lay = QVBoxLayout(parent)
    lay.setSpacing(spacing)
    lay.setContentsMargins(*margins)
    return lay


def _blend(base, color, alpha):
    b, c = QColor(base), QColor(color)
    return QColor(round(b.red() + (c.red() - b.red()) * alpha), round(b.green() + (c.green() - b.green()) * alpha),
                  round(b.blue() + (c.blue() - b.blue()) * alpha))


def _paint_frame(p, rect, radius, bg, border, top, width=1.0, dashed=False, gradient=None):
    """Abgerundeter Kasten mit eigener Farbe für die obere Kante (wie GTK border-top-color)."""
    p.setRenderHint(QPainter.Antialiasing)
    r = QRectF(rect).adjusted(width / 2, width / 2, -width / 2, -width / 2)
    path = QPainterPath()
    path.addRoundedRect(r, radius - width / 2, radius - width / 2)
    p.fillPath(path, QColor(bg))
    if gradient is not None:
        from PySide6.QtGui import QLinearGradient
        g = QLinearGradient(0, r.top(), 0, r.top() + r.height() * 0.2)
        c0 = QColor(gradient)
        c0.setAlphaF(0.125)
        c1 = QColor(gradient)
        c1.setAlphaF(0.0)
        g.setColorAt(0, c0)
        g.setColorAt(1, c1)
        p.fillPath(path, g)
    pen = QPen(QColor(border), width)
    if dashed:
        pen.setStyle(Qt.DashLine)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    p.drawPath(path)
    if top and top != border and not dashed:
        p.save()
        p.setClipRect(QRectF(rect.left(), rect.top(), rect.width(), width + radius * 0.6))
        p.setPen(QPen(QColor(top), width))
        p.drawPath(path)
        p.restore()


# --------------------------------------------------------------------------- RButton: Kachel
class Tile(QPushButton):
    """Großer Kachel-Button mit Icon über Text, farbiger Rahmen wenn aktiv."""

    def __init__(self, text, icon_name=None, accent="eco", short=False, secondary=False):
        super().__init__()
        self.accent, self.short, self.secondary = accent, short, secondary
        self.active = self.busy = False
        self.icon_name = icon_name
        self.setCursor(Qt.ArrowCursor)
        self.setFocusPolicy(Qt.NoFocus)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setFixedHeight(46 if short else 66)
        self.setMinimumWidth(40)
        lay = vbox(self, 2, (3, 3, 3, 3))
        lay.addStretch(1)
        self.icon_label = None
        if icon_name:
            self.icon_label = icon(icon_name, 22)
            lay.addWidget(self.icon_label, 0, Qt.AlignHCenter)
        self.text = QLabel(text)
        self.text.setAlignment(Qt.AlignCenter)
        self.text.setWordWrap(True)
        self.text.setAttribute(Qt.WA_TransparentForMouseEvents)
        lay.addWidget(self.text, 0, Qt.AlignHCenter)
        lay.addStretch(1)
        self.setAttribute(Qt.WA_Hover)

    def setText(self, text):        # noqa: N802 – Qt-Name
        self.text.setText(text)

    def set_label(self, text):
        self.text.setText(text)

    def set_active(self, active):
        if active != self.active:
            self.active = active
            self.update()

    def set_busy(self, busy):
        if busy != self.busy:
            self.busy = busy
            self.update()

    def set_accent(self, accent):
        if accent != self.accent:
            self.accent = accent
            self.update()

    def changeEvent(self, e):       # noqa: N802
        if e.type() == QEvent.EnabledChange:
            on = self.isEnabled()
            self.text.setStyleSheet("" if on else "color: #808080;")
            if self.icon_label is not None:
                self.icon_label.setPixmap(tinted_pixmap(self.icon_name, 22, opacity=1.0 if on else 0.35))
        super().changeEvent(e)

    def paintEvent(self, _e):       # noqa: N802
        p = QPainter(self)
        hover = self.underMouse() and self.isEnabled()
        if not self.isEnabled():
            bg = "#262626"
        elif self.secondary:
            bg = "#2C2C2C" if hover else BUTTON_SECOND
        else:
            bg = "#363636" if hover else BUTTON_MAIN
        border, top = (BORDER_SECOND, "#3F3F3F") if self.secondary else (BORDER_MAIN, "#4B4B4B")
        width, grad = 1.0, None
        if self.active:
            width, border, top = 2.0, COLORS[self.accent], ACTIVE_TOP[self.accent]
            grad = COLORS[self.accent]
        if self.busy:
            border, top = DIM, DIM
        _paint_frame(p, self.rect(), 5, bg, border, top, width, dashed=self.busy, gradient=grad)
        p.end()


# --------------------------------------------------------------------------- RButton: klein
class SmallButton(QPushButton):
    def __init__(self, text, icon_name=None, tiny=False, main=False):
        super().__init__()
        self.tiny, self.main = tiny, main
        self.on_style = None
        self.setFocusPolicy(Qt.NoFocus)
        self.setAttribute(Qt.WA_Hover)
        self.setFixedHeight(24 if tiny else 32)
        self.box = hbox(None, 6, (6 if tiny else 8, 0, 6 if tiny else 8, 0))
        outer = hbox(self)
        outer.addStretch(1)
        outer.addLayout(self.box)
        outer.addStretch(1)
        if icon_name:
            self.box.addWidget(icon(icon_name, 16), 0, Qt.AlignVCenter)
        self.text = QLabel(text)
        self.text.setAttribute(Qt.WA_TransparentForMouseEvents)
        if tiny:
            self.text.setFont(font(11))
        self.text.setVisible(bool(text))
        self.box.addWidget(self.text, 0, Qt.AlignVCenter)
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)

    def set_label(self, text):
        self.text.setText(text)
        self.text.setVisible(bool(text))
        self.updateGeometry()

    def sizeHint(self):             # noqa: N802
        w = self.box.sizeHint().width()
        return QSize(max(w, 24), self.height())

    def minimumSizeHint(self):      # noqa: N802
        return self.sizeHint()

    def set_on(self, on, style="on-standard"):
        self.on_style = style if on else None
        self.text.setStyleSheet("color: #FFFFFF;" if on else "")
        self.update()

    def changeEvent(self, e):       # noqa: N802
        if e.type() == QEvent.EnabledChange:
            self.text.setStyleSheet("" if self.isEnabled() else "color: #808080;")
        super().changeEvent(e)

    def paintEvent(self, _e):       # noqa: N802
        p = QPainter(self)
        hover = self.underMouse() and self.isEnabled()
        if self.on_style:
            c = COLORS["standard"] if self.on_style == "on-standard" else COLORS["eco"]
            _paint_frame(p, self.rect(), 5, c, c, c)
        elif self.main:
            _paint_frame(p, self.rect(), 5, "#303030" if hover else BUTTON_MAIN, BORDER_MAIN, "#4B4B4B")
        else:
            _paint_frame(p, self.rect(), 5, "#303030" if hover else BUTTON_SECOND, BORDER_SECOND, "#3F3F3F")
        p.end()


def section_header(icon_name, title):
    """→ (Zeile, Titel-Label, rechte Box-Layout) – wie widgets.section_header (GTK)."""
    row = QWidget()
    lay = hbox(row, 6, (10, 0, 10, 2))
    row.setMinimumHeight(22)
    if icon_name:
        lay.addWidget(icon(icon_name, 16), 0, Qt.AlignVCenter)
    t = label(title, "gh-section-title")
    lay.addWidget(t, 0, Qt.AlignVCenter)
    lay.addStretch(1)
    right = hbox(None, 6)
    lay.addLayout(right)
    return row, t, right


# --------------------------------------------------------------------------- RComboBox
class _DropDelegate(QStyledItemDelegate):
    def __init__(self, combo):
        super().__init__(combo)
        self.combo = combo

    def sizeHint(self, option, index):      # noqa: N802
        return QSize(option.rect.width(), 28)

    def paint(self, p, option, index):
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(option.rect).adjusted(0, 1, 0, -1)
        hot = option.state & (QStyle.State_MouseOver | QStyle.State_Selected)
        if hot:
            path = QPainterPath()
            path.addRoundedRect(r, 4, 4)
            p.fillPath(path, QColor(COLORS["standard"]))
        p.setPen(QColor("#FFFFFF" if hot else FORE_MAIN))
        p.setFont(font())
        p.drawText(r.adjusted(8, 0, -26, 0), Qt.AlignVCenter | Qt.AlignLeft, index.data())
        if index.row() == self.combo.currentIndex():
            pen = QPen(QColor("#FFFFFF" if hot else FORE_MAIN), 1.6)
            p.setPen(pen)
            cx, cy = r.right() - 14, r.center().y()
            p.drawPolyline([QPointF(cx - 4, cy), QPointF(cx - 1, cy + 3), QPointF(cx + 4, cy - 3)])
        p.restore()


class Dropdown(QComboBox):
    """items sind die gespeicherten Werte; display(value) ist der angezeigte (übersetzte) Text.
    Rückrufe bekommen immer den Wert, nie den übersetzten Text."""

    def __init__(self, items, selected=None, on_change=None, hexpand=True, display=None):
        super().__init__()
        self.display = display or str
        self.items = []
        self._silent = False
        self._cb = on_change
        self.setFocusPolicy(Qt.NoFocus)
        self.setAttribute(Qt.WA_Hover)
        self.setFixedHeight(30)
        view = QListView()
        view.setObjectName("ghDropList")
        view.setItemDelegate(_DropDelegate(self))
        view.setMouseTracking(True)
        view.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.setView(view)
        self.setStyleSheet("QComboBox { combobox-popup: 0; }")
        self.setMaxVisibleItems(14)
        self.setSizePolicy(QSizePolicy.Expanding if hexpand else QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.set_items(items, selected)
        self.currentIndexChanged.connect(self._changed)

    def _changed(self, i):
        if not self._silent and self._cb and 0 <= i < len(self.items):
            self._cb(self.items[i])

    def set_value(self, value):
        if value in self.items:
            self._silent = True
            self.setCurrentIndex(self.items.index(value))
            self._silent = False

    def set_items(self, items, selected=None):
        self._silent = True
        self.items = list(items)
        self.clear()
        for v in self.items:
            self.addItem(self.display(v))
        if selected in self.items:
            self.setCurrentIndex(self.items.index(selected))
        self._silent = False

    @property
    def value(self):
        i = self.currentIndex()
        return self.items[i] if 0 <= i < len(self.items) else None

    def showPopup(self):            # noqa: N802
        self.view().setMinimumWidth(max(self.width(), self.view().sizeHintForColumn(0) + 50))
        super().showPopup()
        popup = self.view().window()
        popup.move(self.mapToGlobal(self.rect().bottomLeft()).x(), self.mapToGlobal(self.rect().bottomLeft()).y() + 2)

    def sizeHint(self):             # noqa: N802
        fm = QFontMetrics(font())
        w = max((fm.horizontalAdvance(self.itemText(i)) for i in range(self.count())), default=40)
        return QSize(w + 40, 30)

    def minimumSizeHint(self):      # noqa: N802
        return QSize(60, 30)

    def paintEvent(self, _e):       # noqa: N802
        p = QPainter(self)
        r = QRectF(self.rect()).adjusted(2, 0, -2, 0)
        hover = self.underMouse() and self.isEnabled()
        bg = "#262626" if not self.isEnabled() else ("#363636" if hover else BUTTON_MAIN)
        _paint_frame(p, r, 5, bg, BORDER_MAIN, BORDER_MAIN)
        p.setPen(QColor(FORE_MAIN if self.isEnabled() else "#808080"))
        p.setFont(font())
        text_rect = r.adjusted(7, 0, -26, 0)
        txt = QFontMetrics(font()).elidedText(self.currentText(), Qt.ElideRight, int(text_rect.width()))
        p.drawText(text_rect, Qt.AlignVCenter | Qt.AlignLeft, txt)
        # pan-down-symbolic
        cx, cy = r.right() - 13, r.center().y()
        pen = QPen(QColor(FORE_MAIN if self.isEnabled() else "#808080"), 1.5)
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        p.setPen(pen)
        p.drawPolyline([QPointF(cx - 4, cy - 2), QPointF(cx, cy + 2), QPointF(cx + 4, cy - 2)])
        p.end()

    def wheelEvent(self, e):        # noqa: N802 – wie GTK: Mausrad ändert die Auswahl nicht
        e.ignore()


# --------------------------------------------------------------------------- Slider.cs
class Scale(QSlider):
    """Balken in chartGrid, Füllung colorStandard, Knopf = weißer Kreis mit Akzent-Innenkreis."""

    def __init__(self, lo, hi, step, value, on_change=None):
        super().__init__(Qt.Horizontal)
        self.step = step
        self.setRange(int(lo), int(hi))
        self.setSingleStep(int(step))
        self.setPageStep(int(step))
        self._silent = False
        self._cb = on_change
        self.setValue(int(value))
        self.setFocusPolicy(Qt.NoFocus)
        self.setAttribute(Qt.WA_Hover)
        self.setMouseTracking(True)
        self.setFixedHeight(36)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self._drag = False
        self._knob_hover = False
        self.valueChanged.connect(self._changed)

    PAD = 9

    def _changed(self, v):
        snapped = int(round((v - self.minimum()) / self.step) * self.step + self.minimum())
        if snapped != v:
            self.setValue(snapped)
            return
        if not self._silent and self._cb:
            self._cb(int(v))
        self.update()

    def set_silent(self, v):
        self._silent = True
        self.setValue(int(v))
        self._silent = False

    def _x_for(self, v):
        span = max(1, self.maximum() - self.minimum())
        return self.PAD + (v - self.minimum()) / span * (self.width() - 2 * self.PAD)

    def _value_at(self, x):
        span = self.maximum() - self.minimum()
        frac = (x - self.PAD) / max(1, self.width() - 2 * self.PAD)
        v = self.minimum() + max(0.0, min(1.0, frac)) * span
        return int(round((v - self.minimum()) / self.step) * self.step + self.minimum())

    def mousePressEvent(self, e):       # noqa: N802
        if e.button() == Qt.LeftButton and self.isEnabled():
            self._drag = True
            self.setValue(self._value_at(e.position().x()))
            e.accept()

    def mouseMoveEvent(self, e):        # noqa: N802
        if self._drag:
            self.setValue(self._value_at(e.position().x()))
        hov = abs(e.position().x() - self._x_for(self.value())) <= 9 and abs(e.position().y() - self.height() / 2) <= 9
        if hov != self._knob_hover:
            self._knob_hover = hov
            self.update()

    def mouseReleaseEvent(self, e):     # noqa: N802
        self._drag = False

    def leaveEvent(self, e):            # noqa: N802
        self._knob_hover = False
        self.update()
        super().leaveEvent(e)

    def wheelEvent(self, e):            # noqa: N802
        e.ignore()

    def paintEvent(self, _e):           # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        cy = self.height() / 2
        x0, x1 = self.PAD, self.width() - self.PAD
        kx = self._x_for(self.value())
        p.fillRect(QRectF(x0, cy - 1.5, x1 - x0, 3), QColor(COLORS["chart_grid"]))
        on = self.isEnabled()
        p.fillRect(QRectF(x0, cy - 1.5, kx - x0, 3), QColor(COLORS["standard"] if on else "#5A5A5A"))
        p.setPen(Qt.NoPen)
        if on:
            p.setBrush(QColor("#FFFFFF"))
            p.drawEllipse(QPointF(kx, cy), 8, 8)
            p.setBrush(QColor(COLORS["standard"]))
            inner = 8 * (0.72 if (self._knob_hover or self._drag) else 0.55)
            p.drawEllipse(QPointF(kx, cy), inner, inner)
        else:
            p.setBrush(QColor("#6A6A6A"))
            p.drawEllipse(QPointF(kx, cy), 8, 8)
        p.end()


# --------------------------------------------------------------------------- RCheckBox
class Check(QCheckBox):
    def __init__(self, text, active, on_toggle):
        super().__init__(text)
        self.setChecked(bool(active))
        self.setFocusPolicy(Qt.NoFocus)
        self.setFixedHeight(22)
        self._cb = on_toggle
        self.toggled.connect(lambda on: self._cb(on) if self._cb else None)

    def set_active(self, on):
        self.blockSignals(True)
        self.setChecked(bool(on))
        self.blockSignals(False)
        self.update()

    def sizeHint(self):                 # noqa: N802
        fm = QFontMetrics(font())
        return QSize(16 + 6 + fm.horizontalAdvance(self.text()) + 2, 22)

    def minimumSizeHint(self):          # noqa: N802
        return self.sizeHint()

    def hitButton(self, pos):           # noqa: N802
        return self.rect().contains(pos)

    def paintEvent(self, _e):           # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        box = QRectF(0.5, (self.height() - 16) / 2 + 0.5, 15, 15)
        on = self.isEnabled()
        if self.isChecked():
            p.setPen(QPen(QColor(COLORS["standard"] if on else "#5A5A5A"), 1))
            p.setBrush(QColor(COLORS["standard"] if on else "#5A5A5A"))
            p.drawRoundedRect(box, 3, 3)
            pen = QPen(QColor("#FFFFFF"), 1.8)
            pen.setCapStyle(Qt.RoundCap)
            pen.setJoinStyle(Qt.RoundJoin)
            p.setPen(pen)
            c = box.center()
            p.drawPolyline([QPointF(c.x() - 3.8, c.y() + 0.2), QPointF(c.x() - 1.2, c.y() + 2.8),
                            QPointF(c.x() + 3.8, c.y() - 2.6)])
        else:
            p.setPen(QPen(QColor(DIM if on else "#5A5A5A"), 1))
            p.setBrush(QColor(FORM_BACK))
            p.drawRoundedRect(box, 3, 3)
        p.setPen(QColor(FORE_MAIN if on else "#808080"))
        p.setFont(font())
        p.drawText(QRectF(22, 0, self.width() - 22, self.height()), Qt.AlignVCenter | Qt.AlignLeft, self.text())
        p.end()


def check(text, active, on_toggle):
    return Check(text, active, on_toggle)


class Entry(QLineEdit):
    def __init__(self, text="", placeholder=""):
        super().__init__(text)
        self.setPlaceholderText(placeholder)
        self.setFixedHeight(30)


class Swatch(QWidget):
    """.gh-swatch: Farbquadrat 12 px mit grauem Rand."""

    def __init__(self, color="#ffffff"):
        super().__init__()
        self.color = color
        self.setFixedSize(14, 14)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)

    def set_color(self, color):
        self.color = color
        self.update()

    def paintEvent(self, _e):           # noqa: N802
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(DIM))
        p.fillRect(self.rect().adjusted(1, 1, -1, -1), QColor(self.color))
        p.end()


class ClickLabel(QLabel):
    clicked = Signal()

    def __init__(self, text):
        super().__init__(text)
        self.setCursor(QCursor(Qt.PointingHandCursor))

    def mouseReleaseEvent(self, e):     # noqa: N802
        if e.button() == Qt.LeftButton:
            self.clicked.emit()


class Debouncer:
    def __init__(self, ms, fn):
        self.fn = fn
        self.args = ()
        self.timer = QTimer()
        self.timer.setSingleShot(True)
        self.timer.setInterval(ms)
        self.timer.timeout.connect(lambda: self.fn(*self.args))

    def __call__(self, *args):
        self.args = args
        self.timer.start()


# --------------------------------------------------------------------------- Popover
class Popover(QFrame):
    """Wie Gtk.Popover: Kasten unter dem Knopf, schließt bei Klick daneben."""

    def __init__(self, anchor):
        super().__init__(anchor.window(), Qt.Popup | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.anchor = anchor
        self.body = vbox(None, 4, (10, 8, 10, 8))
        outer = vbox(self, 0, (0, 0, 0, 0))
        outer.addLayout(self.body)

    def popup(self):
        self.adjustSize()
        a = self.anchor
        g = a.mapToGlobal(a.rect().bottomLeft())
        x = g.x() + a.width() // 2 - self.width() // 2
        scr = a.screen().availableGeometry()
        x = max(scr.left() + 4, min(x, scr.right() - self.width() - 4))
        self.move(x, g.y() + 4)
        self.show()

    def paintEvent(self, _e):           # noqa: N802
        p = QPainter(self)
        _paint_frame(p, self.rect(), 5, BUTTON_MAIN, BORDER_MAIN, BORDER_MAIN)
        p.end()


# --------------------------------------------------------------------------- Lüfterkurve
class FanCurveGraph(QWidget):
    """Interaktives 8-Punkt-Lüfterkurven-Diagramm (Temperatur → RPM), Nachbau des Cairo-Diagramms."""
    T_MIN, T_MAX = 20, 110
    PAD_L, PAD_R, PAD_T, PAD_B = 44, 14, 24, 20

    def __init__(self, title, color, max_rpm, on_changed):
        super().__init__()
        self.setFixedHeight(168)
        self.setMinimumWidth(480)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.title = title
        self.color = QColor(color)
        self.max_rpm = max_rpm
        self.on_changed = on_changed
        self.points = [[30, 0]] * 8
        self.factory = None
        self.current_temp = None
        self.applied = True
        self.snap = True
        self.drag_idx = None
        self.hover_idx = None
        self.setMouseTracking(True)

    def _geom(self):
        return self.width() - self.PAD_L - self.PAD_R, self.height() - self.PAD_T - self.PAD_B

    def t2x(self, t):
        pw, _ = self._geom()
        return self.PAD_L + (t - self.T_MIN) / (self.T_MAX - self.T_MIN) * pw

    def r2y(self, r):
        _, ph = self._geom()
        return self.PAD_T + ph - min(r, self.max_rpm) / self.max_rpm * ph

    def x2t(self, x):
        pw, _ = self._geom()
        return self.T_MIN + (x - self.PAD_L) / pw * (self.T_MAX - self.T_MIN)

    def y2r(self, y):
        _, ph = self._geom()
        return (self.PAD_T + ph - y) / ph * self.max_rpm

    def set_points(self, pts, factory=None):
        self.points = [list(p) for p in pts]
        self.factory = factory
        self.update()

    def set_current_temp(self, t):
        if t != self.current_temp:
            self.current_temp = t
            self.update()

    def _nearest(self, x, y, radius=14):
        best, bd = None, radius
        for i, (t, r) in enumerate(self.points):
            d = math.hypot(self.t2x(t) - x, self.r2y(r) - y)
            if d <= bd:
                best, bd = i, d
        return best

    def mousePressEvent(self, e):       # noqa: N802
        self.drag_idx = self._nearest(e.position().x(), e.position().y())
        self.update()

    def mouseMoveEvent(self, e):        # noqa: N802
        x, y = e.position().x(), e.position().y()
        if self.drag_idx is not None:
            self._move(self.drag_idx, self.x2t(x), self.y2r(y))
            self.update()
            return
        idx = self._nearest(x, y)
        if idx != self.hover_idx:
            self.hover_idx = idx
            self.setCursor(Qt.PointingHandCursor if idx is not None else Qt.ArrowCursor)
            self.update()

    def mouseReleaseEvent(self, _e):    # noqa: N802
        if self.drag_idx is not None:
            self.drag_idx = None
            self.update()
            self.on_changed(self.points)

    def leaveEvent(self, e):            # noqa: N802
        if self.hover_idx is not None:
            self.hover_idx = None
            self.update()
        super().leaveEvent(e)

    def _move(self, i, t, r):
        pts = self.points
        if self.snap:
            t, r = round(t / 5) * 5, round(r / 200) * 200
        else:
            t, r = round(t), round(r / 50) * 50
        lo = pts[i - 1][0] + 1 if i > 0 else self.T_MIN
        hi = pts[i + 1][0] - 1 if i < 7 else self.T_MAX
        t = max(lo, min(hi, t))
        r = max(0, min(self.max_rpm, r))
        pts[i] = [t, r]
        for j in range(i + 1, 8):
            pts[j][1] = max(pts[j][1], r)
        for j in range(i):
            pts[j][1] = min(pts[j][1], r)

    def paintEvent(self, _e):           # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        pw, ph = self._geom()
        L, T = self.PAD_L, self.PAD_T
        base = T + ph
        col = QColor(self.color) if self.applied else QColor(128, 128, 128)
        bgp = QPainterPath()
        bgp.addRoundedRect(QRectF(0, 0, w, h), 5, 5)
        p.fillPath(bgp, QColor(COLORS["chart_bg"]))

        f = font(12)
        f.setPixelSize(12)
        p.setFont(f)
        p.setPen(QColor(FORE_MAIN))
        p.drawText(QRectF(L, 0, pw, 18), Qt.AlignHCenter | Qt.AlignVCenter, self.title)

        small = font(10)
        p.setFont(small)
        grid = QPen(QColor(COLORS["chart_grid"]), 1)
        for t in range(self.T_MIN, self.T_MAX + 1, 10):
            x = round(self.t2x(t)) + 0.5
            p.setPen(grid)
            p.drawLine(QPointF(x, T), QPointF(x, base))
            p.setPen(QColor(FORE_MAIN))
            p.drawText(QRectF(x - 20, base + 2, 40, 16), Qt.AlignHCenter | Qt.AlignVCenter, str(t))
        for i in range(9):
            rpm = self.max_rpm * i / 8
            y = round(self.r2y(rpm)) + 0.5
            p.setPen(grid)
            p.drawLine(QPointF(L, y), QPointF(L + pw, y))
            p.setPen(QColor(FORE_MAIN))
            p.drawText(QRectF(0, y - 8, L - 5, 16), Qt.AlignRight | Qt.AlignVCenter,
                       "OFF" if i == 0 else f"{int(rpm)}")

        def curve_path(pts, close=False):
            path = QPainterPath()
            path.moveTo(L, self.r2y(pts[0][1]))
            for t, rpm in pts:
                path.lineTo(self.t2x(t), self.r2y(rpm))
            path.lineTo(L + pw, self.r2y(pts[-1][1]))
            if close:
                path.lineTo(L + pw, base)
                path.lineTo(L, base)
                path.closeSubpath()
            return path

        if self.factory:
            fpts = sorted(self.factory)
            c = QColor(col)
            c.setAlphaF(0.10)
            p.fillPath(curve_path(fpts, True), c)
            c.setAlphaF(0.35)
            pen = QPen(c, 1)
            pen.setDashPattern([4, 3])
            p.setPen(pen)
            p.setBrush(Qt.NoBrush)
            p.drawPath(curve_path(fpts))

        c = QColor(col)
        c.setAlpha(64)
        p.fillPath(curve_path(self.points, True), c)
        p.setPen(QPen(col, 2))
        p.setBrush(Qt.NoBrush)
        p.drawPath(curve_path(self.points))

        if self.current_temp is not None and self.T_MIN <= self.current_temp <= self.T_MAX:
            x = self.t2x(self.current_temp)
            pen = QPen(QColor(255, 255, 255, 89), 1)
            pen.setDashPattern([3, 3])
            p.setPen(pen)
            p.drawLine(QPointF(x, T), QPointF(x, base))

        for i, (t, rpm) in enumerate(self.points):
            hot = i in (self.hover_idx, self.drag_idx)
            rad = 6 if hot else 4.5
            p.setBrush(col)
            p.setPen(QPen(QColor(255, 255, 255, 230), 1.5) if hot else Qt.NoPen)
            p.drawEllipse(QPointF(self.t2x(t), self.r2y(rpm)), rad, rad)

        idx = self.drag_idx if self.drag_idx is not None else self.hover_idx
        if idx is not None:
            t, rpm = self.points[idx]
            s = f"{t}°C, " + ("OFF" if rpm == 0 else f"{rpm} RPM")
            tf = font(11)
            p.setFont(tf)
            fm = QFontMetrics(tf)
            tw, th = fm.horizontalAdvance(s), fm.ascent()
            x = min(max(self.t2x(t) - tw / 2, L), L + pw - tw - 8)
            y = max(self.r2y(rpm) - 14, T + 12)
            p.fillRect(QRectF(x - 4, y - th - 3, tw + 8, th + 7), QColor(20, 20, 20, 235))
            p.setPen(QColor("#FFFFFF"))
            p.drawText(QPointF(x, y), s)
        p.end()


# --------------------------------------------------------------------------- Adw.Toast
class ToastOverlay(QLabel):
    """Kurze Meldung unten im Fenster (wie Adw.Toast)."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setAlignment(Qt.AlignCenter)
        self.setWordWrap(True)
        self.setStyleSheet("background: #3C3C3C; color: #FFFFFF; border-radius: 18px; padding: 8px 18px;")
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.hide()
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.hide)

    def show_text(self, text, seconds=4):
        self.setText(text)
        parent = self.parentWidget()
        maxw = parent.width() - 24
        self.setMaximumWidth(maxw)
        self.adjustSize()
        self.resize(min(self.sizeHint().width(), maxw), self.heightForWidth(min(self.sizeHint().width(), maxw)))
        self.move((parent.width() - self.width()) // 2, parent.height() - self.height() - 12)
        self.raise_()
        self.show()
        self.timer.start(seconds * 1000)


# --------------------------------------------------------------------------- Adw.AlertDialog
class AlertDialog(QDialog):
    """Nachbau von Adw.AlertDialog: Überschrift, Text, Antwortknöpfe nebeneinander.
    responses: [(id, Text, "suggested" | "destructive" | None)] → exec_response() gibt die id zurück."""

    def __init__(self, parent, heading, body, responses, default=None, close_response=None):
        super().__init__(parent, Qt.Dialog | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setModal(True)
        self.result_id = close_response or (responses[0][0] if responses else None)
        self.close_response = self.result_id
        lay = vbox(self, 0, (0, 0, 0, 0))
        card = QFrame()
        card.setObjectName("ghCard")
        card.setStyleSheet("QFrame#ghCard { background: #383838; border: 1px solid #454545; border-radius: 13px; }")
        lay.addWidget(card)
        c = vbox(card, 10, (24, 28, 24, 24))
        h = QLabel(heading)
        h.setFont(font(17, True))
        h.setAlignment(Qt.AlignCenter)
        h.setWordWrap(True)
        c.addWidget(h)
        if body:
            b = QLabel(body)
            b.setAlignment(Qt.AlignCenter)
            b.setWordWrap(True)
            b.setFont(font(13))
            c.addWidget(b)
        c.addSpacing(12)
        row = hbox(None, 12)
        for rid, text, appearance in responses:
            btn = QPushButton(text)
            btn.setFixedHeight(36)
            btn.setCursor(Qt.ArrowCursor)
            bg, fg = {"suggested": ("#3584E4", "#FFFFFF"), "destructive": ("#C01C28", "#FFFFFF")}.get(
                appearance, ("#4A4A4A", FORE_MAIN))
            btn.setStyleSheet(f"QPushButton {{ background: {bg}; color: {fg}; border: none; border-radius: 6px; "
                              f"font-weight: 700; font-size: 13px; padding: 0 14px; }}"
                              f"QPushButton:hover {{ background: {QColor(bg).lighter(112).name()}; }}")
            btn.clicked.connect(lambda _c=False, r=rid: self._respond(r))
            if rid == default:
                btn.setDefault(True)
            row.addWidget(btn, 1)
        c.addLayout(row)
        self.setFixedWidth(min(560, max(372, 160 * len(responses))))

    def _respond(self, rid):
        self.result_id = rid
        self.accept()

    def keyPressEvent(self, e):         # noqa: N802
        if e.key() == Qt.Key_Escape:
            self.result_id = self.close_response
            self.reject()
            return
        super().keyPressEvent(e)

    def exec_response(self):
        self.adjustSize()
        parent = self.parentWidget()
        if parent is not None and parent.isVisible():
            g = parent.frameGeometry()
            self.move(g.center().x() - self.width() // 2, g.center().y() - self.height() // 2)
        self.exec()
        return self.result_id
