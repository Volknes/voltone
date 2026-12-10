"""Widgets personalizados de VOLTONE (Visualizer, botones, carátulas, fondo, letras, ajustes, …)."""
import math
import random
import time

import numpy as np

from PySide6.QtCore import (
    QEasingCurve, QEvent, QObject, QPoint, QPointF, QPropertyAnimation, QRect, QRectF,
    QSize, Qt, QTimer, QVariantAnimation, Signal,
)
from PySide6.QtGui import (
    QBrush, QColor, QConicalGradient, QFont, QFontMetrics, QIcon, QImage, QKeySequence,
    QGuiApplication, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QPolygonF,
    QRadialGradient, QRegion, QShortcut,
)
from PySide6.QtWidgets import (
    QAbstractButton, QAbstractItemView, QApplication, QButtonGroup, QDialog, QFrame,
    QGraphicsDropShadowEffect, QGraphicsOpacityEffect, QGraphicsBlurEffect, QHBoxLayout,
    QLabel, QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QPushButton, QScrollArea,
    QSizePolicy, QSlider, QStackedWidget, QStyle, QStyledItemDelegate, QVBoxLayout, QWidget,
    QMenu,
)

from config import (
    BG, CARD, SURFACE, BORDER, LINE, SHADOW, TEXT, MUTED, DIM,
    BARS, BUSY_MOTION_MS, IDLE_MOTION_MS, IDLE_FREEZE_S,
    theme, secondary_color, accent_from_image, fmt_time, entry_duration,
    ease_out_back, mix_color, _lerp, _smooth,
)

# Re-exportar draw_logo_mark y helpers desde config si estuvieran; aquí se definen locales
# para no depender de import circular.

# ---------------------------------------------------------------- constantes de dibujo
LOGO_BARS = (1.0, 0.66, 0.36, 0.66, 1.0)
POP_SH = 4
POP_OFF = POP_SH - 1


def secondary_color_local(color):
    c = QColor(color)
    if not c.isValid():
        return QColor(TEXT)
    h, s, v, a = c.getHsv()
    if h < 0:
        return QColor(c)
    c2 = QColor()
    c2.setHsv((h + 42) % 360, s, v, a)
    return c2


def draw_logo_mark(p, rect, scales=None):
    p.save()
    p.setRenderHint(p.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(TEXT))
    rad = rect.width() * 0.28
    p.drawRoundedRect(rect, rad, rad)
    n = len(LOGO_BARS)
    pad = rect.width() * 0.2
    bw = (rect.width() - 2 * pad) / (n + 0.6 * (n - 1))
    gap = bw * 0.6
    max_h = rect.height() * 0.58
    base = rect.bottom() - pad
    p.setBrush(QColor(BG))
    for i, hh in enumerate(LOGO_BARS):
        k = scales[i] if scales is not None else 1.0
        h = max(bw, max_h * hh * k)
        p.drawRoundedRect(
            QRectF(rect.left() + pad + i * (bw + gap), base - h, bw, h), bw / 2, bw / 2
        )
    p.restore()


def make_app_icon():
    from PySide6.QtGui import QIcon, QPixmap
    icon = QIcon()
    for s in (32, 48, 64, 128, 256):
        pm = QPixmap(s, s)
        pm.fill(Qt.GlobalColor.transparent)
        pt = QPainter(pm)
        draw_logo_mark(pt, QRectF(s * 0.04, s * 0.04, s * 0.92, s * 0.92))
        pt.end()
        icon.addPixmap(pm)
    return icon


def make_square(img, size, radius, gray=True):
    if img.isNull():
        return None
    if abs(img.width() / img.height() - 4 / 3) < 0.02:
        img = img.copy(0, int(img.height() * 0.125), img.width(), int(img.height() * 0.75))
    s = min(img.width(), img.height())
    img = img.copy((img.width() - s) // 2, (img.height() - s) // 2, s, s)
    img = img.scaled(size, size, Qt.AspectRatioMode.IgnoreAspectRatio,
                     Qt.TransformationMode.SmoothTransformation)
    if gray:
        img = img.convertToFormat(__import__("PySide6.QtGui", fromlist=["QImage"]).QImage.Format_Grayscale8)
    img = img.convertToFormat(__import__("PySide6.QtGui", fromlist=["QImage"]).QImage.Format_ARGB32)
    out = QPixmap(size, size)
    out.fill(Qt.GlobalColor.transparent)
    p = QPainter(out)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    path = QPainterPath()
    path.addRoundedRect(QRectF(0, 0, size, size), radius, radius)
    p.setClipPath(path)
    p.drawImage(0, 0, img)
    p.end()
    return out


def rounded_polygon(pts, radius):
    path = QPainterPath()
    n = len(pts)
    for i in range(n):
        p0, p1, p2 = pts[(i - 1) % n], pts[i], pts[(i + 1) % n]
        v1 = p1 - p0
        v2 = p2 - p1
        l1 = (v1.x() ** 2 + v1.y() ** 2) ** 0.5 or 1.0
        l2 = (v2.x() ** 2 + v2.y() ** 2) ** 0.5 or 1.0
        r1 = min(radius, l1 / 2)
        r2 = min(radius, l2 / 2)
        a = QPointF(p1.x() - v1.x() / l1 * r1, p1.y() - v1.y() / l1 * r1)
        b = QPointF(p1.x() + v2.x() / l2 * r2, p1.y() + v2.y() / l2 * r2)
        if i == 0:
            path.moveTo(a)
        else:
            path.lineTo(a)
        path.quadTo(p1, b)
    path.closeSubpath()
    return path


_PLACEHOLDERS = {}


def placeholder(size, radius):
    key = (size, radius)
    if key not in _PLACEHOLDERS:
        out = QPixmap(size, size)
        out.fill(Qt.GlobalColor.transparent)
        p = QPainter(out)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#1f1f21"))
        p.drawRoundedRect(QRectF(0, 0, size, size), radius, radius)
        p.setPen(QColor("#3a3a3e"))
        f = QFont()
        f.setPixelSize(int(size * 0.42))
        p.setFont(f)
        p.drawText(QRectF(0, 0, size, size), Qt.AlignmentFlag.AlignCenter, "♪")
        p.end()
        _PLACEHOLDERS[key] = out
    return _PLACEHOLDERS[key]


def draw_eq_bars(p, rect, levels, value=1.0, bars=None, mode="up", gap=None, bw=None,
                 min_bw=1.6, max_bw=4.0, base_alpha=0.16, opacity=1.0, single=False):
    if levels is None or len(levels) == 0:
        return
    n = len(levels) if bars is None else int(bars)
    w, h = rect.width(), rect.height()
    if n <= 0 or w <= 1.0 or h <= 1.0:
        return
    if gap is None:
        gap = max(1.5, min(5.0, w / max(1.0, n * 2.6)))
    if bw is None:
        bw = (w - gap * (n - 1)) / n
    bw = max(min_bw, min(max_bw, bw))
    total = n * bw + (n - 1) * gap
    x0 = rect.left() + (w - total) / 2.0
    if single:
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(theme.accent))
    else:
        grad = QLinearGradient(0.0, rect.top(), 0.0, rect.bottom())
        grad.setColorAt(0.0, theme.accent2)
        grad.setColorAt(0.5, theme.accent)
        grad.setColorAt(1.0, theme.accent2)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(grad))
    step = len(levels) / n if len(levels) >= n else 0.0
    cy, base = rect.center().y(), rect.bottom()
    for i in range(n):
        if step:
            a = int(i * step)
            b = max(a + 1, int((i + 1) * step))
            lvl = float(np.mean(levels[a:b]))
        else:
            lvl = float(levels[i]) if i < len(levels) else 0.0
        lvl = min(1.0, max(0.0, lvl * value))
        if mode == "center":
            bh = max(bw * 0.5, lvl * (h / 2.0 - 2.0))
            p.setOpacity(opacity * (base_alpha + (1.0 - base_alpha) * lvl))
            p.drawRoundedRect(QRectF(x0 + i * (bw + gap), cy - bh, bw, bh * 2.0), bw / 2.0, bw / 2.0)
        else:
            bh = max(bw * 0.5, lvl * (h - 2.0))
            p.setOpacity(opacity * (base_alpha + (1.0 - base_alpha) * lvl))
            p.drawRoundedRect(QRectF(x0 + i * (bw + gap), base - bh, bw, bh), bw / 2.0, bw / 2.0)
    p.setOpacity(1.0)


# ---------------------------------------------------------------- motor de animación
class Spring:
    __slots__ = ("x", "v", "target", "k", "d")

    def __init__(self, value=0.0, k=300.0, d=16.0):
        self.x = float(value)
        self.v = 0.0
        self.target = float(value)
        self.k = float(k)
        self.d = float(d)

    def step(self, dt):
        n = int(dt / 0.006) + 1
        h = dt / n
        for _ in range(n):
            self.v += (self.k * (self.target - self.x) - self.d * self.v) * h
            self.x += self.v * h

    @property
    def settled(self):
        return abs(self.target - self.x) < 0.0006 and abs(self.v) < 0.012

    def snap(self, value=None):
        if value is not None:
            self.target = float(value)
        self.x = self.target
        self.v = 0.0


class Motion:
    _items = []
    _timer = None
    _last = 0.0

    @classmethod
    def add(cls, fn):
        if fn not in cls._items:
            cls._items.append(fn)
        if cls._timer is None:
            cls._timer = QTimer()
            cls._timer.setTimerType(Qt.TimerType.PreciseTimer)
            cls._timer.timeout.connect(cls._tick)
        if not cls._timer.isActive():
            cls._last = time.monotonic()
            cls._timer.start(16)

    @classmethod
    def _tick(cls):
        now = time.monotonic()
        dt = min(0.05, max(0.001, now - cls._last))
        cls._last = now
        alive = []
        for fn in cls._items:
            try:
                if fn(dt):
                    alive.append(fn)
            except RuntimeError:
                pass
        cls._items = alive
        if not alive:
            cls._timer.stop()


class Springs:
    def __init__(self, owner, on_settled=None):
        self.owner = owner
        self.s = {}
        self.on_settled = on_settled

    def add(self, name, value=0.0, k=300.0, d=16.0):
        self.s[name] = Spring(value, k, d)
        return self.s[name]

    def __getitem__(self, name):
        return self.s[name].x

    def to(self, name, target, impulse=0.0):
        sp = self.s[name]
        sp.target = float(target)
        sp.v += impulse
        Motion.add(self._step)

    def jump(self, name, value):
        self.s[name].snap(value)

    def _step(self, dt):
        busy = False
        for sp in self.s.values():
            if sp.settled:
                sp.snap()
            else:
                sp.step(dt)
                if sp.settled:
                    sp.snap()
                else:
                    busy = True
        self.owner.update()
        if not busy and self.on_settled:
            self.on_settled()
        return busy


# ---------------------------------------------------------------- widgets
class Visualizer(QWidget):
    def __init__(self, bars=BARS, min_height=130):
        super().__init__()
        self.setMinimumHeight(min_height)
        self.levels = np.zeros(bars)

    def set_levels(self, levels):
        self.levels = levels
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        draw_eq_bars(
            p, QRectF(0, 0, self.width(), self.height()), self.levels, 1.0,
            mode="center", max_bw=16.0, base_alpha=0.34,
        )
        p.end()


class LogoWidget(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedHeight(52)
        self.scales = [1.0] * len(LOGO_BARS)

    def set_levels(self, levels):
        chunks = np.array_split(np.asarray(levels), len(LOGO_BARS))
        self.scales = [0.55 + 0.45 * min(1.0, float(c.mean()) * 1.8) for c in chunks]
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing)
        energy = float(np.mean(self.scales)) if self.scales else 0.6
        p.save()
        glow = QRadialGradient(QPointF(22, 26), 40)
        t = int(30 + 110 * min(1.0, max(0.0, energy)))
        glow.setColorAt(0.0, theme.tint(t))
        glow.setColorAt(1.0, QColor(0, 0, 0, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(glow))
        p.drawEllipse(QPointF(22, 26), 40, 40)
        draw_logo_mark(p, QRectF(2, 6, 40, 40), self.scales)
        p.restore()
        f = QFont()
        f.setFamilies(["Inter", "Noto Sans", "DejaVu Sans"])
        f.setPixelSize(21)
        f.setBold(True)
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, -0.3)
        p.setFont(f)
        p.setPen(QColor(TEXT))
        p.drawText(QRectF(54, 5, self.width() - 54, 26),
                   Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, "VOLTONE.")
        f2 = QFont(f)
        f2.setPixelSize(10)
        f2.setBold(True)
        f2.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 4.2)
        p.setFont(f2)
        p.setPen(QColor(MUTED))
        p.drawText(QRectF(55, 29, self.width() - 55, 16),
                   Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, "MUSIC")
        p.end()


class PopButton(QPushButton):
    _cacheable = True
    _pm_key = None
    _pm = None

    def __init__(self, text="", parent=None):
        super().__init__(text, parent)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._sp = Springs(self)
        self._sp.add("h", 0.0, 520.0, 30.0)
        self._sp.add("p", 0.0, 600.0, 28.0)
        self._sp.add("c", 0.0, 300.0, 15.0)
        self.toggled.connect(lambda _c: self._sp.to("c", 0.0, 1.5))

    def enterEvent(self, e):
        super().enterEvent(e)
        self._sp.to("h", 1.0)

    def leaveEvent(self, e):
        super().leaveEvent(e)
        self._sp.to("h", 0.0)

    def mousePressEvent(self, e):
        super().mousePressEvent(e)
        if e.button() == Qt.MouseButton.LeftButton and self.isEnabled():
            self._sp.to("p", 1.0)

    def mouseReleaseEvent(self, e):
        super().mouseReleaseEvent(e)
        self._sp.to("p", 0.0)

    def sizeHint(self):
        sz = super().sizeHint()
        return QSize(sz.width() + POP_SH, sz.height() + POP_SH)

    def minimumSizeHint(self):
        sz = super().minimumSizeHint()
        return QSize(min(sz.width(), 40) + POP_SH, sz.height() + POP_SH)

    def draw_content(self, p, r, fg):
        f = QFont(self.font())
        f.setBold(self.isChecked() or self.objectName() == "solid")
        p.setFont(f)
        p.setPen(fg)
        if self.objectName() == "nav":
            r = r.adjusted(16, 0, -8, 0)
            al = Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft
        else:
            r = r.adjusted(6, 0, -6, 0)
            al = Qt.AlignmentFlag.AlignCenter
        p.drawText(r, al, QFontMetrics(f).elidedText(self.text(), Qt.TextElideMode.ElideRight, max(1, int(r.width()))))

    def paintEvent(self, _):
        p = QPainter(self)
        if not self._cacheable:
            self._render(p)
            p.end()
            return
        dpr = self.devicePixelRatioF()
        sp = self._sp
        key = (
            self.objectName(), self.text(), self.width(), self.height(), self.isEnabled(), self.isChecked(),
            round(sp["h"] * 12), round(sp["p"] * 12), round(sp["c"] * 12), theme.accent.rgba(),
            self.font().toString(), dpr,
        )
        if key != self._pm_key or self._pm is None:
            pm = QPixmap(int(self.width() * dpr), int(self.height() * dpr))
            pm.setDevicePixelRatio(dpr)
            pm.fill(Qt.GlobalColor.transparent)
            q = QPainter(pm)
            self._render(q)
            q.end()
            self._pm = pm
            self._pm_key = key
        p.drawPixmap(0, 0, self._pm)
        p.end()

    def _render(self, p):
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing)
        kind = self.objectName() or "pill"
        on = self.isEnabled()
        chk = self.isChecked()
        h = self._sp["h"] if on else 0.0
        pr = self._sp["p"] if on else 0.0
        cp = self._sp["c"] if on else 0.0
        hc = max(0.0, min(1.0, h))
        B = QRectF(1, 1, self.width() - POP_SH - 1, self.height() - POP_SH - 1)
        rad = B.height() / 2 if kind != "nav" else min(14.0, B.height() / 2)
        colored = on and (kind == "solid" or chk)
        if kind == "nav" and not chk:
            if hc > 0.01:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(255, 255, 255, int(12 * hc)))
                p.drawRoundedRect(B, rad, rad)
            self.draw_content(p, B.translated(3.0 * h, 0), mix_color(QColor(MUTED), QColor(TEXT), hc))
            return
        if on:
            sh = theme.shadow()
            sh.setAlpha(255)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(sh)
            p.drawRoundedRect(B.translated(POP_OFF, POP_OFF), rad, rad)
        d = -1.0 * h + (POP_OFF + 1.0) * pr
        R = B.translated(d, d)
        if not on:
            face, fg = QColor("#1a1a1c"), QColor("#55555b")
        elif colored:
            face = mix_color(QColor(theme.accent), QColor(theme.accent).lighter(112), hc)
            fg = QColor(BG)
        else:
            face = mix_color(QColor("#000000"), QColor("#121214"), hc)
            fg = mix_color(QColor(MUTED if kind == "ghost" else TEXT), QColor(TEXT), hc)
        ink = QColor(BG) if colored else mix_color(QColor(LINE), QColor("#6a6a70"), hc)
        pw = 2.0 if colored else 1.5
        p.save()
        c = R.center()
        p.translate(c)
        p.scale(1.0 + 0.01 * pr, 1.0 - 0.02 * pr)
        p.translate(-c)
        p.setPen(QPen(ink, pw))
        p.setBrush(face)
        p.drawRoundedRect(R.adjusted(pw / 2, pw / 2, -pw / 2, -pw / 2), rad, rad)
        self.draw_content(p, R, fg)
        p.restore()


class AppDialog(QDialog):
    """Diálogo modal con el mismo lenguaje visual que el resto de VOLTONE."""

    def __init__(self, title, parent=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setModal(True)
        self.setObjectName("appDialog")
        self.setMinimumWidth(440)
        self.setStyleSheet(
            "QDialog#appDialog { background: #0b0b0d; }"
            f"QLineEdit {{ background: #070708; border: 1px solid #333338; border-radius: 14px;"
            f" padding: 10px 14px; color: {TEXT}; selection-background-color: {theme.hex}; }}"
            f"QLineEdit:focus {{ border-color: {theme.hex}; }}"
        )
        self.box = QVBoxLayout(self)
        self.box.setContentsMargins(24, 22, 24, 20)
        self.box.setSpacing(12)


class TextPromptDialog(AppDialog):
    """Reemplazo temático de QInputDialog.getText()."""

    def __init__(self, title, label, text="", parent=None, ok_text="Guardar"):
        super().__init__(title, parent)
        self._value = ""
        head = QLabel(title)
        head.setObjectName("h1")
        body = QLabel(label)
        body.setObjectName("sub")
        body.setWordWrap(True)
        self.edit = QLineEdit(text)
        self.edit.setClearButtonEnabled(True)
        self.edit.selectAll()
        self.b_cancel = PopButton("Cancelar", self)
        self.b_cancel.setObjectName("ghost")
        self.b_ok = PopButton(ok_text, self)
        self.b_ok.setObjectName("solid")
        self.b_ok.setDefault(True)
        self.b_ok.setEnabled(bool(text.strip()))
        self.b_cancel.clicked.connect(self.reject)
        self.b_ok.clicked.connect(self._accept)
        self.edit.textChanged.connect(lambda t: self.b_ok.setEnabled(bool(t.strip())))
        self.edit.returnPressed.connect(self._accept)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(self.b_cancel)
        row.addWidget(self.b_ok)
        self.box.addWidget(head)
        self.box.addWidget(body)
        self.box.addWidget(self.edit)
        self.box.addSpacing(4)
        self.box.addLayout(row)
        self.edit.setFocus()

    def _accept(self):
        value = self.edit.text().strip()
        if not value:
            return
        self._value = value
        self.accept()

    @classmethod
    def get_text(cls, parent, title, label, text="", ok_text="Guardar"):
        dlg = cls(title, label, text, parent, ok_text)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            return dlg._value, True
        return "", False


class ConfirmDialog(AppDialog):
    """Confirmación modal coherente con el tema."""

    def __init__(self, title, message, confirm_text="Confirmar", parent=None):
        super().__init__(title, parent)
        head = QLabel(title)
        head.setObjectName("h1")
        body = QLabel(message)
        body.setObjectName("sub")
        body.setWordWrap(True)
        self.b_cancel = PopButton("Cancelar", self)
        self.b_cancel.setObjectName("ghost")
        self.b_ok = PopButton(confirm_text, self)
        self.b_ok.setObjectName("solid")
        self.b_ok.setDefault(True)
        self.b_cancel.clicked.connect(self.reject)
        self.b_ok.clicked.connect(self.accept)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(self.b_cancel)
        row.addWidget(self.b_ok)
        self.box.addWidget(head)
        self.box.addWidget(body)
        self.box.addSpacing(4)
        self.box.addLayout(row)
        self.b_cancel.setFocus()

    @classmethod
    def ask(cls, parent, title, message, confirm_text="Confirmar"):
        return cls(title, message, confirm_text, parent).exec() == QDialog.DialogCode.Accepted


class IconButton(QAbstractButton):
    _pm_key = None
    _pm = None

    def __init__(self, kind, size=44, filled=False):
        super().__init__()
        self.kind = kind
        self.filled = filled
        self.setFixedSize(size + POP_SH, size + POP_SH)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self._sp = Springs(self)
        self._sp.add("h", 0.0, 520.0, 30.0)
        self._sp.add("p", 0.0, 600.0, 28.0)
        self._sp.add("q", 0.0, 300.0, 22.0)

    def set_kind(self, kind):
        if kind != self.kind:
            self.kind = kind
            self._sp.to("q", 0.0, 2.0)
            self.update()

    def enterEvent(self, e):
        super().enterEvent(e)
        self._sp.to("h", 1.0)

    def leaveEvent(self, e):
        super().leaveEvent(e)
        self._sp.to("h", 0.0)

    def mousePressEvent(self, e):
        super().mousePressEvent(e)
        if e.button() == Qt.MouseButton.LeftButton:
            self._sp.to("p", 1.0)

    def mouseReleaseEvent(self, e):
        super().mouseReleaseEvent(e)
        self._sp.to("p", 0.0)

    def paintEvent(self, _):
        p = QPainter(self)
        dpr = self.devicePixelRatioF()
        sp = self._sp
        key = (
            self.kind, self.filled, self.width(), self.height(), round(sp["h"] * 12), round(sp["p"] * 12),
            round(sp["q"] * 20), theme.accent.rgba(),
            round(theme.kick, 3) if self.filled else 0.0, dpr,
        )
        if key != self._pm_key or self._pm is None:
            pm = QPixmap(int(self.width() * dpr), int(self.height() * dpr))
            pm.setDevicePixelRatio(dpr)
            pm.fill(Qt.GlobalColor.transparent)
            q = QPainter(pm)
            self._render(q)
            q.end()
            self._pm = pm
            self._pm_key = key
        p.drawPixmap(0, 0, self._pm)
        p.end()

    def _render(self, p):
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        h = self._sp["h"]
        pr = self._sp["p"]
        q = self._sp["q"]
        hc = max(0.0, min(1.0, h))
        B = QRectF(1, 1, self.width() - POP_SH - 1, self.height() - POP_SH - 1)
        sh = theme.shadow()
        sh.setAlpha(255)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(sh)
        p.drawEllipse(B.translated(POP_OFF, POP_OFF))
        d = -1.0 * h + (POP_OFF + 1.0) * pr
        r = B.translated(d, d)
        kick = theme.kick if self.filled else 0.0
        if self.filled:
            lum = int(100 + 18 * hc) + int(45 * kick)
            bg = QColor(theme.accent).lighter(lum)
            fg = QColor(BG)
            ink = QColor(BG)
        else:
            bg = mix_color(QColor("#000000"), QColor("#121214"), hc)
            fg = QColor(TEXT)
            ink = mix_color(QColor(LINE), QColor("#6a6a70"), hc)
        pw = 2.0 if self.filled else 1.5
        sc = (1.0 + 0.03 * h) * (1.0 - 0.06 * pr) * (1.0 + 0.2 * q) * (1.0 + 0.02 * kick)
        p.save()
        c0 = r.center()
        p.translate(c0)
        p.scale(sc, sc)
        p.translate(-c0)
        p.setPen(QPen(ink, pw))
        p.setBrush(bg)
        p.drawEllipse(r.adjusted(pw / 2, pw / 2, -pw / 2, -pw / 2))
        c, s = r.center(), r.width() * 0.2
        x, y = c.x(), c.y()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(fg)
        if self.kind == "play":
            p.drawPolygon(QPolygonF([QPointF(x - s * 0.8, y - s * 1.3),
                                     QPointF(x - s * 0.8, y + s * 1.3),
                                     QPointF(x + s * 1.3, y)]))
        elif self.kind == "pause":
            p.drawRoundedRect(QRectF(x - s * 0.95, y - s * 1.2, s * 0.7, s * 2.4), 1.5, 1.5)
            p.drawRoundedRect(QRectF(x + s * 0.25, y - s * 1.2, s * 0.7, s * 2.4), 1.5, 1.5)
        elif self.kind == "next":
            p.drawPolygon(QPolygonF([QPointF(x - s * 1.2, y - s),
                                     QPointF(x - s * 1.2, y + s),
                                     QPointF(x + s * 0.5, y)]))
            p.drawRoundedRect(QRectF(x + s * 0.7, y - s, s * 0.4, s * 2), 1, 1)
        elif self.kind == "prev":
            p.drawPolygon(QPolygonF([QPointF(x + s * 1.2, y - s),
                                     QPointF(x + s * 1.2, y + s),
                                     QPointF(x - s * 0.5, y)]))
            p.drawRoundedRect(QRectF(x - s * 1.1, y - s, s * 0.4, s * 2), 1, 1)
        p.restore()


class SeekBar(QWidget):
    scrubbing = Signal(float)
    seek_requested = Signal(float)

    def __init__(self, height=20):
        super().__init__()
        self.dur = 0.0
        self.pos = 0.0
        self.a = None
        self.b = None
        self.drag = False
        self.setFixedHeight(height)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setMinimumWidth(60)
        self._sp = Springs(self)
        self._sp.add("a", 0.0, 480.0, 21.0)

    def enterEvent(self, e):
        super().enterEvent(e)
        self._sp.to("a", 1.0)

    def leaveEvent(self, e):
        super().leaveEvent(e)
        self._sp.to("a", 1.0 if self.drag else 0.0)

    def set_pos(self, t):
        if self.drag:
            return
        t = float(t)
        if self.dur > 0:
            k = 2.0 * max(1, self.width() - 12) / self.dur
            if round(t * k) == round(self.pos * k):
                self.pos = t
                return
        self.pos = t
        self.update()

    def set_duration(self, d):
        self.dur = float(d)
        self.update()

    def set_loop(self, a, b):
        self.a, self.b = a, b
        self.update()

    def _t_at(self, x):
        return min(1.0, max(0.0, (x - 6) / max(1, self.width() - 12))) * self.dur

    def mousePressEvent(self, e):
        if self.dur > 0 and e.button() == Qt.MouseButton.LeftButton:
            self.drag = True
            self.pos = self._t_at(e.position().x())
            self.scrubbing.emit(self.pos)
            self._sp.to("a", 1.0, 3.0)
            self.update()

    def mouseMoveEvent(self, e):
        if self.drag:
            self.pos = self._t_at(e.position().x())
            self.scrubbing.emit(self.pos)
            self.update()

    def mouseReleaseEvent(self, e):
        if self.drag:
            self.drag = False
            self.seek_requested.emit(self.pos)
            self.update()
            self._sp.to("a", 1.0 if self.underMouse() else 0.0)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        a = self._sp["a"]
        th = 4.0 + 2.0 * max(0.0, min(1.0, a))
        x0, x1, cy = 6.0, w - 6.0, h / 2

        def xof(t):
            return x0 + (x1 - x0) * (t / self.dur) if self.dur > 0 else x0

        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(BORDER))
        p.drawRoundedRect(QRectF(x0, cy - th / 2, x1 - x0, th), th / 2, th / 2)
        if self.dur > 0 and self.a is not None and self.b is not None:
            p.setBrush(QColor("#55555b"))
            p.drawRoundedRect(
                QRectF(xof(self.a), cy - th / 2 - 2, xof(self.b) - xof(self.a), th + 4), 4, 4
            )
        p.setBrush(theme.accent)
        p.drawRoundedRect(QRectF(x0, cy - th / 2, max(0.0, xof(self.pos) - x0), th), th / 2, th / 2)
        if self.dur > 0:
            for m in (self.a, self.b):
                if m is not None:
                    p.drawRoundedRect(QRectF(xof(m) - 1, cy - h * 0.38, 2, h * 0.76), 1, 1)
        if self.dur > 0 and a > 0.03:
            p.setBrush(theme.accent)
            r = 6.0 * a
            p.drawEllipse(QPointF(xof(self.pos), cy), r, r)
        p.end()


class AccentSlider(QSlider):
    def __init__(self, orientation=Qt.Orientation.Horizontal, parent=None):
        super().__init__(orientation, parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(22)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self._sp = Springs(self)
        self._sp.add("a", 0.0, 480.0, 21.0)
        self.sliderPressed.connect(lambda: self._sp.to("a", 1.0, 3.0))
        self.sliderReleased.connect(lambda: self._sp.to("a", 1.0 if self.isSliderDown() else 0.0))

    def enterEvent(self, e):
        super().enterEvent(e)
        self._sp.to("a", 1.0)

    def leaveEvent(self, e):
        super().leaveEvent(e)
        self._sp.to("a", 1.0 if self.isSliderDown() else 0.0)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        a = self._sp["a"]
        th = 4.0 + 2.0 * max(0.0, min(1.0, a))
        x0, x1, cy = 6.0, max(7.0, w - 6.0), h / 2
        mn, mx = self.minimum(), self.maximum()
        frac = 0.0 if mx <= mn else (self.value() - mn) / (mx - mn)
        hx = x0 + (x1 - x0) * frac
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(BORDER))
        p.drawRoundedRect(QRectF(x0, cy - th / 2, x1 - x0, th), th / 2, th / 2)
        grad = QLinearGradient(x0, 0, x1, 0)
        grad.setColorAt(0.0, theme.accent)
        grad.setColorAt(1.0, theme.accent2)
        p.setBrush(QBrush(grad))
        p.drawRoundedRect(QRectF(x0, cy - th / 2, max(0.0, hx - x0), th), th / 2, th / 2)
        rr = 6.0 + a
        p.setBrush(QColor(BG))
        p.setPen(QPen(theme.accent, 2.5))
        p.drawEllipse(QPointF(hx, cy), rr, rr)
        p.end()


class PlayControls(QWidget):
    prev = Signal()
    toggle = Signal()
    next = Signal()
    seek = Signal(float)

    def __init__(self, big=False):
        super().__init__()
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(8)
        row = QHBoxLayout()
        self.t_label = QLabel("0:00")
        self.t_label.setObjectName("muted")
        self.d_label = QLabel("0:00")
        self.d_label.setObjectName("muted")
        self.bar = SeekBar(22 if big else 18)
        self.bar.scrubbing.connect(lambda t: self.t_label.setText(fmt_time(t)))
        self.bar.seek_requested.connect(self.seek)
        row.addWidget(self.t_label)
        row.addWidget(self.bar, 1)
        row.addWidget(self.d_label)
        v.addLayout(row)
        tr = QHBoxLayout()
        self.b_prev = IconButton("prev", 52 if big else 44)
        self.b_play = IconButton("play", 68 if big else 60, filled=True)
        self.b_next = IconButton("next", 52 if big else 44)
        self.b_prev.clicked.connect(self.prev)
        self.b_play.clicked.connect(self.toggle)
        self.b_next.clicked.connect(self.next)
        tr.addStretch(1)
        tr.addWidget(self.b_prev)
        tr.addSpacing(10)
        tr.addWidget(self.b_play)
        tr.addSpacing(10)
        tr.addWidget(self.b_next)
        tr.addStretch(1)
        v.addLayout(tr)

    def set_playing(self, playing):
        self.b_play.set_kind("pause" if playing else "play")

    def set_time(self, t):
        if not self.bar.drag:
            self.t_label.setText(fmt_time(t))
        self.bar.set_pos(t)

    def set_duration(self, d):
        self.bar.set_duration(d)
        self.d_label.setText(fmt_time(d))

    def set_loop(self, a, b):
        self.bar.set_loop(a, b)


class CoverWidget(QWidget):
    def __init__(self, size, radius=22):
        super().__init__()
        self.setFixedSize(size, size)
        self.cur = placeholder(size, radius)
        self.old = None
        self.t = 1.0
        self._bounce = 0.0
        self._pulse = 0.0
        self._kick = 0.0
        self._sp = Springs(self, self._settled)
        self._sp.add("f", 1.0, 150.0, 20.0)
        self._sp.add("z", 1.0, 320.0, 26.0)
        self._sp.add("k", 0.0, 560.0, 28.0)

    def _settled(self):
        if self.old is not None:
            self.old = None

    def set_beat(self, pulse):
        self._bounce = max(0.0, min(1.0, float(pulse)))
        self.update()

    def set_pulse(self, v):
        self._pulse = max(0.0, min(1.0, float(v)))
        self.update()

    def set_kick(self, v):
        self._kick = max(0.0, min(1.0, float(v)))
        self._sp.to("k", self._kick)

    def set_pixmap(self, pm):
        if pm is self.cur:
            return
        if self.isVisible():
            self.old = self.cur
            self.cur = pm
            self._sp.jump("f", 0.0)
            self._sp.to("f", 1.0)
            self._sp.jump("z", 0.97)
            self._sp.to("z", 1.0)
        else:
            self.cur, self.old, self.t = pm, None, 1.0
            self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        f = max(0.0, min(1.0, self._sp["f"]))
        self.t = f
        sc = (1.0 + 0.025 * self._bounce + 0.045 * self._pulse ** 1.25 + 0.03 * self._sp["k"]) * self._sp["z"]
        p.save()
        p.translate(self.width() / 2, self.height() / 2)
        p.scale(sc, sc)
        p.translate(-self.width() / 2, -self.height() / 2)
        if self.old is not None:
            # giro de disco: la carátula vieja se cierra de lado y la nueva se abre
            pm, x = (self.old, 1.0 - f * 2.0) if f < 0.5 else (self.cur, (f - 0.5) * 2.0)
            x = max(0.02, x * x * (3.0 - 2.0 * x))
            cx = self.width() / 2
            p.translate(cx, 0)
            p.scale(x, 1.0)
            p.translate(-cx, 0)
            p.setOpacity(0.35 + 0.65 * x)
            p.drawPixmap(0, 0, pm)
        else:
            p.drawPixmap(0, 0, self.cur)
        p.restore()
        p.end()


class ElidedLabel(QLabel):
    def __init__(self, text=""):
        super().__init__()
        self._full = text
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        QLabel.setText(self, text)

    def setText(self, t):
        self._full = t
        self._elide()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._elide()

    def _elide(self):
        QLabel.setText(self, self.fontMetrics().elidedText(self._full, Qt.TextElideMode.ElideRight, max(10, self.width())))


class ClickableFrame(QFrame):
    clicked = Signal()

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()


class AnimatedStack(QWidget):
    def __init__(self):
        super().__init__()
        self.pages = []
        self.cur = -1
        self.group = None
        self._tr = None
        self._spr = None

    def add_page(self, w):
        w.setParent(self)
        self.pages.append(w)
        if self.cur < 0:
            self.cur = 0
            w.setGeometry(self.rect())
            w.show()
        else:
            w.hide()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self.group is None and 0 <= self.cur < len(self.pages):
            self.pages[self.cur].setGeometry(self.rect())

    def go(self, idx):
        if idx == self.cur or not (0 <= idx < len(self.pages)):
            return
        self._finish()
        old, new = self.pages[self.cur], self.pages[idx]
        d = 1 if idx > self.cur else -1
        self.cur = idx
        off = int(min(48, self.rect().width() * 0.04)) * d
        new.setGeometry(self.rect())
        new.move(off, 0)
        new.show()
        new.raise_()
        en = QGraphicsOpacityEffect(new)
        eo = QGraphicsOpacityEffect(old)
        en.setOpacity(0.0)
        eo.setOpacity(1.0)
        new.setGraphicsEffect(en)
        old.setGraphicsEffect(eo)
        self._tr = (new, old, en, eo, off)
        self._spr = Spring(0.0, 230.0, 29.0)
        self._spr.target = 1.0
        self.group = True
        Motion.add(self._step)

    def _step(self, dt):
        if not self.group or self._tr is None:
            return False
        new, old, en, eo, off = self._tr
        sp = self._spr
        sp.step(dt)
        t = sp.x
        new.move(int(round(off * (1.0 - t))), 0)
        old.move(int(round(-off * 0.6 * min(1.0, max(0.0, t)))), 0)
        en.setOpacity(max(0.0, min(1.0, t * 1.5)))
        eo.setOpacity(max(0.0, min(1.0, 1.0 - t * 2.0)))
        if sp.settled:
            self._finish()
            return False
        return True

    def _finish(self):
        self.group = None
        self._tr = None
        for i, w in enumerate(self.pages):
            w.setGraphicsEffect(None)
            if i == self.cur:
                w.setGeometry(self.rect())
                w.show()
            else:
                w.hide()


class TrackDelegate(QStyledItemDelegate):
    ROW_H = 64

    def __init__(self, parent=None):
        super().__init__(parent)
        self.playing = -1
        self.progress = 0.0

    def sizeHint(self, option, index):
        return QSize(option.rect.width(), self.ROW_H)

    def paint(self, p, option, index):
        p.save()
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        r = QRectF(option.rect).adjusted(4, 2, -4, -2)
        playing = index.row() == self.playing
        if playing:
            bg, ln = QColor("#101012"), QColor("#55555b")
        elif option.state & QStyle.StateFlag.State_Selected:
            bg, ln = QColor("#0b0b0c"), QColor(LINE)
        elif option.state & QStyle.StateFlag.State_MouseOver:
            bg, ln = QColor("#070708"), QColor("#2a2a2d")
        else:
            bg = ln = None
        if bg:
            p.setPen(QPen(ln, 1.2))
            p.setBrush(bg)
            p.drawRoundedRect(r, 14, 14)
        if playing and self.progress > 0.0:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(BORDER))
            p.drawRoundedRect(QRectF(r.left() + 16, r.bottom() - 6, r.width() - 32, 2.5), 1.25, 1.25)
            p.setBrush(theme.accent)
            p.drawRoundedRect(QRectF(r.left() + 16, r.bottom() - 6, max(2.5, (r.width() - 32) * min(1.0, self.progress)), 2.5), 1.25, 1.25)
        th = QRectF(r.left() + 8, r.top() + 8, 44, 44)
        pm = index.data(Qt.ItemDataRole.DecorationRole)
        p.drawPixmap(th.toRect(), pm if isinstance(pm, QPixmap) and not pm.isNull() else placeholder(88, 18))
        tx = th.right() + 14
        width = int(r.right() - tx - 30)
        title = index.data(Qt.ItemDataRole.DisplayRole) or ""
        artist = index.data(Qt.ItemDataRole.UserRole) or ""
        f = QFont(option.font)
        f.setPixelSize(14)
        f.setBold(playing)
        p.setFont(f)
        p.setPen(QColor(TEXT))
        p.drawText(QRectF(tx, r.top() + 10, width, 20),
                   Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                   QFontMetrics(f).elidedText(title, Qt.TextElideMode.ElideRight, width))
        f2 = QFont(option.font)
        f2.setPixelSize(12)
        p.setFont(f2)
        p.setPen(QColor(MUTED))
        p.drawText(QRectF(tx, r.top() + 31, width, 18),
                   Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                   QFontMetrics(f2).elidedText(artist, Qt.TextElideMode.ElideRight, width))
        if playing:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(theme.accent)
            p.drawEllipse(QPointF(r.right() - 16, r.center().y()), 4, 4)
        p.restore()


class LyricsDelegate(QStyledItemDelegate):
    def __init__(self, view):
        super().__init__(view)
        self.view = view

    def sizeHint(self, option, index):
        w = max(80, self.view.viewport().width() - 28)
        f = QFont(option.font)
        f.setPixelSize(24)
        f.setBold(True)
        br = QFontMetrics(f).boundingRect(QRect(0, 0, w, 1000), Qt.TextFlag.TextWordWrap,
                                          index.data(Qt.ItemDataRole.DisplayRole) or "")
        return QSize(w, max(34, br.height() + 14))

    def paint(self, p, option, index):
        view = self.view
        row = index.row()
        active = row == view.active
        lin = view.reveal_lin(row)
        if lin <= 0.0:
            return
        t = view._sp["t"]
        prog = t if active else ((1.0 - t) if row == view._prev else 0.0)
        pc = max(0.0, min(1.0, prog))
        kk = view._kick if active else 0.0
        rv = ease_out_back(lin, 0.6) if lin < 1.0 else 1.0
        sc = max(0.5, (18.0 + 6.0 * prog) / 24.0) * (1.0 + 0.008 * kk)
        f = QFont(option.font)
        f.setPixelSize(24)
        f.setBold(pc > 0.45)
        p.save()
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing)
        r = QRectF(option.rect).translated(0, (1.0 - rv) * 8.0)
        if lin < 1.0:
            p.setOpacity(min(1.0, lin * 1.6))
        dist = abs(row - view.active) if view.active >= 0 else 99
        dim = QColor(MUTED)
        hot = QColor("#ffffff")
        col = mix_color(dim, hot, pc)
        col.setAlphaF(max(0.22, 1.0 - dist * 0.16) * (0.6 + 0.4 * pc))
        if active and pc > 0.05:
            lf = view.line_frac(row) if active else 1.0
            bar_w = r.width() * 0.34 * max(0.0, prog)
            bar_h = 2.5 + 1.5 * kk
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(theme.tint(int(min(255.0, (26 + 14 * kk) * pc))))
            p.drawRoundedRect(QRectF(r.center().x() - r.width() * 0.5, r.top(), r.width(), r.height()), 14, 14)
            bx = r.center().x() - bar_w / 2
            p.setBrush(theme.tint(int(60 * pc)))
            p.drawRoundedRect(QRectF(bx, r.bottom() - 4, bar_w, bar_h), bar_h / 2, bar_h / 2)
            p.setBrush(theme.tint(int(230 * pc)))
            p.drawRoundedRect(QRectF(bx, r.bottom() - 4, max(bar_h, bar_w * lf), bar_h), bar_h / 2, bar_h / 2)
        p.setFont(f)
        p.setPen(col)
        p.translate(r.center())
        p.scale(sc, sc)
        p.drawText(
            QRectF(-r.width() / (2 * sc), -r.height() / (2 * sc), r.width() / sc, r.height() / sc),
            Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap,
            index.data(Qt.ItemDataRole.DisplayRole) or "",
        )
        p.restore()


class LyricsView(QListWidget):
    def __init__(self):
        super().__init__()
        self.active = -1
        self._prev = -1
        self._kick = 0.0
        self._reveal0 = None
        self.setItemDelegate(LyricsDelegate(self))
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._sp = Springs(self.viewport())
        self._sp.add("t", 1.0, 240.0, 28.0)
        self._scroll = Spring(0.0, 150.0, 25.0)
        self._scrolling = False

    def set_pos(self, t, lines):
        """Posición de reproducción: la barra de la línea activa se va llenando."""
        self._pos, self._lines = float(t), lines
        it = self.item(self.active) if self.active >= 0 else None
        if it is not None:
            self.viewport().update(self.visualItemRect(it))

    def line_frac(self, row):
        lines = getattr(self, "_lines", None)
        if not lines or not (0 <= row < len(lines)):
            return 1.0
        t0 = lines[row][0]
        t1 = lines[row + 1][0] if row + 1 < len(lines) else t0 + 4.0
        return max(0.0, min(1.0, (getattr(self, "_pos", t0) - t0) / max(0.3, min(t1 - t0, 12.0))))

    def reset_active(self):
        self.active = self._prev = -1
        self._sp.jump("t", 1.0)

    def set_active(self, idx):
        if idx == self.active:
            return
        self._prev = self.active
        self.active = idx
        self._sp.jump("t", 0.0)
        self._sp.to("t", 1.0)
        item = self.item(idx)
        if item is not None:
            sb = self.verticalScrollBar()
            r = self.visualItemRect(item)
            target = max(sb.minimum(), min(sb.maximum(), sb.value() + r.center().y() - self.viewport().height() // 2))
            sp = self._scroll
            if not self._scrolling:
                sp.x = float(sb.value())
                sp.v = 0.0
            sp.target = float(target)
            self._scrolling = True
            Motion.add(self._scroll_step)

    def _scroll_step(self, dt):
        if not self._scrolling:
            return False
        sp = self._scroll
        sp.step(dt)
        sb = self.verticalScrollBar()
        sb.setValue(int(round(sp.x)))
        if sp.settled:
            sb.setValue(int(round(sp.target)))
            self._scrolling = False
            return False
        return True

    def set_kick(self, v):
        v = max(0.0, min(1.0, float(v)))
        if abs(v - self._kick) < 0.01:
            return
        self._kick = v
        it = self.item(self.active) if self.active >= 0 else None
        if it is not None:
            self.viewport().update(self.visualItemRect(it))

    def reveal(self):
        self._reveal0 = time.monotonic()
        Motion.add(self._reveal_step)

    def reveal_lin(self, row):
        if self._reveal0 is None or row > 28:
            return 1.0
        return max(0.0, min(1.0, (time.monotonic() - self._reveal0 - row * 0.03) / 0.4))

    def _reveal_step(self, dt):
        if self._reveal0 is None:
            return False
        if time.monotonic() - self._reveal0 > 1.7:
            self._reveal0 = None
            self.viewport().update()
            return False
        self.viewport().update()
        return True


class PlaylistDelegate(QStyledItemDelegate):
    ROW_H = 80

    def __init__(self, parent=None):
        super().__init__(parent)
        self.playing_pid = None
        self.viewing_pid = None

    def sizeHint(self, option, index):
        return QSize(option.rect.width(), self.ROW_H)

    def paint(self, p, option, index):
        p.save()
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        r = QRectF(option.rect).adjusted(4, 3, -4, -3)
        pid = index.data(Qt.ItemDataRole.UserRole)
        if option.state & QStyle.StateFlag.State_Selected:
            bg, ln = QColor("#101012"), QColor("#55555b")
        elif option.state & QStyle.StateFlag.State_MouseOver:
            bg, ln = QColor("#0a0a0b"), QColor("#45454a")
        else:
            bg, ln = QColor("#000000"), QColor(LINE)
        p.setPen(QPen(ln, 1.2))
        p.setBrush(bg)
        p.drawRoundedRect(r, 16, 16)
        th = QRectF(r.left() + 10, r.top() + 10, 54, 54)
        pm = index.data(Qt.ItemDataRole.DecorationRole)
        p.drawPixmap(th.toRect(), pm if isinstance(pm, QPixmap) and not pm.isNull() else placeholder(108, 20))
        tx = th.right() + 16
        width = int(r.right() - tx - 24)
        badge = str(index.data(Qt.ItemDataRole.UserRole + 2) or "")
        badge_w = 0
        if badge:
            fb = QFont(option.font)
            fb.setPixelSize(9)
            fb.setBold(True)
            fb.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 0.7)
            badge_w = QFontMetrics(fb).horizontalAdvance(badge) + 16
            br = QRectF(r.right() - 18 - badge_w, r.top() + 14, badge_w, 18)
            accent = QColor(theme.accent) if badge == "LOCAL" else QColor(MUTED)
            fill = QColor(accent)
            fill.setAlpha(34)
            p.setPen(QPen(accent, 1))
            p.setBrush(fill)
            p.drawRoundedRect(br, 9, 9)
            p.setFont(fb)
            p.setPen(accent)
            p.drawText(br, Qt.AlignmentFlag.AlignCenter, badge)
            badge_w += 10
        title_w = max(20, width - badge_w)
        f = QFont(option.font)
        f.setPixelSize(16)
        f.setBold(True)
        p.setFont(f)
        p.setPen(QColor(TEXT))
        p.drawText(QRectF(tx, r.top() + 14, title_w, 22),
                   Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                   QFontMetrics(f).elidedText(index.data(Qt.ItemDataRole.DisplayRole) or "", Qt.TextElideMode.ElideRight, title_w))
        f2 = QFont(option.font)
        f2.setPixelSize(12)
        p.setFont(f2)
        p.setPen(QColor(MUTED))
        sub = index.data(Qt.ItemDataRole.UserRole + 1) or ""
        if pid == self.playing_pid:
            sub += "  ·  sonando"
        elif pid == self.viewing_pid:
            sub += "  ·  abierta"
        p.drawText(QRectF(tx, r.top() + 40, width, 18),
                   Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, sub)
        if pid == self.playing_pid:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(theme.accent)
            p.drawEllipse(QPointF(r.right() - 18, r.center().y()), 4, 4)
        p.restore()


class VolumeBars(QWidget):
    def __init__(self, bars=7):
        super().__init__()
        self.bars = bars
        self.setFixedSize(bars * 9 + 2, 34)
        self.levels = np.zeros(bars)
        self.value = 70

    def set_levels(self, lv):
        if len(lv) >= self.bars:
            step = len(lv) / self.bars
            self.levels = np.array([
                float(np.mean(lv[int(i * step):max(int((i + 1) * step), int(i * step) + 1)]))
                for i in range(self.bars)
            ])
        else:
            self.levels = np.resize(np.asarray(lv, dtype=float), self.bars) if len(lv) else np.zeros(self.bars)
        self.update()

    def set_value(self, v):
        self.value = v
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        draw_eq_bars(
            p, QRectF(1, 1, self.width() - 2, self.height() - 2), self.levels,
            max(0.0, self.value / 100.0), self.bars, mode="up", gap=3.0, max_bw=5.0, single=True,
        )
        p.end()


class VolumeButton(PopButton):
    _cacheable = False

    def __init__(self, bars=6):
        super().__init__("")
        self.setObjectName("pill")
        self.bars = bars
        self.levels = np.zeros(bars)
        self.value = 70
        self.setFixedHeight(46)
        self.setMinimumWidth(92)
        self.setToolTip("Volumen: clic para abrir el control grande (V) · F6/F7")
        self.morph_hidden = False

    def set_levels(self, lv):
        if len(lv) >= self.bars:
            step = len(lv) / self.bars
            self.levels = np.array([
                float(np.mean(lv[int(i * step):max(int((i + 1) * step), int(i * step) + 1)]))
                for i in range(self.bars)
            ])
        else:
            self.levels = np.resize(np.asarray(lv, dtype=float), self.bars) if len(lv) else np.zeros(self.bars)
        self.update()

    def set_value(self, v):
        self.value = int(v)
        self.update()

    def paintEvent(self, e):
        if self.morph_hidden:
            return
        super().paintEvent(e)

    def draw_content(self, p, r, fg):
        pad = 15.0
        box = QRectF(r.left() + pad, r.top() + 7.0, max(4.0, r.width() - 2 * pad), max(4.0, r.height() - 14.0))
        draw_eq_bars(p, box, self.levels, max(0.0, self.value / 100.0), self.bars, mode="up",
                     gap=6.0, max_bw=6.0, single=True)


class WarnGlitch(QWidget):
    def __init__(self, message="No se encontraron letras para esta canción"):
        super().__init__()
        self.message = message
        self.levels = np.zeros(BARS if 'BARS' in dir() else 48)
        self._energy = 0.0
        self._t = 0.0
        self._bounce = 0.0

    def set_message(self, message):
        self.message = message
        self.update()

    def _glow_pm(self, gr, e):
        cache = self.__dict__.setdefault("_glow_cache", {})
        eq = int(round(max(0.0, min(1.0, e)) * 24))
        R = int(round(gr))
        key = (R, eq, theme.accent.rgba())
        pm = cache.get(key)
        if pm is None:
            ee = eq / 24.0
            side = 2 * R + 4
            pm = QPixmap(side, side)
            pm.fill(Qt.GlobalColor.transparent)
            q = QPainter(pm)
            q.setRenderHint(QPainter.RenderHint.Antialiasing)
            c = side / 2.0
            glow = QRadialGradient(QPointF(c, c), R)
            glow.setColorAt(0.0, theme.tint(int(70 + 150 * ee)))
            glow.setColorAt(0.45, theme.tint(int(28 + 65 * ee)))
            glow.setColorAt(1.0, QColor(0, 0, 0, 0))
            q.setPen(Qt.PenStyle.NoPen)
            q.setBrush(QBrush(glow))
            q.drawEllipse(QPointF(c, c), R, R)
            q.end()
            if len(cache) >= 16:
                cache.clear()
            cache[key] = pm
        return pm

    def set_levels(self, lv):
        self.levels = lv
        self.update()

    def set_beat(self, pulse):
        self._bounce = max(0.0, min(1.0, float(pulse)))
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        energy = float(np.clip(np.mean(self.levels) * 3.0, 0, 1)) if len(self.levels) else 0.0
        self._energy = self._energy * 0.74 + energy * 0.26
        e = self._energy
        base = min(w, h) * 0.17
        cx, cy = w / 2, h * 0.40
        s = base * (1.0 + 0.12 * e + 0.12 * self._bounce)
        dx = 0
        dy = 0
        ang = 0
        gr = s * 3.1
        p.save()
        p.translate(cx + dx, cy + dy)
        p.rotate(ang)
        gpm = self._glow_pm(gr, e)
        p.drawPixmap(QPointF(-gpm.width() / 2.0, -gpm.height() / 2.0), gpm)
        pts = [QPointF(0, -s * 0.92), QPointF(-s * 0.98, s * 0.80), QPointF(s * 0.98, s * 0.80)]
        path = rounded_polygon(pts, s * 0.40)
        edge = QColor(theme.accent).lighter(165)
        edge.setAlpha(235)
        p.setPen(QPen(edge, max(1.6, s * 0.075), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.setBrush(QColor(theme.accent))
        p.drawPath(path)
        f = QFont()
        f.setPixelSize(max(9, int(s * 1.08)))
        f.setBold(True)
        p.setFont(f)
        p.setPen(QColor(BG))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawText(QRectF(-s, -s * 0.74, 2 * s, s * 1.42), Qt.AlignmentFlag.AlignCenter, "!")
        p.restore()
        f2 = QFont()
        f2.setPixelSize(14)
        p.setFont(f2)
        p.setPen(QColor(MUTED))
        p.drawText(QRectF(24, cy + base * 1.75, w - 48, 80),
                   Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap, self.message)
        p.end()


class FlameLayer(QWidget):
    """Capa transparente (no recibe ratón) que pinta la luz y las partículas de la lava por encima de toda la interfaz."""

    def __init__(self, parent, backdrop):
        super().__init__(parent)
        self.backdrop = backdrop
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        backdrop.flames = self

    def paintEvent(self, ev):
        _t0 = time.perf_counter()
        p = QPainter(self)
        self.backdrop.paint_flames(p, ev.rect())
        p.end()
        self.backdrop._pt_acc += time.perf_counter() - _t0


class Backdrop(QWidget):
    MAX_PARTICLES = 150
    PERF_UP_S = 0.012       # si pintar el fondo cuesta más de ~12 ms por tick, se baja la calidad
    PERF_DOWN_S = 0.004     # y si cuesta menos de ~4 ms durante un buen rato, se sube
    VEIL_BASE = 250
    VEIL_RANGE = 128

    def __init__(self, parent=None):
        super().__init__(parent)
        self.src = None
        self.oldsrc = None
        self._pm = None
        self._oldpm = None
        self._fitsize = None
        self._base = None
        self._dirty = True
        self._hype_v = 0.0
        self._hype_t = 0.0
        self.t = 1.0
        self.particles = []
        self._perf = 0          # 0 = máxima calidad, 2 = ahorro (menos fps y partículas)
        self._pt_acc = 0.0
        self._pt_ema = 0.0
        self._pt_hi = self._pt_lo = 0
        self._mid = 0.0
        self._treb = 0.0
        self._spawn_frac = 0.0
        self._glow = 0.0
        self._glow_h = 0.0
        self._glow_tgt = 0.0
        self._last_lv = 0.0
        self._m_last = time.monotonic()
        self._kick = 0.0
        self._t0 = time.monotonic()
        self._shapes = []
        self._frame_t = 0.0
        self._prev_rects = []
        self._prev_flame = []
        self._sig = None
        self._veil_q = self.VEIL_BASE
        self._sprites = {}
        self._idle_since = time.monotonic()
        self._frozen = False
        self._awake = True
        self._fast = False
        self._prev_rects_had_particles = False
        self.flames = None
        self._window_opacity = 1.0
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, True)
        self.anim = QVariantAnimation(self)
        self.anim.setDuration(560)
        self.anim.setEasingCurve(QEasingCurve.Type.InOutQuad)
        self.anim.setStartValue(0.0)
        self.anim.setEndValue(1.0)
        self.anim.valueChanged.connect(self._tick)
        self.anim.finished.connect(self._done)
        self._motion = QTimer(self)
        self._motion.timeout.connect(self._on_motion)
        self._set_motion_rate()

    def _max_p(self):
        return int(self.MAX_PARTICLES * (1.0, 0.68, 0.42)[self._perf])

    def _govern(self):
        """Gobernador: mide cuánto cuesta pintar el fondo y ajusta fps/partículas para no saturar CPUs lentas."""
        self._pt_ema = self._pt_ema * 0.85 + self._pt_acc * 0.15
        self._pt_acc = 0.0
        if not self._fast:
            self._pt_hi = self._pt_lo = 0
            return
        if self._pt_ema > self.PERF_UP_S:
            self._pt_hi += 1
            self._pt_lo = 0
        elif self._pt_ema < self.PERF_DOWN_S:
            self._pt_lo += 1
            self._pt_hi = 0
        else:
            self._pt_hi = self._pt_lo = 0
        if self._pt_hi >= 40 and self._perf < 2:           # ~1,5 s seguidos por encima del presupuesto
            self._perf += 1
            self._pt_hi = 0
            self._set_motion_rate()
        elif self._pt_lo >= 300 and self._perf > 0:        # ~10 s holgados
            self._perf -= 1
            self._pt_lo = 0
            self._set_motion_rate()

    def _set_motion_rate(self):
        ms = int((BUSY_MOTION_MS if self._fast else IDLE_MOTION_MS) * (1.0, 1.5, 2.0)[self._perf])
        if not self._awake or ms <= 0 or (self._frozen and not self._fast):
            self._motion.stop()
            return
        if self._motion.interval() != ms or not self._motion.isActive():
            self._motion.start(ms)

    def set_fast(self, fast):
        fast = bool(fast)
        if fast == self._fast:
            return
        self._fast = fast
        if fast:
            self._frozen = False
            self._idle_since = None
            self._m_last = time.monotonic()
        else:
            self._idle_since = time.monotonic()
        self._set_motion_rate()

    def sleep(self):
        self._awake = False
        self._motion.stop()
        if self.anim.state() == QVariantAnimation.State.Running:
            self.anim.stop()
            self.t = 1.0
            self._done()
        self.particles = []
        self._glow = self._glow_h = 0.0
        self._prev_rects = []
        self._prev_flame = []
        self._sig = None
        for sh in self._shapes:
            sh["ks"].snap(0.0)
            sh["spin"].snap(0.0)

    def wake(self):
        self._awake = True
        self._m_last = time.monotonic()
        self._frozen = False
        self._idle_since = None if self._fast else self._m_last
        self._prev_rects = []
        self._prev_flame = []
        self._sig = None
        self._set_motion_rate()
        self.update()

    def _veil_target(self):
        v = int(self.VEIL_BASE - self.VEIL_RANGE * min(1.0, self._hype_v * 1.8))
        return max(58, v) & ~1

    def _on_motion(self):
        if not self._awake or not self.isVisible():
            return
        now = time.monotonic()
        dt = min(0.2, max(0.0, now - self._m_last))
        self._m_last = now
        quiet = (now - self._last_lv) > 0.25 or self._glow_tgt < 0.03
        tau = 0.30 if quiet else 3.3
        k = math.exp(-dt / tau)
        if self._glow > 0.0:
            self._glow *= k
            if self._glow < 0.008:
                self._glow = 0.0
        if self._glow_h > 0.0:
            self._glow_h *= k
            if self._glow_h < 0.008:
                self._glow_h = 0.0
        self._step_hype(dt)
        self._step_shapes(dt)
        self._govern()
        self._frame_t += dt
        q = self._veil_target()
        if q != self._veil_q:
            self._veil_q = q
            self._prev_rects = self._shape_rects()
            self._prev_flame = self._flame_rects()
            self._sig = None
            self.update()
        else:
            self._invalidate()
        if (not self._fast and IDLE_FREEZE_S > 0 and self._idle_since is not None
                and now - self._idle_since > IDLE_FREEZE_S):
            self._frozen = True
            self._motion.stop()

    def _on_kick(self, v):
        self._ensure_shapes()
        for sh in self._shapes:
            sh["ks"].v += 0.9 * v * (0.55 + 0.45 * sh["d"])
            sh["spin"].v += random.choice((-1.0, 1.0)) * 22.0 * v * sh["d"]

    def _step_shapes(self, dt):
        for sh in self._shapes:
            a, b = sh["ks"], sh["spin"]
            a.target = self._kick
            if not a.settled:
                a.step(dt)
            if not b.settled:
                b.step(dt)

    def _shape_state(self, sh, t, w, h, base, k):
        px = (sh["x"] + sh["vx"] * t) % 1.0
        py = (sh["y"] + sh["vy"] * t) % 1.0
        edge = min(px, 1.0 - px, py, 1.0 - py)
        fade = max(0.0, min(1.0, edge / 0.13))
        if fade <= 0.001:
            return None
        breathe = 0.06 * math.sin(t * 0.55 + sh["ph"])
        ks = max(-0.3, min(1.5, sh["ks"].x))
        return px, py, fade, base * sh["s"] * (1.0 + breathe + sh["g"] * ks)

    @staticmethod
    def _shape_rect(px, py, s, w, h):
        r = int(s * 1.5) + 5
        return QRect(int(px * w) - r, int(py * h) - r, 2 * r, 2 * r)

    def _scene_rects(self):
        return self._shape_rects() + self._flame_rects()

    def _shape_rects(self):
        w, h = self.width(), self.height()
        out = []
        if w < 2 or h < 2:
            return out
        self._ensure_shapes()
        base = min(w, h)
        t = self._frame_t
        k = self._kick
        for sh in self._shapes:
            st = self._shape_state(sh, t, w, h, base, k)
            if st is not None:
                out.append(self._shape_rect(st[0], st[1], st[3], w, h))
        return out

    def _flame_rects(self):
        """Zonas ocupadas por el brillo de lava y las partículas (se pintan en la capa superior)."""
        w, h = self.width(), self.height()
        out = []
        if w < 2 or h < 2:
            return out
        if theme.particles and self._glow > 0.008:
            rise = max(0.08, 0.06 + 0.14 * self._glow_h)
            y0 = max(0, int(h * (1.0 - rise)) - 2)
            out.append(QRect(0, y0, w, h - y0))
        if self.particles:
            tiles = set()
            for pt in self.particles:
                r = pt["size"] * 1.5 + 4.0
                x, y = pt["x"], pt["y"]
                for tx in range(int(x - r) >> 5, (int(x + r) >> 5) + 1):
                    for ty in range(int(y - r) >> 5, (int(y + r) >> 5) + 1):
                        tiles.add((tx, ty))
            out.extend(QRect(tx << 5, ty << 5, 32, 32) for tx, ty in tiles)
        return out

    def _invalidate(self):
        if not self._awake:
            return
        sig = (self._frame_t, self._kick, int(self._glow * 400), int(self._glow_h * 400), self._veil_q)
        if sig == self._sig and not self.particles and not self._prev_rects_had_particles:
            return
        self._sig = sig
        cur, curf = self._shape_rects(), self._flame_rects()
        reg = QRegion()
        for r in cur:
            reg = reg.united(r)
        for r in self._prev_rects:
            reg = reg.united(r)
        regf = QRegion()
        for r in curf:
            regf = regf.united(r)
        for r in self._prev_flame:
            regf = regf.united(r)
        self._prev_rects, self._prev_flame = cur, curf
        self._prev_rects_had_particles = bool(self.particles)
        if not reg.isEmpty():
            self.update(reg)
        if not regf.isEmpty():
            self._upd_flames(regf)

    def _upd_flames(self, region=None):
        fl = self.flames
        if fl is not None and fl.isVisible():
            fl.update(region) if region is not None else fl.update()

    def _tick(self, v):
        self.t = float(v)
        self._dirty = True
        self.update()

    def _done(self):
        self.oldsrc = self._oldpm = None
        self._dirty = True
        self.update()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._dirty = True
        self._prev_rects = []
        self._prev_flame = []
        self._sig = None

    def set_source(self, pm):
        if pm is None or pm.isNull():
            self.src = self.oldsrc = self._pm = self._oldpm = None
            self._fitsize = None
            self.t = 1.0
            self._dirty = True
            self.update()
            return
        if self.src is None or not self.isVisible():
            self.src = pm
            self.oldsrc = None
            self._pm = self._oldpm = None
            self._fitsize = None
            self.t = 1.0
            self._dirty = True
            self.update()
            return
        self.oldsrc = self.src
        self.src = pm
        self._oldpm = self._pm
        self._pm = None
        self._fitsize = None
        self.t = 0.0
        self.anim.stop()
        self.anim.start()

    def _fit(self, src):
        if src is None:
            return None
        return src.scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                          Qt.TransformationMode.SmoothTransformation)

    def _ensure(self):
        if self._fitsize != self.size():
            self._pm = self._oldpm = None
            self._fitsize = self.size()
        if self._pm is None and self.src is not None:
            self._pm = self._fit(self.src)
        if self._oldpm is None and self.oldsrc is not None:
            self._oldpm = self._fit(self.oldsrc)

    def set_kick(self, v):
        v = max(0.0, min(1.0, float(v)))
        if v != self._kick:
            if v > 0.45 and self._kick <= 0.45:
                self._on_kick(v)
            self._kick = v
            self._invalidate()

    def _ensure_shapes(self):
        if self._shapes:
            return
        rnd = random.Random(23)
        rs = random.Random(7)
        kinds = ("ring", "hex", "tri", "circ", "sq", "ring")
        for i, k in enumerate(kinds):
            depth = rnd.choice((0.55, 0.8, 1.0))
            self._shapes.append({
                "k": k, "i": i, "d": depth,
                "x": rnd.uniform(0.10, 0.90),
                "y": rnd.uniform(0.12, 0.88),
                "s": rnd.uniform(0.06, 0.115) * (0.8 + 0.45 * depth),
                "rot": rnd.uniform(0.0, 360.0),
                "vr": rnd.uniform(-4.0, 4.0) * depth,
                "ph": rnd.uniform(0.0, 6.283),
                "g": rnd.uniform(0.12, 0.30),
                "vx": rnd.uniform(-0.012, 0.012) * depth,
                "vy": rnd.uniform(-0.012, 0.012) * depth,
                "ks": Spring(0.0, 260.0 + 220.0 * rs.random(), 18.0 + 6.0 * rs.random()),
                "spin": Spring(0.0, 38.0, 5.0),
            })

    def _poly(self, k, s):
        n = {"tri": (3, -90.0), "sq": (4, -45.0), "pent": (5, -90.0), "hex": (6, 0.0)}.get(k)
        if not n:
            return None
        cnt, a0 = n
        return QPolygonF([
            QPointF(s * math.cos(math.radians(a0 + 360.0 * j / cnt)),
                    s * math.sin(math.radians(a0 + 360.0 * j / cnt))) for j in range(cnt)
        ])

    def _shape_sprite(self, kind, s, col, a):
        rq = max(4.0, round(s * 2.0) / 2.0)
        aq = min(255, ((a >> 2) << 2) + 2)
        key = (kind, rq, aq, col.rgba())
        hit = self._sprites.get(key)
        if hit is not None:
            self._sprites[key] = hit  # move to end not needed for dict
            return hit
        half = int(rq * 1.5) + 4
        pm = QPixmap(2 * half, 2 * half)
        pm.fill(Qt.GlobalColor.transparent)
        q = QPainter(pm)
        q.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        q.translate(half, half)
        line = QColor(col)
        line.setAlpha(aq)
        glow = QRadialGradient(QPointF(0.0, 0.0), rq * 1.5)
        g0 = QColor(col)
        g0.setAlpha(int(aq * 0.50))
        gm = QColor(col)
        gm.setAlpha(int(aq * 0.14))
        glow.setColorAt(0.0, g0)
        glow.setColorAt(0.5, gm)
        glow.setColorAt(1.0, QColor(0, 0, 0, 0))
        if kind == "ring":
            q.setPen(Qt.PenStyle.NoPen)
            q.setBrush(QBrush(glow))
            q.drawEllipse(QPointF(0.0, 0.0), rq * 1.35, rq * 1.35)
            q.setPen(QPen(line, 1.8))
            q.setBrush(Qt.BrushStyle.NoBrush)
            q.drawEllipse(QPointF(0.0, 0.0), rq, rq)
            inner = QColor(col)
            inner.setAlpha(int(aq * 0.55))
            q.setPen(QPen(inner, 1.2))
            q.drawEllipse(QPointF(0.0, 0.0), rq * 0.52, rq * 0.52)
        else:
            q.setPen(QPen(line, 1.8))
            q.setBrush(QBrush(glow))
            q.drawEllipse(QPointF(0.0, 0.0), rq, rq)
        q.end()
        self._sprites[key] = (pm, half)
        while len(self._sprites) > 120:
            self._sprites.pop(next(iter(self._sprites)))
        return pm, half

    def _draw_geo(self, p, t, clip):
        self._ensure_shapes()
        w, h = max(self.width(), 1), max(self.height(), 1)
        base = min(w, h)
        k = self._kick
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        for sh in self._shapes:
            st = self._shape_state(sh, t, w, h, base, k)
            if st is None:
                continue
            px, py, fade, s = st
            if not clip.intersects(self._shape_rect(px, py, s, w, h)):
                continue
            a = min(255, int((94 + 128 * max(0.0, min(1.3, sh["ks"].x))) * fade * sh["d"]))
            col = QColor(theme.accent if sh["i"] % 2 == 0 else theme.accent2)
            if sh["k"] in ("ring", "circ"):
                if a <= 0:
                    continue
                pm, half = self._shape_sprite(sh["k"], s, col, a)
                p.drawPixmap(QPointF(px * w - half, py * h - half), pm)
                continue
            poly = self._poly(sh["k"], s)
            if not poly:
                continue
            line = QColor(col)
            line.setAlpha(a)
            glow = QRadialGradient(QPointF(0.0, 0.0), s * 1.5)
            g0 = QColor(col)
            g0.setAlpha(int(a * 0.50))
            gm = QColor(col)
            gm.setAlpha(int(a * 0.14))
            glow.setColorAt(0.0, g0)
            glow.setColorAt(0.5, gm)
            glow.setColorAt(1.0, QColor(0, 0, 0, 0))
            p.save()
            p.translate(px * w, py * h)
            p.rotate(sh["rot"] + sh["vr"] * t + sh["spin"].x)
            p.setPen(QPen(line, 1.8))
            p.setBrush(QBrush(glow))
            p.drawPolygon(poly)
            p.restore()

    def set_levels(self, lv):
        if lv is None or len(lv) == 0:
            return
        if not theme.particles:
            if self.particles:
                self.particles = []
                self.update()
                self._upd_flames()
            return
        n = len(lv)
        m = float(np.mean(lv[n // 8:max(2, n // 3)]))
        t = float(np.mean(lv[max(2 * n // 3, n // 3):n])) if len(lv) else 0.0
        self._mid = self._mid * 0.72 + m * 0.28
        self._treb = self._treb * 0.75 + t * 0.25
        w = max(self.width(), 1)
        h = max(self.height(), 1)
        dt = 1.0 / 60.0
        treb = self._treb
        act = max(0.0, min(1.0, treb * 2.4 + self._mid * 0.9))
        glow_t = min(0.85, treb * 2.2 + self._mid * 1.0)
        self._last_lv = time.monotonic()
        self._glow_tgt = glow_t
        if glow_t > self._glow:
            self._glow = glow_t
        h_t = min(1.0, treb * 1.7 + self._mid * 0.8)
        if h_t > self._glow_h:
            self._glow_h = h_t
        if act < 0.02:
            self._spawn_frac = 0.0
            count = 0
        else:
            self._spawn_frac += min(act * 3.0, 2.4)
            count = min(int(self._spawn_frac), 3)
            self._spawn_frac -= count
        if count:
            slot = w / count
            for j in range(count):
                decay = random.uniform(0.7, 1.7)
                rise = min(h * 0.65, h * (0.06 + treb * 0.6) * random.uniform(0.3, 1.3))
                self.particles.append({
                    "x": (j + random.random()) * slot,
                    "y": h + random.uniform(0, 6),
                    "vx": random.uniform(-5, 5),
                    "vy": -rise * decay,
                    "rot": random.uniform(0, 360),
                    "vrot": random.uniform(-160, 160),
                    "life": 1.0,
                    "decay": decay,
                    "age": 0.0,
                    "size": random.choice((2.0, 2.5, 2.5, 3.2, 3.8, 3.8, 4.6)),
                    "wob_a": random.uniform(6, 30) * (0.5 + treb),
                    "wob_f": random.uniform(2.0, 5.0),
                    "ph": random.uniform(0, 6.283),
                })
        if len(self.particles) > self._max_p():
            self.particles = self.particles[-self._max_p():]
        alive = []
        for pt in self.particles:
            pt["age"] += dt
            pt["vy"] *= (1.0 + 0.9 * dt)
            pt["y"] += pt["vy"] * dt
            pt["x"] += (pt["vx"] + math.sin(pt["age"] * pt["wob_f"] + pt["ph"]) * pt["wob_a"]) * dt
            pt["rot"] += pt["vrot"] * dt
            pt["life"] -= pt["decay"] * dt
            if pt["life"] > 0 and -70 < pt["y"] < h + 70 and -70 < pt["x"] < w + 70:
                alive.append(pt)
        self.particles = alive
        self._invalidate()

    @property
    def has_activity(self):
        return bool(self.particles)

    def clear_particles(self):
        if self.particles:
            self.particles = []
            self._invalidate()

    def burst_from(self, x0, y0, x1, y1, count=46, speed=1.1):
        if x1 < x0:
            x0, x1 = x1, x0
        if y1 < y0:
            y0, y1 = y1, y0
        cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
        n = max(8, int(count))
        h = max(self.height(), 1)
        for _ in range(n):
            edge = random.randrange(4)
            if edge == 0:
                x = random.uniform(x0, x1)
                y = y0
            elif edge == 1:
                x = random.uniform(x0, x1)
                y = y1
            elif edge == 2:
                x = x0
                y = random.uniform(y0, y1)
            else:
                x = x1
                y = random.uniform(y0, y1)
            dx, dy = x - cx, y - cy
            m = (dx * dx + dy * dy) ** 0.5 or 1.0
            base = (36 + 72 * random.random()) * (h * 0.016 + 0.6) * speed
            vx = dx / m * base * random.uniform(0.4, 1.0) + random.uniform(-24, 24)
            vy = dy / m * base * random.uniform(0.4, 1.0) + random.uniform(-18, 18)
            self.particles.append({
                "x": x, "y": y, "vx": vx, "vy": vy,
                "rot": random.uniform(0, 360), "vrot": random.uniform(-220, 220),
                "life": 1.0, "decay": random.uniform(1.2, 2.0), "age": 0.0,
                "size": random.choice((1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 5.0)),
                "wob_a": random.uniform(6, 30), "wob_f": random.uniform(1.5, 4.0),
                "ph": random.uniform(0, 6.283), "br": True,
            })
        if len(self.particles) > self._max_p():
            self.particles = self.particles[-self._max_p():]
        self._invalidate()

    def add_soft(self, x0, y0, x1, y1, count, energy):
        if count <= 0:
            return
        cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
        for _ in range(count):
            edge = random.randrange(4)
            if edge == 0:
                x = random.uniform(x0, x1)
                y = y0 - random.uniform(0, 6)
            elif edge == 1:
                x = random.uniform(x0, x1)
                y = y1 + random.uniform(0, 6)
            elif edge == 2:
                x = x0 - random.uniform(0, 6)
                y = random.uniform(y0, y1)
            else:
                x = x1 + random.uniform(0, 6)
                y = random.uniform(y0, y1)
            dx, dy = x - cx, y - cy
            m2 = (dx * dx + dy * dy) ** 0.5 or 1.0
            base = (12 + 30 * energy) * random.uniform(0.5, 1.1)
            vx = dx / m2 * base + random.uniform(-8, 8)
            vy = dy / m2 * base * 0.8 + random.uniform(-6, 6)
            self.particles.append({
                "x": x, "y": y, "vx": vx, "vy": vy,
                "rot": random.uniform(0, 360), "vrot": random.uniform(-40, 40),
                "life": 1.0, "decay": random.uniform(0.6, 1.1), "age": 0.0,
                "size": random.uniform(2.4, 4.8),
                "wob_a": random.uniform(3, 12), "wob_f": random.uniform(1.5, 3.5),
                "ph": random.uniform(0, 6.283), "sf": True,
            })
        if len(self.particles) > self._max_p():
            self.particles = self.particles[-self._max_p():]
        self._invalidate()

    def _draw_cover(self, p, pm):
        if pm is None:
            return
        r = QRectF(pm.rect())
        r.moveCenter(QRectF(self.rect()).center())
        p.drawPixmap(r.topLeft(), pm)

    def _compose(self):
        sz = self.size()
        if self._base is None or self._base.size() != sz:
            self._base = QPixmap(sz)
        p = QPainter(self._base)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        bg_alpha = int(255 * self._window_opacity)
        p.fillRect(self.rect(), QColor(5, 5, 8, bg_alpha))
        self._ensure()
        if self._oldpm is not None:
            self._draw_cover(p, self._oldpm)
        if self._pm is not None:
            p.setOpacity(self.t if self._oldpm is not None else 1.0)
            self._draw_cover(p, self._pm)
            p.setOpacity(1.0)
        p.end()
        self._dirty = False

    def set_hype(self, h):
        self._hype_t = max(0.0, min(1.0, float(h)))

    def set_window_opacity(self, value):
        """Aplica opacidad al fondo (0.7 - 1.0)."""
        self._window_opacity = max(0.7, min(1.0, float(value)))
        self._dirty = True
        self.update()

    def _step_hype(self, dt):
        diff = self._hype_t - self._hype_v
        if abs(diff) > 0.0001:
            step = dt * (4.8 if diff > 0 else 1.6)
            if diff > 0:
                self._hype_v = min(self._hype_t, self._hype_v + step)
            else:
                self._hype_v = max(self._hype_t, self._hype_v - step)

    def paintEvent(self, ev):
        if self._dirty or self._base is None or self._base.size() != self.size():
            self._compose()
        clip = ev.rect()
        _t0 = time.perf_counter()
        p = QPainter(self)
        p.drawPixmap(clip.topLeft(), self._base, clip)
        p.fillRect(clip, QColor(5, 5, 8, self._veil_q))
        self._draw_geo(p, self._frame_t, clip)
        p.end()
        self._pt_acc += time.perf_counter() - _t0

    def paint_flames(self, p, clip):
        """Brillo de lava y partículas: se dibujan en FlameLayer, por encima de todos los paneles."""
        if theme.particles and self._glow > 0.008:
            q = self._glow
            h = max(self.height(), 1)
            rise = max(0.08, 0.06 + 0.14 * self._glow_h)
            g = QLinearGradient(QPointF(0, h), QPointF(0, h * (1.0 - rise)))
            g.setColorAt(0.0, QColor(255, 255, 255, int(38 * q)))
            g.setColorAt(0.12, theme.tint(int(62 * q)))
            g.setColorAt(0.45, theme.tint(int(28 * q)))
            g.setColorAt(1.0, QColor(0, 0, 0, 0))
            p.fillRect(clip, QBrush(g))
        if self.particles:
            p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            p.setPen(Qt.PenStyle.NoPen)
            cx0, cy0, cx1, cy1 = clip.left() - 8, clip.top() - 8, clip.right() + 8, clip.bottom() + 8
            for pt in self.particles:
                if not (cx0 <= pt["x"] <= cx1 and cy0 <= pt["y"] <= cy1):
                    continue
                life = max(0.0, min(1.0, pt["life"]))
                if pt.get("br"):
                    alpha = min(1.0, life * 1.5) ** 0.5
                elif pt.get("sf"):
                    alpha = life ** 0.7 * 0.92
                else:
                    alpha = life ** 0.6 * 0.95
                s = pt["size"] * (0.15 + 0.85 * life) * ease_out_back(pt["age"] / 0.2, 0.8)
                if s <= 0.2:
                    continue
                c = QColor(theme.accent if pt.get("br") else theme.accent2)
                p.save()
                p.translate(pt["x"], pt["y"])
                halo = QColor(c)
                halo.setAlphaF(alpha * 0.20)
                p.setBrush(halo)
                p.drawEllipse(QPointF(0.0, 0.0), s, s)
                core = QColor(c)
                core.setAlphaF(alpha)
                p.setBrush(core)
                p.drawEllipse(QPointF(0.0, 0.0), s * 0.55, s * 0.55)
                p.restore()


class WelcomeScreen(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("welcome")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet("QWidget#welcome { background: rgba(6, 6, 9, 0.94); }")
        self._t = 0.0
        self.scales = [0.8, 0.6, 0.4, 0.6, 0.8]
        self._sp = Springs(self)
        self._sp.add("s", 0.0, 200.0, 26.0)
        self._sp.add("e", 0.0, 120.0, 14.0)
        self._sp.to("s", 1.0)
        self.status = QLabel("Preparando…", self)
        self.status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.status.setStyleSheet("color:#8b8b96; font-size:14px;")
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(40)

    def pop_out(self):
        self._sp.to("e", 1.0)

    def set_status(self, text):
        self.status.setText(text)
        self.status.adjustSize()

    def _tick(self):
        self._t += 0.05
        for i in range(5):
            k = math.sin(self._t - i * 0.6)
            self.scales[i] = 0.55 + 0.45 * (0.5 + 0.5 * k)
        self.update()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.status.adjustSize()
        self.status.move((self.width() - self.status.width()) // 2, self.height() - 96)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = self.rect()
        cx, cy = r.width() / 2, r.height() / 2 - 44
        s_in = self._sp["s"]
        e_out = max(0.0, self._sp["e"])
        p.save()
        p.translate(cx, cy)
        p.scale((0.85 + 0.15 * s_in) * (1.0 + 0.1 * e_out),
                (0.85 + 0.15 * s_in) * (1.0 + 0.1 * e_out))
        p.translate(-cx, -cy)
        p.setOpacity(max(0.0, min(1.0, s_in * 1.6)) * (1.0 - 0.6 * min(1.0, e_out)))
        glow = QRadialGradient(QPointF(cx, cy), 190)
        glow.setColorAt(0.0, theme.tint(46))
        glow.setColorAt(1.0, QColor(0, 0, 0, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(glow))
        p.drawEllipse(QPointF(cx, cy), 190, 190)
        draw_logo_mark(p, QRectF(cx - 62, cy - 62, 124, 124), self.scales)
        f = QFont()
        f.setFamilies(["Inter", "Noto Sans", "DejaVu Sans"])
        f.setPixelSize(34)
        f.setBold(True)
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 6.0)
        p.setFont(f)
        p.setPen(QColor(TEXT))
        p.drawText(QRectF(0, cy + 68, r.width(), 42),
                   Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter, "VOLTONE.")
        p.restore()
        by = r.height() - 116
        bw, bh, bx = 170, 3, cx - 85
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(38, 38, 42))
        p.drawRoundedRect(QRectF(bx, by, bw, bh), 2, 2)
        x = bx + 8 + ((self._t * 95) % max(1.0, bw - 22))
        p.setBrush(theme.tint(int(200 + 40 * math.sin(self._t * 2))))
        p.drawRoundedRect(QRectF(x, by, 14, bh), 2, 2)
        p.end()


class VolumeOverlay(QWidget):
    def __init__(self, player):
        super().__init__(player.centralWidget() or player)
        self.player = player
        self._bg = None
        self._t = 0.0
        self._drag = False
        self._closing = False
        self._src = None
        self._src_w = None
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.anim = QVariantAnimation(self)
        self.anim.setDuration(520)
        self.anim.valueChanged.connect(self._tick)
        self.anim.finished.connect(self._anim_done)
        self._vs = Spring(70.0, 700.0, 30.0)
        self._pk = Spring(0.0, 520.0, 30.0)
        self.hide()

    def _curve(self, kind):
        c = QEasingCurve(kind)
        c.setOvershoot(0.5)
        return c

    def _vs_step(self, dt):
        if not self.isVisible():
            self._vs.snap(self.player.vol.value())
            self._pk.snap(0.0)
            return False
        self._vs.step(dt)
        self._pk.step(dt)
        self.update()
        return not (self._vs.settled and self._pk.settled)

    def _tick(self, v):
        self._t = float(v)
        self.update()

    def _anim_done(self):
        if self._closing:
            self._closing = False
            self.hide()
            self._bg = None

    def hideEvent(self, e):
        super().hideEvent(e)
        if self._src_w is not None:
            self._src_w.morph_hidden = False
            self._src_w.update()
            self._src_w = None

    def open(self, src=None):
        root = self.parent()
        self.hide()
        self._bg = None
        self._src = None
        if src is not None and src.isVisible():
            try:
                if hasattr(src, "morph_hidden"):
                    self._src_w = src
                    src.morph_hidden = True
                    src.repaint()
                tl = src.mapTo(root, QPoint(0, 0))
                self._src = QRectF(tl.x() + 1, tl.y() + 1, src.width() - POP_SH - 1, src.height() - POP_SH - 1)
            except Exception:
                self._src = None
        try:
            pm = root.grab()
            w, h = pm.width(), pm.height()
            small = pm.scaled(max(1, w // 18), max(1, h // 18),
                              Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
            self._bg = small.scaled(w, h, Qt.AspectRatioMode.IgnoreAspectRatio,
                                    Qt.TransformationMode.SmoothTransformation)
        except Exception:
            self._bg = None
        self.setGeometry(root.rect())
        self._closing = False
        self._t = 0.0
        self._vs.snap(self.player.vol.value())
        self._pk.snap(0.0)
        self.show()
        self.raise_()
        self.setFocus()
        self.anim.stop()
        self.anim.setDuration(520)
        self.anim.setEasingCurve(self._curve(QEasingCurve.Type.OutBack))
        self.anim.setStartValue(0.0)
        self.anim.setEndValue(1.0)
        self.anim.start()

    def dismiss(self):
        if not self.isVisible() or self._closing:
            return
        self._closing = True
        self.anim.stop()
        self.anim.setDuration(420)
        self.anim.setEasingCurve(self._curve(QEasingCurve.Type.InBack))
        self.anim.setStartValue(self._t)
        self.anim.setEndValue(0.0)
        self.anim.start()

    def _track(self):
        w, h = self.width(), self.height()
        tw = min(780.0, w * 0.72)
        return QRectF((w - tw) / 2, h * 0.58, tw, 34.0)

    def _set_from_x(self, x):
        tr = self._track()
        f = (x - tr.left()) / max(1.0, tr.width())
        self.player.vol.setValue(int(round(max(0.0, min(1.0, f)) * 100)))

    def mousePressEvent(self, e):
        if e.button() != Qt.MouseButton.LeftButton or self._closing:
            return
        tr = self._track()
        pos = e.position()
        if self._t > 0.6 and abs(pos.y() - tr.center().y()) <= 50 and tr.left() - 30 <= pos.x() <= tr.right() + 30:
            self._drag = True
            self._set_from_x(pos.x())
            self._pk.target = 1.0
            self._pk.v += 1.0
            Motion.add(self._vs_step)
        else:
            self.dismiss()

    def mouseMoveEvent(self, e):
        if self._drag:
            self._set_from_x(e.position().x())

    def mouseReleaseEvent(self, e):
        self._drag = False
        self._pk.target = 0.0
        Motion.add(self._vs_step)

    def wheelEvent(self, e):
        self.player.vol.setValue(self.player.vol.value() + (2 if e.angleDelta().y() > 0 else -2))

    def keyPressEvent(self, e):
        k = e.key()
        if k in (Qt.Key.Key_Up, Qt.Key.Key_Right):
            self.player.vol.setValue(self.player.vol.value() + 5)
        elif k in (Qt.Key.Key_Down, Qt.Key.Key_Left):
            self.player.vol.setValue(self.player.vol.value() - 5)
        elif k in (Qt.Key.Key_Escape, Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.dismiss()
        else:
            super().keyPressEvent(e)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing)
        t = self._t
        w, h = self.width(), self.height()
        tc = max(0.0, min(1.0, t))
        if self._bg is not None:
            p.setOpacity(tc)
            p.drawPixmap(self.rect(), self._bg)
        p.setOpacity(1.0)
        p.fillRect(self.rect(), QColor(5, 5, 8, int(150 * tc)))
        vol = self.player.vol.value()
        kick = max(0.0, min(1.0, theme.kick))
        if abs(self._vs.target - vol) > 0.01:
            self._vs.target = float(vol)
            Motion.add(self._vs_step)
        frac = max(0.0, min(1.04, self._vs.x / 100.0))
        end = self._track()
        src = self._src or QRectF(end.center().x() - 60, end.center().y() - 21, 120, 42)
        tr = QRectF(
            _lerp(src.x(), end.x(), t), _lerp(src.y(), end.y(), t),
            _lerp(src.width(), end.width(), t), _lerp(src.height(), end.height(), t),
        )
        th = tr.height()
        cy = tr.center().y()
        shadow = theme.shadow()
        off = POP_OFF + 3.0 * t
        to = _smooth(t, 0.45, 1.0)
        slide = (1.0 - to) * 20
        if to > 0.01:
            cap = getattr(self.player, "capture", None)
            lv = getattr(cap, "levels", None)
            bars = 40
            bgap = 7.0
            bw = 5.0
            total = bars * bw + (bars - 1) * bgap
            bx = (w - total) / 2
            region = end.top() - 34 + slide
            maxh = min(132.0, max(12.0, region - 26))
            draw_eq_bars(
                p, QRectF(bx, region - maxh, total, maxh),
                lv if lv is not None else np.zeros(bars),
                frac, bars=bars, mode="up", gap=bgap, bw=bw, opacity=to, single=True,
            )
            p.setOpacity(to)
            fc = QFont()
            fc.setFamilies(["Inter", "Noto Sans", "DejaVu Sans"])
            fc.setBold(True)
            fc.setPixelSize(15)
            fc.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 5.0)
            p.setFont(fc)
            p.setPen(QColor(MUTED))
            p.drawText(QRectF(0, region - maxh - 30, w, 24), Qt.AlignmentFlag.AlignCenter, "VOLUMEN")
            fh = QFont(fc)
            fh.setBold(False)
            fh.setPixelSize(14)
            fh.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 0)
            p.setFont(fh)
            p.setPen(QColor(DIM))
            p.drawText(QRectF(0, end.bottom() + 52 + slide, w, 24),
                       Qt.AlignmentFlag.AlignCenter,
                       "Arrastra · rueda · ↑↓ · Esc o clic fuera para cerrar")
            p.setOpacity(1.0)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(shadow)
        p.drawRoundedRect(tr.translated(off, off), th / 2, th / 2)
        p.setBrush(QColor("#000000"))
        p.setPen(QPen(QColor(LINE), 1.5))
        p.drawRoundedRect(tr, th / 2, th / 2)
        p.setPen(Qt.PenStyle.NoPen)
        path = QPainterPath()
        path.addRoundedRect(tr, th / 2, th / 2)
        p.save()
        p.setClipPath(path)
        p.setBrush(QColor(theme.accent))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRoundedRect(QRectF(tr.left(), tr.top(), tr.width() * frac, th), th / 2, th / 2)
        p.restore()
        p.setPen(QPen(QColor(255, 255, 255, 80), 2.5))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(tr, th / 2, th / 2)
        hs = _smooth(t, 0.3, 1.0)
        r = 17.0 * (1.0 + 0.40 * kick + 0.1 * self._pk.x) * hs
        if r > 1.0:
            hx = tr.left() + tr.width() * frac
            if kick > 0.02:
                c2 = QColor(theme.accent)
                c2.setAlpha(int(120 * kick))
                glow = QRadialGradient(QPointF(hx, cy), r * 1.7)
                glow.setColorAt(0.0, c2)
                glow.setColorAt(1.0, QColor(0, 0, 0, 0))
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QBrush(glow))
                p.drawEllipse(QPointF(hx, cy), r * 1.7, r * 1.7)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(shadow)
            p.drawEllipse(QPointF(hx + 4, cy + 4), r, r)
            p.setPen(QPen(QColor(BG), 3.0))
            p.setBrush(QColor(theme.accent))
            p.drawEllipse(QPointF(hx, cy), r, r)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(BG))
            p.drawEllipse(QPointF(hx, cy), r * 0.34, r * 0.38 * 0.9)
        p.end()


# ---------------------------------------------------------------- estilos
def build_style(accent=TEXT):
    c = QColor(accent)
    c2 = secondary_color_local(accent)

    def rgba(a):
        return f"rgba({c.red()}, {c.green()}, {c.blue()}, {a})"

    def lift(a):
        return f"rgba(255, 255, 255, {a})"

    a20, a33, a40, a53, a66 = rgba(0.2), rgba(0.33), rgba(0.4), rgba(0.53), rgba(0.66)
    card_border = rgba(0.16)
    card_edge = mix_color(QColor(BORDER), c, 0.20).name()      # el borde de los paneles toma un toque del acento

    # Opacidad para fondos oscuros basada en theme.window_alpha (70-100)
    op = max(0.7, min(1.0, theme.window_alpha / 100.0))

    # Cuando opacidad es máxima, usar colores sólidos originales para no romper el tema
    if op >= 0.999:
        card_rgba = "#000000"
        surface_rgba = "#080808"
        muted_bg = "#141418"
        bg_rgba = "#000000"
        scroll_handle = "rgba(255, 255, 255, 0.16)"
        nav_hover = "rgba(255, 255, 255, 0.05)"
    else:
        card_rgba = f"rgba(10, 10, 12, {op:.2f})"
        surface_rgba = f"rgba(14, 14, 16, {op:.2f})"
        muted_bg = f"rgba(20, 20, 24, {op:.2f})"
        bg_rgba = f"rgba(0, 0, 0, {op:.2f})"
        scroll_handle = f"rgba(255, 255, 255, {0.16 * op:.2f})"
        nav_hover = f"rgba(255, 255, 255, {0.05 * op:.2f})"

    grad = f"qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {c.name()}, stop:1 {c2.name()})"
    grad_h = f"qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {c.name()}, stop:1 {c2.name()})"
    grad_hl = f"qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {c.lighter(117).name()}, stop:1 {c2.lighter(117).name()})"
    nav_grad = f"qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {rgba(0.18)}, stop:0.65 {rgba(0.05)}, stop:1 rgba(255, 255, 255, 0.03))"
    return f"""
QWidget {{ background: transparent; color: {TEXT}; font-size: 13px; }}
QMainWindow {{ background: {BG}; }}
QFrame#card {{ background: {card_rgba}; border: 1px solid {card_edge}; border-radius: 22px; }}
QFrame#settingsCard {{ background: {card_rgba}; border: 1px solid {card_edge}; border-radius: 26px; }}
QLabel#artist {{ color: {MUTED}; font-size: 14px; }}
QLabel#title {{ font-size: 22px; font-weight: bold; }}
QLabel#h1 {{ font-size: 24px; font-weight: bold; }}
QLabel#h2 {{ font-size: 16px; font-weight: bold; }}
QLabel#big {{ font-size: 36px; font-weight: bold; }}
QLabel#sub, QLabel#muted {{ color: {MUTED}; font-size: 12px; }}
QLabel#cap {{ color: {DIM}; font-size: 11px; font-weight: bold; letter-spacing: 1px; }}
QLabel#accent {{ color: {accent}; font-weight: bold; }}
QPushButton#pill {{ background: {bg_rgba}; border: 1px solid {BORDER}; border-radius: 16px; padding: 7px 13px; color: #d8d8dc; }}
QPushButton#pill:hover {{ background: {muted_bg}; border-color: #6a6a70; color: {TEXT}; }}
QPushButton#pill:checked {{ background: {grad}; color: {BG}; border-color: transparent; font-weight: bold; }}
QPushButton#pill:disabled {{ color: #55555b; }}
QPushButton#solid {{ background: {grad}; color: {BG}; border: 1px solid transparent; border-radius: 16px; padding: 8px 18px; font-weight: bold; }}
QPushButton#solid:hover {{ background: {grad_hl}; }}
QPushButton#round {{ background: {bg_rgba}; border: 1px solid {BORDER}; border-radius: 18px; min-width: 36px; max-width: 36px; min-height: 36px; max-height: 36px; font-size: 18px; font-weight: bold; padding: 0; }}
QPushButton#round:hover {{ background: {muted_bg}; border-color: #6a6a70; }}
QPushButton#round:checked {{ background: {grad}; color: {BG}; border-color: transparent; }}
QPushButton#nav {{ background: transparent; border: 1px solid transparent; border-left: 3px solid transparent; border-radius: 14px; padding: 11px 16px; text-align: left; color: {MUTED}; font-size: 14px; }}
QPushButton#nav:hover {{ background: {nav_hover}; color: {TEXT}; }}
QPushButton#nav:checked {{ background: {card_rgba}; border: 1px solid {BORDER}; border-left: 3px solid {accent}; color: {TEXT}; font-weight: bold; }}
QPushButton#ghost {{ background: {bg_rgba}; border: 1px solid {BORDER}; border-radius: 14px; padding: 9px 14px; color: {MUTED}; }}
QPushButton#ghost:hover {{ color: {TEXT}; border-color: #6a6a70; }}
QLineEdit {{ background: {bg_rgba}; border: 1px solid {BORDER}; border-radius: 18px; padding: 8px 16px; color: {TEXT}; selection-background-color: {a40}; }}
QLineEdit:focus {{ border-color: {accent}; }}
QSlider::groove:horizontal {{ height: 4px; background: {BORDER}; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {grad_h}; border-radius: 2px; }}
QSlider::handle:horizontal {{ background: {c2.name()}; width: 13px; height: 13px; margin: -5px 0; border-radius: 7px; }}
QSlider::handle:horizontal:hover {{ background: {c.lighter(116).name()}; }}
QListWidget {{ background: transparent; border: none; outline: none; }}
QListWidget#lyrics {{ background: {card_rgba}; border: 1px solid {BORDER}; border-radius: 20px; outline: none; padding: 20px; }}
QListWidget#lyrics::item:selected {{ background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 8px; margin: 4px 2px; }}
QScrollBar::handle:vertical {{ background: {scroll_handle}; border-radius: 3px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: {a66}; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: none; }}
QToolTip {{ background: {bg_rgba}; color: {TEXT}; border: 1px solid {BORDER}; padding: 4px; }}
"""

STYLE = build_style()


class SettingsOverlay(QWidget):
    def __init__(self, player):
        super().__init__(player.centralWidget() or player)
        self.player = player
        self.setObjectName("settingsOverlay")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet("QWidget#settingsOverlay { background: rgba(0, 0, 0, 0.58); }")
        self._build()
        self.hide()

    def _toggle(self, text, tip, checked, on_change):
        b = PopButton(text)
        b.setObjectName("pill")
        b.setCheckable(True)
        b.setChecked(checked)
        b.setToolTip(tip)
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.toggled.connect(on_change)
        return b

    def _row(self, title, desc, widget):
        w = QWidget()
        h = QHBoxLayout(w)
        h.setContentsMargins(2, 8, 2, 8)
        h.setSpacing(16)
        tx = QVBoxLayout()
        tx.setSpacing(2)
        t = QLabel(title)
        t.setObjectName("h2")
        tx.addWidget(t)
        if desc:
            d = QLabel(desc)
            d.setObjectName("muted")
            d.setWordWrap(True)
            tx.addWidget(d)
        h.addLayout(tx, 1)
        h.addWidget(widget, 0, Qt.AlignmentFlag.AlignRight)
        return w

    def _sep(self):
        s = QFrame()
        s.setFrameShape(QFrame.Shape.HLine)
        s.setStyleSheet(f"color: {BORDER}; background: {BORDER}; max-height: 1px;")
        return s

    def _build(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.scroll = QScrollArea()
        self.scroll.setObjectName("settingsScroll")
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setStyleSheet(
            "QScrollArea#settingsScroll { background: transparent; border: none; }"
            "QScrollArea#settingsScroll > QWidget > QWidget { background: transparent; }")
        self.scroll.viewport().setAutoFillBackground(False)
        container = QWidget()
        container.setAutoFillBackground(False)
        cl = QVBoxLayout(container)
        cl.setContentsMargins(0, 40, 0, 40)
        cl.setSpacing(0)
        cl.addStretch(1)
        center = QHBoxLayout()
        center.addStretch(1)
        self.cardw = QFrame()
        self.cardw.setObjectName("settingsCard")
        self.cardw.setFixedWidth(540)
        v = QVBoxLayout(self.cardw)
        v.setContentsMargins(26, 22, 26, 22)
        v.setSpacing(4)
        head = QHBoxLayout()
        title = QLabel("Configuración")
        title.setObjectName("h1")
        head.addWidget(title)
        head.addStretch(1)
        close = PopButton("Cerrar")
        close.setObjectName("ghost")
        close.setCursor(Qt.CursorShape.PointingHandCursor)
        close.clicked.connect(self.hide)
        head.addWidget(close)
        v.addLayout(head)
        sub = QLabel("Los cambios se aplican al instante y se guardan solos.")
        sub.setObjectName("sub")
        v.addWidget(sub)
        v.addSpacing(6)

        self.c_dyn = self._toggle("Tema dinámico", "El acento del color se toma de la carátula", theme.dynamic, self._on_dynamic)
        v.addWidget(self._row("Tema dinámico", "El color de acento se extrae de la carátula de cada canción.", self.c_dyn))
        v.addWidget(self._sep())
        self.c_color = self._toggle("A color", "Carátulas en color en lugar de blanco y negro", self.player.color_art, self._on_color)
        v.addWidget(self._row("Carátulas a color", "Desactívalo para un estilo blanco y negro.", self.c_color))
        v.addWidget(self._sep())
        self.c_keep = self._toggle("Mantener", "Conservar tono/velocidad/bucle entre canciones", self.player.keep_settings, self._on_keep)
        v.addWidget(self._row("Mantener ajustes", "Conserva tono, velocidad y bucle al cambiar de canción.", self.c_keep))
        v.addWidget(self._sep())
        self.c_pitch = self._toggle("Conservar tono", "Mantener el tono al cambiar la velocidad", self.player.pitch_correction, self._on_pitch)
        v.addWidget(self._row("Corrección de tono", "Al cambiar la velocidad, mantiene el tono original.", self.c_pitch))
        v.addWidget(self._sep())
        self.c_particles = self._toggle("Partículas", "Píxeles reactivos que suben desde abajo", theme.particles, self._on_particles)
        v.addWidget(self._row("Partículas", "Píxeles reactivos al sonido en el fondo de la ventana.", self.c_particles))
        v.addWidget(self._sep())
        self.c_splash = self._toggle("Splash", "Partículas bajo la portada al cambiar de canción", theme.splash, self._on_splash)
        v.addWidget(self._row("Splash", "Explosión de píxeles desde la portada al iniciar cada canción.", self.c_splash))
        v.addWidget(self._sep())
        self.c_notif = self._toggle("Notificaciones", "Avisos del escritorio al cambiar de canción", theme.notifications, self._on_notifications)
        v.addWidget(self._row("Notificaciones", "Avisos del escritorio (notify-send) al cambiar de canción o encolar una.", self.c_notif))
        v.addWidget(self._sep())

        compact = QWidget()
        ch = QHBoxLayout(compact)
        ch.setContentsMargins(0, 0, 0, 0)
        ch.setSpacing(6)
        self.cmp_group = QButtonGroup(self)
        self.cmp_btns = {}
        for key, label in (("auto", "Auto"), ("on", "Activado"), ("off", "Desactivado")):
            b = PopButton(label)
            b.setObjectName("pill")
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            self.cmp_group.addButton(b)
            self.cmp_btns[key] = b
            ch.addWidget(b)
            b.clicked.connect(lambda _=False, k=key: self.player.set_compact_mode(k))
        v.addWidget(self._row("Modo compacto", "En ventanas angostas (i3 en paralelo) simplifica la interfaz.", compact))
        v.addWidget(self._sep())

        vol = QWidget()
        vh = QHBoxLayout(vol)
        vh.setContentsMargins(0, 0, 0, 0)
        vh.setSpacing(10)
        self.vslider = AccentSlider()
        self.vslider.setRange(0, 100)
        self.vslider.setFixedWidth(180)
        self.vslider.setValue(self.player.vol.value())
        self.vlabel = QLabel(f"{self.player.vol.value()}%")
        self.vlabel.setObjectName("accent")
        self.vlabel.setFixedWidth(44)
        self.vlabel.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.vslider.valueChanged.connect(self._on_volume)
        vh.addWidget(self.vslider)
        vh.addWidget(self.vlabel)
        v.addWidget(self._row("Volumen", "Nivel de salida general.", vol))
        v.addWidget(self._sep())

        # Slider de opacidad de ventana
        op = QWidget()
        oh = QHBoxLayout(op)
        oh.setContentsMargins(0, 0, 0, 0)
        oh.setSpacing(10)
        self.opacity_slider = AccentSlider()
        self.opacity_slider.setRange(70, 100)
        self.opacity_slider.setFixedWidth(180)
        self.opacity_slider.setValue(int(theme.window_alpha))
        self.opacity_label = QLabel(f"{theme.window_alpha}%")
        self.opacity_label.setObjectName("accent")
        self.opacity_label.setFixedWidth(44)
        self.opacity_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.opacity_slider.valueChanged.connect(self._on_window_opacity)
        oh.addWidget(self.opacity_slider)
        oh.addWidget(self.opacity_label)
        v.addWidget(self._row("Opacidad de ventana", "Transparencia de los fondos oscuros (70-100%).", op))
        v.addWidget(self._sep())

        actions = QWidget()
        ah = QHBoxLayout(actions)
        ah.setContentsMargins(0, 0, 0, 0)
        ah.setSpacing(8)
        self.clr_btn = PopButton("Limpiar carátulas")
        self.clr_btn.setObjectName("ghost")
        self.clr_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clr_btn.clicked.connect(self._on_clear_cache)
        rst = PopButton("Restaurar ajustes")
        rst.setObjectName("ghost")
        rst.setCursor(Qt.CursorShape.PointingHandCursor)
        rst.clicked.connect(self._on_reset)
        ah.addWidget(self.clr_btn)
        ah.addWidget(rst)
        ah.addStretch(1)
        v.addWidget(self._row("Acciones", None, actions))
        center.addWidget(self.cardw)
        center.addStretch(1)
        cl.addLayout(center)
        cl.addStretch(1)
        self.scroll.setWidget(container)
        outer.addWidget(self.scroll)

        self._build_extra(v)

    def _build_extra(self, v):
        self.page_btn = PopButton("Abrir buscador de canciones")
        self.page_btn.setObjectName("solid")
        self.page_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.page_btn.clicked.connect(lambda: self.player.go_page(self.player.PAGE_SEARCH))
        v.addWidget(self._row("Buscador", "Ir directamente a la pestaña de búsqueda.", self.page_btn))

    def _on_dynamic(self, v):
        self.player.set_dynamic(v)

    def _on_color(self, v):
        self.player.set_color_art(v)

    def _on_keep(self, v):
        self.player.set_keep_settings(v)

    def _on_pitch(self, v):
        self.player.set_pitch_correction(v)

    def _on_particles(self, v):
        self.player.set_particles(v)

    def _on_splash(self, v):
        self.player.set_splash(v)

    def _on_notifications(self, v):
        self.player.set_notifications(v)

    def _on_volume(self, v):
        self.vlabel.setText(f"{v}%")
        self.player.vol.setValue(v)

    def _on_window_opacity(self, v):
        self.opacity_label.setText(f"{v}%")
        theme.window_alpha = v
        self.player.set_window_opacity(v)
        self.player.save_library()

    def _on_clear_cache(self):
        self.player.clear_thumb_cache()
        self.clr_btn.setText("Carátulas limpiadas ✓")
        QTimer.singleShot(2000, lambda: self.clr_btn.setText("Limpiar carátulas"))

    def _on_reset(self):
        self.player.reset_settings()
        self.sync()

    def sync(self):
        self.c_dyn.setChecked(theme.dynamic)
        self.c_color.setChecked(self.player.color_art)
        self.c_keep.setChecked(self.player.keep_settings)
        self.c_pitch.setChecked(self.player.pitch_correction)
        self.c_particles.setChecked(theme.particles)
        self.c_splash.setChecked(theme.splash)
        self.c_notif.setChecked(theme.notifications)
        self.cmp_btns[self.player.compact_mode].setChecked(True)
        self.vslider.setValue(self.player.vol.value())
        self.vlabel.setText(f"{self.player.vol.value()}%")
        self.opacity_slider.setValue(theme.window_alpha)
        self.opacity_label.setText(f"{theme.window_alpha}%")

    def showEvent(self, e):
        super().showEvent(e)

    def mousePressEvent(self, e):
        if not self.cardw.rect().contains(self.cardw.mapFrom(self, e.position().toPoint())):
            self.hide()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Escape:
            self.hide()
        else:
            super().keyPressEvent(e)


# ---------------------------------------------------------------- pantalla completa "Ahora suena"
def _wrap_text(text, fm, width):
    """Corte de línea voraz por palabras (para dibujar la letra a mano)."""
    words, lines, cur = (text or "").split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if cur and fm.horizontalAdvance(t) > width:
            lines.append(cur)
            cur = w
        else:
            cur = t
    if cur:
        lines.append(cur)
    return lines or [""]


class FocusOverlay(QWidget):
    """Pantalla completa: portada con anillo que late con el kick, título y letra sincronizada tipo karaoke."""

    def __init__(self, player):
        super().__init__(player.centralWidget())
        self.player = player
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.cover_pm = None
        self._cover_key = None
        self.title = self.artist = ""
        self.lines = []
        self.active = -1
        self.prev_active = -1
        self.pos = 0.0
        self.dur = 0.0
        self.levels = [0.0] * 48
        self.kick = 0.0
        self._closing = False
        self._bar_rect = QRectF()
        self._cover_rect = QRectF()
        self._sp = Springs(self)
        self._sp.add("o", 0.0, 190.0, 25.0)       # apertura
        self._sp.add("l", 1.0, 230.0, 24.0)       # cambio de línea de letra
        self._sp.add("k", 0.0, 520.0, 26.0)       # golpe de kick con rebote
        self._cost = 0.0
        self._lvl = 0          # calidad del anillo: 0 = 96 barras, 1 = 64, 2 = 48
        self._skip = False
        self.hide()

    # ---- ciclo de vida
    def open(self):
        root = self.player.centralWidget()
        self.setGeometry(root.rect())
        self._closing = False
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, False)    # mientras se anima, se funde con la interfaz
        self.sync()
        self._sp.jump("o", 0.0)
        self.show()
        self.raise_()
        self.player._place_flames()
        self.setFocus()
        self._sp.to("o", 1.0)
        Motion.add(self._phase)

    def dismiss(self):
        if not self.isVisible() or self._closing:
            return
        self._closing = True
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, False)
        self._sp.to("o", 0.0)
        Motion.add(self._phase)

    def _phase(self, dt):
        """Fin de la animación: abierta del todo -> opaco (no repinta lo de debajo); cerrada -> se oculta."""
        o = self._sp["o"]
        if self._closing:
            if o < 0.03:
                self._closing = False
                self._sp.jump("o", 0.0)
                self.hide()
                self.player._place_flames()
                self.player.centralWidget().update()
                return False
            return True
        if not self.isVisible():
            return False
        if o > 0.985:
            self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, True)
            return False
        return True

    def hideEvent(self, e):
        super().hideEvent(e)
        self._closing = False

    # ---- datos
    def sync(self):
        pl = self.player
        if not (0 <= pl.current_idx < len(pl.entries)):
            self.title, self.artist, self.lines = "Nada sonando", "", []
            self.cover_pm = None
            return
        e = pl.entries[pl.current_idx]
        try:
            self.artist, self.title = pl.meta[pl.current_idx]
        except Exception:
            self.artist, self.title = e.get("channel", ""), e.get("title", "")
        self.lines = list(getattr(pl, "lyrics_data", []) or [])
        self.dur = float(getattr(pl, "_cur_dur", 0) or e.get("duration") or 0)
        self._load_cover(e["id"])
        self.update()

    def _cover_size(self):
        return int(max(150, min((self.height() - 230) / 1.62, self.width() * (0.30 if self.width() >= 980 else 0.5))))

    def _load_cover(self, vid):
        from yt import have_thumb, thumb_path
        size = self._cover_size()
        key = (vid, size, theme.compact)
        if key == self._cover_key:
            return
        pm = None
        if have_thumb(vid):
            pm = make_square(QImage(str(thumb_path(vid))), size, 26, not self.player.color_art)
        self.cover_pm = pm or placeholder(size, 26)
        self._cover_key = key

    def set_frame(self, levels, kick):
        if levels is not None and len(levels):
            n = len(self.levels)
            lv = self.levels
            for i in range(n):
                v = float(levels[min(len(levels) - 1, i * len(levels) // n)])
                lv[i] = v if v > lv[i] else lv[i] * 0.78 + v * 0.22
        self.kick = max(0.0, min(1.0, float(kick)))
        self._sp.to("k", self.kick)
        if self._lvl >= 2:                  # en ahorro: se repinta un cuadro sí y otro no
            self._skip = not self._skip
            if self._skip:
                return
        self.update()

    def set_pos(self, t):
        self.pos = float(t)
        if self.lines:
            idx = -1
            for i, (lt, _) in enumerate(self.lines):
                if t >= lt:
                    idx = i
                else:
                    break
            if idx != self.active:
                self.prev_active = self.active
                self.active = idx
                self._sp.jump("l", 0.0)
                self._sp.to("l", 1.0, 1.5)
        self.update()

    # ---- interacción
    def keyPressEvent(self, e):
        k = e.key()
        if k in (Qt.Key.Key_Escape, Qt.Key.Key_F, Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.dismiss()
        elif k == Qt.Key.Key_Space:
            self.player.toggle_pause()
        elif k == Qt.Key.Key_Right:
            self.player.next_track()
        elif k == Qt.Key.Key_Left:
            self.player.prev_track()
        else:
            super().keyPressEvent(e)

    def mousePressEvent(self, e):
        pt = e.position()
        if self._bar_rect.adjusted(0, -10, 0, 10).contains(pt) and self.dur > 0:
            frac = (pt.x() - self._bar_rect.left()) / max(1.0, self._bar_rect.width())
            try:
                self.player.player.seek(max(0.0, min(1.0, frac)) * self.dur, "absolute")
            except Exception:
                pass
        elif self._cover_rect.contains(pt):
            self.player.toggle_pause()

    def mouseDoubleClickEvent(self, e):
        if not self._cover_rect.contains(e.position()):
            self.dismiss()

    # ---- dibujo
    def paintEvent(self, _):
        t0 = time.perf_counter()
        p = QPainter(self)
        try:
            self._paint(p)
        except Exception:
            import traceback
            traceback.print_exc()
        finally:
            p.end()
        self._cost = self._cost * 0.9 + (time.perf_counter() - t0) * 0.1
        if self._cost > 0.014 and self._lvl < 2:
            self._lvl += 1
            self._cost = 0.0
        elif self._cost < 0.004 and self._lvl > 0 and self.kick < 0.01:
            self._lvl -= 1
            self._cost = 0.0

    def _paint(self, p):
        w, h = self.width(), self.height()
        o = max(0.0, min(1.0, self._sp["o"]))
        kk = max(0.0, min(1.2, self._sp["k"]))
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing
                         | QPainter.RenderHint.SmoothPixmapTransform)
        p.fillRect(self.rect(), QColor(0, 0, 0, int(255 * o)))
        p.setOpacity(o)
        wide = w >= 980
        S = self._cover_size()
        if self._cover_key is None or self._cover_key[1] != S:
            if 0 <= self.player.current_idx < len(self.player.entries):
                self._load_cover(self.player.entries[self.player.current_idx]["id"])
        outer = S * 0.55 + 12 + S * 0.21          # radio exterior del anillo (con barras largas)
        cx = w * 0.30 if wide else w * 0.5
        cy = 26 + outer
        sc = 0.94 + 0.06 * self._sp["o"]
        p.save()
        p.translate(w / 2, h / 2)
        p.scale(sc, sc)
        p.translate(-w / 2, -h / 2)

        # halo de color detrás de la portada
        g = QRadialGradient(QPointF(cx, cy), S * (0.95 + 0.12 * kk))
        g.setColorAt(0.0, theme.tint(int(70 + 80 * kk)))
        g.setColorAt(1.0, QColor(0, 0, 0, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(g))
        p.drawEllipse(QPointF(cx, cy), S * 1.0, S * 1.0)

        # anillo visualizador
        R = S / 2 * 1.10 + 12
        nb = (96, 64, 48)[self._lvl]
        n = len(self.levels)
        a1, a2 = QColor(theme.accent), QColor(theme.accent2)
        rkey = (a1.rgba(), a2.rgba(), nb)
        if getattr(self, "_rc_key", None) != rkey:           # colores del anillo en caché (cambian sólo con el acento)
            self._rc = [mix_color(a1, a2, j / nb if j < nb // 2 else (nb - j) / nb) for j in range(nb)]
            self._rc_key = rkey
        pen = QPen()
        pen.setWidthF(max(2.4, S * 0.0125))
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        for j in range(nb):
            li = j if j < nb // 2 else nb - 1 - j
            lv = self.levels[min(n - 1, li * n // (nb // 2))]
            ang = (j / nb) * 2 * math.pi + math.pi / 2
            ln = 4.0 + lv * S * 0.16 * (1.0 + 0.3 * kk)
            c = QColor(self._rc[j])
            c.setAlphaF(0.55 + 0.45 * min(1.0, lv * 1.4))
            pen.setColor(c)
            p.setPen(pen)
            ca, sa = math.cos(ang), math.sin(ang)
            p.drawLine(QPointF(cx + ca * R, cy + sa * R), QPointF(cx + ca * (R + ln), cy + sa * (R + ln)))
        kr = QColor(theme.accent)
        kr.setAlphaF(0.20 + 0.5 * min(1.0, kk))
        p.setPen(QPen(kr, 2.0))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(QPointF(cx, cy), R - 6 - 4 * kk, R - 6 - 4 * kk)

        # portada con sombra pop
        cs = S * (1.0 + 0.035 * kk)
        cr = QRectF(cx - cs / 2, cy - cs / 2, cs, cs)
        self._cover_rect = cr
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(theme.shadow())
        p.drawRoundedRect(cr.translated(8, 8), 26, 26)
        if self.cover_pm is not None:
            p.drawPixmap(cr.toRect(), self.cover_pm)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(LINE), 1.5))
        p.drawRoundedRect(cr, 26, 26)

        # título, artista y progreso
        tx = cx - S / 2
        tw = S
        y0 = cy + outer + 8
        ft = QFont(self.font())
        ft.setPixelSize(max(18, int(S * 0.085)))
        ft.setBold(True)
        p.setFont(ft)
        p.setPen(QColor(TEXT))
        fm = QFontMetrics(ft)
        p.drawText(QRectF(tx, y0, tw, fm.height() + 2), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   fm.elidedText(self.title, Qt.TextElideMode.ElideRight, int(tw)))
        fa = QFont(self.font())
        fa.setPixelSize(max(13, int(S * 0.055)))
        p.setFont(fa)
        p.setPen(QColor(MUTED))
        fm2 = QFontMetrics(fa)
        p.drawText(QRectF(tx, y0 + fm.height() + 4, tw, fm2.height() + 2), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   fm2.elidedText(self.artist, Qt.TextElideMode.ElideRight, int(tw)))
        by = y0 + fm.height() + fm2.height() + 22
        self._bar_rect = QRectF(tx, by, tw, 5)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(BORDER))
        p.drawRoundedRect(self._bar_rect, 2.5, 2.5)
        if self.dur > 0:
            fr = max(0.0, min(1.0, self.pos / self.dur))
            p.setBrush(theme.accent)
            p.drawRoundedRect(QRectF(tx, by, max(5.0, tw * fr), 5), 2.5, 2.5)
            p.drawEllipse(QPointF(tx + tw * fr, by + 2.5), 6.5 + 2 * kk, 6.5 + 2 * kk)
            fs = QFont(self.font())
            fs.setPixelSize(12)
            p.setFont(fs)
            p.setPen(QColor(DIM))
            p.drawText(QRectF(tx, by + 12, tw, 18), Qt.AlignmentFlag.AlignLeft, fmt_time(self.pos))
            p.drawText(QRectF(tx, by + 12, tw, 18), Qt.AlignmentFlag.AlignRight, fmt_time(self.dur))

        # letra (columna derecha, o una sola línea bajo la portada en pantallas estrechas)
        if wide:
            self._paint_lyrics(p, QRectF(w * 0.55, 40, w * 0.40, h - 80))
        elif self.lines and self.active >= 0:
            self._paint_lyrics(p, QRectF(30, by + 46, w - 60, max(40, h - by - 70)), single=True)
        p.restore()

        p.setOpacity(o * 0.7)
        fh = QFont(self.font())
        fh.setPixelSize(12)
        p.setFont(fh)
        p.setPen(QColor(DIM))
        p.drawText(QRectF(0, h - 30, w, 20), Qt.AlignmentFlag.AlignHCenter, "Esc o F para salir  ·  Espacio pausa  ·  ← → cambiar canción")

    def _paint_lyrics(self, p, box, single=False):
        if not self.lines:
            f = QFont(self.font())
            f.setPixelSize(22)
            p.setFont(f)
            p.setPen(QColor(DIM))
            if not single:
                p.drawText(box, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft | Qt.TextFlag.TextWordWrap,
                           "Sin letra sincronizada para esta canción")
            return
        act = max(0, self.active)
        lt = self._sp["l"]
        big, small = (40 if not single else 30), (24 if not single else 18)
        gap = 18
        rows = []
        # líneas visibles alrededor de la activa
        span = (2, 3) if not single else (0, 0)
        for i in range(act - span[0], act + span[1] + 1):
            if 0 <= i < len(self.lines):
                rows.append(i)
        info = []
        total = 0.0
        for i in rows:
            is_act = i == self.active
            f = QFont(self.font())
            f.setPixelSize(big if is_act else small)
            f.setBold(is_act)
            fm = QFontMetrics(f)
            wl = _wrap_text(self.lines[i][1], fm, box.width())
            hh = len(wl) * fm.lineSpacing()
            info.append((i, f, fm, wl, hh))
            total += hh + gap
        # posición vertical: la activa centrada, el resto se desliza (resorte)
        y_act = 0.0
        acc = 0.0
        for i, f, fm, wl, hh in info:
            if i == self.active:
                y_act = acc + hh / 2
            acc += hh + gap
        y = box.center().y() - y_act - (1.0 - lt) * 34
        p.save()
        p.setClipRect(box.adjusted(-6, -6, 6, 6))
        for i, f, fm, wl, hh in info:
            is_act = i == self.active
            dist = abs(i - self.active)
            alpha = 1.0 if is_act else max(0.18, 0.62 - 0.14 * dist)
            col = QColor(TEXT if is_act else MUTED)
            col.setAlphaF(alpha * (0.5 + 0.5 * lt) if not is_act else 1.0)
            p.setFont(f)
            if is_act and not single:
                # karaoke: la línea se va "llenando" de color según avanza el tiempo
                t0 = self.lines[i][0]
                t1 = self.lines[i + 1][0] if i + 1 < len(self.lines) else t0 + 4.0
                fr = max(0.0, min(1.0, (self.pos - t0) / max(0.3, min(t1 - t0, 12.0))))
                total_fill = fr * len(wl)
                for r, text in enumerate(wl):
                    ry = y + r * fm.lineSpacing()
                    rect = QRectF(box.left(), ry, box.width(), fm.lineSpacing())
                    dim = QColor(MUTED)
                    dim.setAlphaF(0.55)
                    p.setPen(dim)
                    p.drawText(rect, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, text)
                    part = max(0.0, min(1.0, total_fill - r))
                    if part > 0:
                        p.save()
                        tw = fm.horizontalAdvance(text)
                        p.setClipRect(QRectF(box.left(), ry, tw * part + 2, fm.lineSpacing()))
                        p.setPen(QColor(TEXT))
                        p.drawText(rect, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, text)
                        p.restore()
            else:
                p.setPen(col)
                for r, text in enumerate(wl):
                    ry = y + r * fm.lineSpacing()
                    al = Qt.AlignmentFlag.AlignLeft if not single else Qt.AlignmentFlag.AlignHCenter
                    p.drawText(QRectF(box.left(), ry, box.width(), fm.lineSpacing()), al | Qt.AlignmentFlag.AlignVCenter, text)
            y += hh + gap
        p.restore()
