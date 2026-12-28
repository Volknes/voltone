"""Capa visual en GPU (Qt Quick) para VOLTONE.

Fondo con figuras, llamas/partículas y pantalla completa "Ahora suena" dibujados por la GPU en lugar de
QPainter (CPU). Expone clases con la misma API que Backdrop / FlameLayer / FocusOverlay de widgets.py,
así que player.py solo elige cuál usar. Si no hay OpenGL/Qt Quick utilizable, no se activa y todo sigue
funcionando con los widgets de siempre.

  VOLTONE_QML=0      -> fuerza el modo clásico (widgets)
  VOLTONE_QML=force  -> usa QML aunque la sonda de OpenGL falle
  F12 dentro de la app -> panel de diagnóstico (API gráfica, fps, % de CPU)
"""
import math
import os
import random
import sys
import time
from pathlib import Path

import numpy as np
from PySide6.QtCore import (
    QMetaObject, QObject, Property, QPointF, QRectF, QTimer, QUrl, QVariantAnimation, QEasingCurve, Qt, Signal, Slot,
)
from PySide6.QtGui import QColor, QImage, QPainter, QRadialGradient

from config import CACHE_DIR, IDLE_FREEZE_S, theme

try:
    from PySide6.QtQuickWidgets import QQuickWidget as _QQW
except Exception:                      # sin Qt Quick: la capa nunca se activa, solo evita fallar al importar
    from PySide6.QtWidgets import QWidget as _QQW

QML_DIR = Path(__file__).resolve().parent / "qml"
_STATE = {"ok": None, "why": ""}


# ------------------------------------------------------------------ disponibilidad
def prepare_app():
    """Llamar antes de crear QApplication."""
    from PySide6.QtCore import QCoreApplication
    try:
        QCoreApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts, True)
    except Exception:
        pass


def qml_enabled():
    """True si se puede usar la capa Qt Quick (se decide una sola vez)."""
    if _STATE["ok"] is not None:
        return _STATE["ok"]
    mode = os.environ.get("VOLTONE_QML", "").strip().lower()
    ok, why = True, "ok"
    if mode in ("0", "off", "no", "false"):
        ok, why = False, "VOLTONE_QML=0"
    elif not QML_DIR.is_dir():
        ok, why = False, "falta la carpeta qml/"
    elif mode != "force" and not sys.platform.startswith("win"):
        try:
            from PySide6.QtQuickWidgets import QQuickWidget  # noqa: F401
            from PySide6.QtGui import QOpenGLContext, QOffscreenSurface
            if os.environ.get("QT_QUICK_BACKEND", "").lower() == "software":
                ok, why = False, "QT_QUICK_BACKEND=software"
            else:
                ctx = QOpenGLContext()
                if not ctx.create():
                    ok, why = False, "no se pudo crear un contexto OpenGL"
                else:
                    surf = QOffscreenSurface()
                    surf.setFormat(ctx.format())
                    surf.create()
                    if ctx.makeCurrent(surf):
                        try:
                            r = ctx.functions().glGetString(0x1F01)
                            r = (r.decode() if isinstance(r, bytes) else str(r or "")).lower()
                        except Exception:
                            r = ""
                        ctx.doneCurrent()
                        if any(k in r for k in ("llvmpipe", "softpipe", "swrast")):
                            ok, why = False, "OpenGL por software (%s)" % r
                    else:
                        ok, why = False, "makeCurrent falló"
        except Exception as exc:
            ok, why = False, "Qt Quick no disponible (%s)" % exc
    _STATE["ok"], _STATE["why"] = ok, why
    print("[fx] capa QML:", "activada" if ok else "desactivada - " + why)
    return ok


# ------------------------------------------------------------------ puente de datos
def _P(name, typ, sig):
    def get(self):
        return self._v[name]

    def set_(self, val):
        self._set(name, val)
    return Property(typ, get, set_, notify=sig)


def _glow_png():
    path = Path(CACHE_DIR) / "glow.png"
    try:
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            img = QImage(64, 64, QImage.Format.Format_ARGB32_Premultiplied)
            img.fill(Qt.GlobalColor.transparent)
            p = QPainter(img)
            g = QRadialGradient(QPointF(32, 32), 32)
            g.setColorAt(0.0, QColor(255, 255, 255, 255))
            g.setColorAt(0.35, QColor(255, 255, 255, 120))
            g.setColorAt(1.0, QColor(255, 255, 255, 0))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(g)
            p.drawEllipse(QRectF(0, 0, 64, 64))
            p.end()
            img.save(str(path))
    except Exception:
        pass
    return QUrl.fromLocalFile(str(path)).toString()


def _make_shapes():
    rnd = random.Random(23)
    rs = random.Random(7)
    out = []
    for i, k in enumerate(("ring", "hex", "tri", "circ", "sq", "ring")):
        depth = rnd.choice((0.55, 0.8, 1.0))
        out.append({
            "k": k, "i": i, "d": depth,
            "x": rnd.uniform(0.10, 0.90), "y": rnd.uniform(0.12, 0.88),
            "s": rnd.uniform(0.06, 0.115) * (0.8 + 0.45 * depth),
            "rot": rnd.uniform(0.0, 360.0), "vr": rnd.uniform(-4.0, 4.0) * depth,
            "ph": rnd.uniform(0.0, 6.283), "g": rnd.uniform(0.12, 0.30),
            "vx": rnd.uniform(-0.012, 0.012) * depth, "vy": rnd.uniform(-0.012, 0.012) * depth,
            "sp": 3.0 + 2.0 * rs.random(), "dp": 0.14 + 0.06 * rs.random(),
        })
    return out


class FxBridge(QObject):
    """Todo lo que QML necesita ver; Python lo actualiza, QML solo lee."""
    accentChanged = Signal()
    accent2Changed = Signal()
    kickChanged = Signal()
    glowChanged = Signal()
    glowHChanged = Signal()
    hypeChanged = Signal()
    winOpacityChanged = Signal()
    levelsChanged = Signal()
    shapesChanged = Signal()
    particlesOnChanged = Signal()
    fxActiveChanged = Signal()
    awakeChanged = Signal()
    frozenChanged = Signal()
    fastChanged = Signal()
    densityChanged = Signal()
    coverChanged = Signal()
    prevCoverChanged = Signal()
    coverMixChanged = Signal()
    fsCoverChanged = Signal()
    fsTitleChanged = Signal()
    fsArtistChanged = Signal()
    linesChanged = Signal()
    lineIdxChanged = Signal()
    lineFracChanged = Signal()
    posChanged = Signal()
    durChanged = Signal()
    playingChanged = Signal()
    showDiagChanged = Signal()
    diagChanged = Signal()
    curveOKChanged = Signal()
    glowImageChanged = Signal()

    kickHit = Signal(float)
    burstRequested = Signal(float, float, float, float, int, float)
    # acciones desde QML
    sigTogglePause = Signal()
    sigNext = Signal()
    sigPrev = Signal()
    sigSeek = Signal(float)
    sigSeekLine = Signal(int)
    sigFsClosed = Signal()
    sigFps = Signal(str, int)

    accent = _P("accent", QColor, accentChanged)
    accent2 = _P("accent2", QColor, accent2Changed)
    kick = _P("kick", float, kickChanged)
    glow = _P("glow", float, glowChanged)
    glowH = _P("glowH", float, glowHChanged)
    hype = _P("hype", float, hypeChanged)
    winOpacity = _P("winOpacity", float, winOpacityChanged)
    levels = _P("levels", "QVariantList", levelsChanged)
    shapes = _P("shapes", "QVariantList", shapesChanged)
    particlesOn = _P("particlesOn", bool, particlesOnChanged)
    fxActive = _P("fxActive", bool, fxActiveChanged)
    awake = _P("awake", bool, awakeChanged)
    frozen = _P("frozen", bool, frozenChanged)
    fast = _P("fast", bool, fastChanged)
    density = _P("density", float, densityChanged)
    cover = _P("cover", int, coverChanged)
    prevCover = _P("prevCover", int, prevCoverChanged)
    coverMix = _P("coverMix", float, coverMixChanged)
    fsCover = _P("fsCover", int, fsCoverChanged)
    fsTitle = _P("fsTitle", str, fsTitleChanged)
    fsArtist = _P("fsArtist", str, fsArtistChanged)
    lines = _P("lines", "QVariantList", linesChanged)
    lineIdx = _P("lineIdx", int, lineIdxChanged)
    lineFrac = _P("lineFrac", float, lineFracChanged)
    pos = _P("pos", float, posChanged)
    dur = _P("dur", float, durChanged)
    playing = _P("playing", bool, playingChanged)
    showDiag = _P("showDiag", bool, showDiagChanged)
    diag = _P("diag", str, diagChanged)
    curveOK = _P("curveOK", bool, curveOKChanged)
    glowImage = _P("glowImage", str, glowImageChanged)

    def __init__(self):
        super().__init__()
        try:
            from PySide6 import __version_info__ as vi
            curve = tuple(vi[:2]) >= (6, 6)
        except Exception:
            curve = False
        self._v = {
            "accent": QColor(theme.accent), "accent2": QColor(theme.accent2),
            "kick": 0.0, "glow": 0.0, "glowH": 0.0, "hype": 0.0, "winOpacity": 1.0,
            "levels": [0.0] * 48, "shapes": _make_shapes(), "particlesOn": bool(theme.particles),
            "fxActive": False, "awake": True, "frozen": False, "fast": False, "density": 1.0,
            "cover": -1, "prevCover": -1, "coverMix": 1.0, "fsCover": -1, "fsTitle": "", "fsArtist": "",
            "lines": [], "lineIdx": -1, "lineFrac": 0.0, "pos": 0.0, "dur": 0.0, "playing": False,
            "showDiag": False, "diag": "", "curveOK": curve, "glowImage": _glow_png(),
        }

    def _set(self, name, val):
        if name in ("accent", "accent2"):
            val = QColor(val)
            if self._v[name].rgba() == val.rgba():
                return
        elif self._v[name] == val:
            return
        self._v[name] = val
        getattr(self, name + "Changed").emit()

    @Slot()
    def togglePause(self):
        self.sigTogglePause.emit()

    @Slot()
    def nextTrack(self):
        self.sigNext.emit()

    @Slot()
    def prevTrack(self):
        self.sigPrev.emit()

    @Slot(float)
    def seekTo(self, sec):
        self.sigSeek.emit(float(sec))

    @Slot(int)
    def seekLine(self, i):
        self.sigSeekLine.emit(int(i))

    @Slot()
    def fsClosed(self):
        self.sigFsClosed.emit()

    @Slot(str, int)
    def reportFps(self, which, n):
        self.sigFps.emit(which, int(n))


# ------------------------------------------------------------------ capas QQuickWidget
def _blurred(img):
    """Versión muy desenfocada de la portada para el fondo (pequeña: la GPU la estira)."""
    m = max(1, img.width() // 12)             # sin las esquinas redondeadas
    small = img.copy(m, m, img.width() - 2 * m, img.height() - 2 * m).scaled(
        64, 64, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation
    ).convertToFormat(QImage.Format.Format_RGB32)
    a = np.frombuffer(small.constBits(), dtype=np.uint8).reshape(64, 64, 4).astype(np.float32)
    r = 5
    for _ in range(3):
        for axis in (0, 1):
            pad = [(r, r) if i == axis else (0, 0) for i in range(3)]
            p = np.pad(a, pad, mode="edge")
            a = sum(np.take(p, np.arange(k, k + 64), axis=axis) for k in range(2 * r + 1)) / (2 * r + 1)
    out = np.ascontiguousarray(a.clip(0, 255).astype(np.uint8))
    blurred = QImage(out.data, 64, 64, 256, QImage.Format.Format_RGB32).copy()
    return blurred.scaled(384, 384, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)


def _provider_class():
    from PySide6.QtQuick import QQuickImageProvider

    class CoverProvider(QQuickImageProvider):
        def __init__(self, store):
            super().__init__(QQuickImageProvider.ImageType.Image)
            self.store = store

        def requestImage(self, id_, size, requested):
            key = str(id_).split("?")[0]
            blur = key.startswith("blur/")
            try:
                img = self.store.get(int(key.rsplit("/", 1)[-1]))
                if blur and img is not None and not img.isNull():
                    img = _blurred(img)
            except Exception:
                img = None
            if img is None or img.isNull():
                img = QImage(2, 2, QImage.Format.Format_ARGB32)
                img.fill(Qt.GlobalColor.transparent)
            return img
    return CoverProvider


class FxHub(QObject):
    """Estado compartido: puente, imágenes de portada, temporizador de ritmo y diagnóstico."""

    def __init__(self, player=None):
        super().__init__()
        self.player = player
        self.bridge = FxBridge()
        self.store = {}
        self._next_id = 1
        self._provider_cls = _provider_class()
        self.layers = []
        self.failed = False
        # estado de ritmo (se calcula en Python, solo cuando llega audio)
        self._mid = self._treb = 0.0
        self._glow = self._glow_h = self._glow_tgt = 0.0
        self._last_lv = 0.0
        self._last_act = time.monotonic()
        self._burst_until = 0.0
        self._hype_t = 0.0
        self._hype_v = 0.0
        self._m_last = time.monotonic()
        self._cpu_t = time.process_time()
        self._cpu_w = time.monotonic()
        self._fps = {}
        self._mix = QVariantAnimation(self)
        self._mix.setDuration(560)
        self._mix.setStartValue(0.0)
        self._mix.setEndValue(1.0)
        self._mix.setEasingCurve(QEasingCurve.Type.InOutQuad)
        self._mix.valueChanged.connect(lambda v: self.bridge._set("coverMix", float(v)))
        self._tm = QTimer(self)
        self._tm.timeout.connect(self._tick)
        self._tm.start(100)
        self.bridge.sigFps.connect(lambda w, n: self._fps.__setitem__(w, n))

    # ---- imágenes
    def add_image(self, pm):
        if pm is None:
            return -1
        img = pm.toImage() if hasattr(pm, "toImage") else pm
        i = self._next_id
        self._next_id += 1
        self.store[i] = img
        keep = {self.bridge._v["cover"], self.bridge._v["prevCover"], self.bridge._v["fsCover"], i}
        for k in [k for k in self.store if k not in keep and k < i - 4]:
            self.store.pop(k, None)
        return i

    def set_cover(self, pm):
        b = self.bridge
        new = self.add_image(pm)
        old = b._v["cover"]
        if old < 0 or not self.layers_visible():
            b._set("prevCover", -1)
            b._set("cover", new)
            b._set("coverMix", 1.0)
            return
        self._mix.stop()
        b._set("prevCover", old)
        b._set("coverMix", 0.0)
        b._set("cover", new)
        self._mix.start()

    def layers_visible(self):
        return any(l.isVisible() for l in self.layers)

    # ---- ritmo
    def on_levels(self, lv):
        b = self.bridge
        b._set("particlesOn", bool(theme.particles))
        if not theme.particles:
            self._glow = self._glow_h = 0.0
            self._push_glow()
            return
        n = len(lv)
        m = float(np.mean(lv[n // 8:max(2, n // 3)]))
        t = float(np.mean(lv[max(2 * n // 3, n // 3):n])) if n else 0.0
        self._mid = self._mid * 0.72 + m * 0.28
        self._treb = self._treb * 0.75 + t * 0.25
        glow_t = min(0.85, self._treb * 2.2 + self._mid)
        self._glow_tgt = glow_t
        self._last_lv = time.monotonic()
        self._last_act = self._last_lv
        if glow_t > self._glow:
            self._glow = glow_t
        h_t = min(1.0, self._treb * 1.7 + self._mid * 0.8)
        if h_t > self._glow_h:
            self._glow_h = h_t
        self._push_glow()

    def _push_glow(self):
        b = self.bridge
        b._set("glow", round(self._glow, 3))
        b._set("glowH", round(self._glow_h, 3))
        b._set("fxActive", self._glow > 0.008 or time.monotonic() < self._burst_until)

    def touch(self):
        self._last_act = time.monotonic()
        if self.bridge._v["frozen"]:
            self.bridge._set("frozen", False)

    def burst(self, x0, y0, x1, y1, count, speed):
        if not theme.particles:
            return
        if x1 < x0:
            x0, x1 = x1, x0
        if y1 < y0:
            y0, y1 = y1, y0
        self._burst_until = time.monotonic() + 1.6
        self.touch()
        self.bridge._set("fxActive", True)
        self.bridge.burstRequested.emit(x0, y0, max(1.0, x1 - x0), max(1.0, y1 - y0), int(count), float(speed))

    def _tick(self):
        b = self.bridge
        now = time.monotonic()
        dt = min(0.25, max(0.0, now - self._m_last))
        self._m_last = now
        # color del tema (la animación de acento lo cambia con el tiempo)
        b._set("accent", QColor(theme.accent))
        b._set("accent2", QColor(theme.accent2))
        # decaimiento del brillo
        if self._glow > 0.0 or self._glow_h > 0.0:
            quiet = (now - self._last_lv) > 0.25 or self._glow_tgt < 0.03
            k = math.exp(-dt / (0.30 if quiet else 3.3))
            self._glow = 0.0 if self._glow * k < 0.008 else self._glow * k
            self._glow_h = 0.0 if self._glow_h * k < 0.008 else self._glow_h * k
            self._push_glow()
        elif b._v["fxActive"] and now >= self._burst_until:
            self._push_glow()
        # "hype": sube rápido, baja lento
        diff = self._hype_t - self._hype_v
        if abs(diff) > 0.0005:
            step = dt * (4.8 if diff > 0 else 1.6)
            self._hype_v = min(self._hype_t, self._hype_v + step) if diff > 0 else max(self._hype_t, self._hype_v - step)
            b._set("hype", round(self._hype_v, 2))
        # congelar el movimiento si lleva rato sin actividad
        idle = (now - self._last_act) > IDLE_FREEZE_S and b._v["kick"] < 0.02 and not b._v["fxActive"]
        if b._v["awake"]:
            b._set("frozen", bool(idle))
        self._tm.setInterval(60 if (self._glow > 0 or abs(diff) > 0.0005) else 120)
        if b._v["showDiag"] and now - self._cpu_w >= 1.0:
            self._refresh_diag(now)

    # ---- diagnóstico
    def api_name(self):
        for l in self.layers:
            try:
                ri = l.quickWindow().rendererInterface()
                if ri is not None:
                    return ri.graphicsApi().name
            except Exception:
                continue
        return "?"

    def _refresh_diag(self, now):
        cpu_t = time.process_time()
        pct = 100.0 * (cpu_t - self._cpu_t) / max(0.001, now - self._cpu_w)
        self._cpu_t, self._cpu_w = cpu_t, now
        b = self.bridge._v
        lines = [
            "VOLTONE · diagnóstico (F12)",
            "API gráfica : %s" % self.api_name(),
            "CPU proceso : %.0f %%" % pct,
            "fps fondo/frente : %s / %s" % (self._fps.get("bg", 0), self._fps.get("front", 0)),
            "movimiento : %s%s" % ("congelado" if b["frozen"] else "activo", " (rápido)" if b["fast"] else ""),
            "brillo %.2f · kick %.2f · hype %.2f" % (b["glow"], b["kick"], b["hype"]),
        ]
        lines += self._thread_cpu(now)
        lines += getattr(self, "_prof_lines", [])
        self.bridge._set("diag", "\n".join(lines))

    def _thread_cpu(self, now):
        """CPU por hilo (de /proc): dice qué parte consume realmente."""
        out = []
        try:
            tick = os.sysconf("SC_CLK_TCK")
            cur = {}
            for tid in os.listdir("/proc/self/task"):
                try:
                    st = open("/proc/self/task/%s/stat" % tid).read()
                    name = st[st.index("(") + 1:st.rindex(")")]
                    parts = st[st.rindex(")") + 2:].split()
                    cur[tid] = (name, (int(parts[11]) + int(parts[12])) / tick)
                except Exception:
                    continue
            prev = getattr(self, "_thr", {})
            dt = max(0.001, now - getattr(self, "_thr_t", now - 1.0))
            rows = sorted(((100.0 * (v[1] - prev.get(k, (0, v[1]))[1]) / dt, v[0]) for k, v in cur.items()), reverse=True)
            self._thr, self._thr_t = cur, now
            out = ["  %3.0f%%  %s" % (p, n) for p, n in rows[:5] if p >= 1]
        except Exception:
            pass
        return ["hilos:"] + out if out else []

    def _start_prof(self):
        """Perfila 4 s el hilo principal de Python y muestra las funciones que más tiempo consumen."""
        import cProfile
        import pstats
        self._prof_lines = []
        pr = cProfile.Profile()

        def stop():
            try:
                pr.disable()
                st = pstats.Stats(pr)
                rows = sorted(st.stats.items(), key=lambda kv: kv[1][2], reverse=True)[:8]
                tot = sum(v[2] for v in st.stats.values()) or 1.0
                out = ["python (4 s):"]
                for (fn, ln, name), v in rows:
                    out.append("  %2.0f%% %s:%s %s" % (100 * v[2] / tot, os.path.basename(fn), ln, name))
                self._prof_lines = out
                print("\n".join(out))
            except Exception:
                pass
        pr.enable()
        QTimer.singleShot(4000, stop)

    def toggle_diag(self):
        on = not self.bridge._v["showDiag"]
        self.bridge._set("showDiag", on)
        if on:
            self._cpu_t, self._cpu_w = time.process_time(), time.monotonic()
            self._fps.clear()
            self.bridge._set("diag", "midiendo…")
            self._start_prof()
        else:
            self._prof_lines = []
        return on


class QmlLayer(object):
    """Mezcla para QQuickWidget: contexto, proveedor de imágenes y carga del QML."""

    @staticmethod
    def _setup(widget, hub, qml, transparent=False):
        from PySide6.QtQuickWidgets import QQuickWidget
        widget.setResizeMode(QQuickWidget.ResizeMode.SizeRootObjectToView)
        if transparent:
            widget.setAttribute(Qt.WidgetAttribute.WA_AlwaysStackOnTop, True)
            widget.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
            widget.setClearColor(Qt.GlobalColor.transparent)
        else:
            widget.setClearColor(QColor(5, 5, 8))
        eng = widget.engine()
        eng.addImageProvider("cover", hub._provider_cls(hub.store))
        widget.rootContext().setContextProperty("fx", hub.bridge)
        widget.setSource(QUrl.fromLocalFile(str(QML_DIR / qml)))
        if widget.status() == QQuickWidget.Status.Error:
            hub.failed = True
            for e in widget.errors():
                print("[fx] QML:", e.toString())
        hub.layers.append(widget)


def make_backdrop(parent, player):
    """Devuelve (backdrop, hub) o (None, None) si no se puede usar QML."""
    if os.environ.get("VOLTONE_QML", "").strip().lower() not in ("full", "force") or not qml_enabled():
        return None, None      # por defecto el fondo sigue siendo el clásico: QML solo en pantalla completa
    try:
        hub = FxHub(player)
        bd = QmlBackdrop(parent, hub)
        if hub.failed:
            return None, None
        return bd, hub
    except Exception as exc:
        print("[fx] no se pudo crear la capa QML:", exc)
        return None, None


def make_hub(player):
    """Solo para la pantalla completa en QML (el fondo clásico se mantiene)."""
    if not qml_enabled():
        return None
    try:
        return FxHub(player)
    except Exception as exc:
        print("[fx] sin pantalla completa QML:", exc)
        return None


class QmlBackdrop(_QQW):
    """Sustituto de Backdrop: misma API, dibujado por la GPU."""

    def __init__(self, parent, hub):
        super().__init__(parent)
        self.hub = hub
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        QmlLayer._setup(self, hub, "Backdrop.qml")
        self.flames = None
        self._perf = 0

    # ---- API de Backdrop
    def make_flames(self, parent):
        self.flames = QmlFlames(parent, self.hub)
        return self.flames

    def set_source(self, pm):
        self.hub.set_cover(pm)

    def set_kick(self, v):
        b = self.hub.bridge
        v = max(0.0, min(1.0, float(v)))
        prev = b._v["kick"]
        if v != prev:
            b._set("kick", v)
            self.hub.touch()
            if v > 0.45 >= prev:
                b.kickHit.emit(v)

    def set_levels(self, lv):
        if lv is None or len(lv) == 0:
            return
        self.hub.on_levels(lv)

    def set_hype(self, h):
        self.hub._hype_t = max(0.0, min(1.0, float(h)))

    def set_fast(self, fast):
        self.hub.bridge._set("fast", bool(fast))

    def set_window_opacity(self, value):
        self.hub.bridge._set("winOpacity", max(0.7, min(1.0, float(value))))

    def sleep(self):
        self.hub.bridge._set("awake", False)

    def wake(self):
        self.hub.bridge._set("awake", True)
        self.hub.touch()

    def clear_particles(self):
        self.hub._glow = self.hub._glow_h = 0.0
        self.hub._burst_until = 0.0
        self.hub._push_glow()

    def burst_from(self, x0, y0, x1, y1, count=46, speed=1.1):
        self.hub.burst(x0, y0, x1, y1, count, speed)

    def add_soft(self, x0, y0, x1, y1, count, energy):
        if count > 0:
            self.hub.burst(x0, y0, x1, y1, max(1, int(count)), 0.35 + 0.5 * float(energy))

    @property
    def has_activity(self):
        return self.hub.bridge._v["fxActive"]


class QmlFlames(_QQW):
    """Capa frontal transparente (llamas y luz) sobre todos los paneles."""

    def __init__(self, parent, hub):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        QmlLayer._setup(self, hub, "Flames.qml", transparent=True)


class QmlFocus(_QQW):
    """Sustituto de FocusOverlay: pantalla completa dibujada en QML."""

    def __init__(self, player, hub):
        super().__init__(player.centralWidget())
        self.player = player
        self.hub = hub
        self._closing = False
        self._times = []
        self._dur = 0.0
        self._last_lv_t = 0.0
        self._last_pos = -1.0
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        QmlLayer._setup(self, hub, "Focus.qml")
        self.hide()
        b = hub.bridge
        b.sigTogglePause.connect(player.toggle_pause)
        b.sigNext.connect(lambda: player.next_track())
        b.sigPrev.connect(player.prev_track)
        b.sigSeek.connect(self._seek)
        b.sigSeekLine.connect(self._seek_line)
        b.sigFsClosed.connect(self._on_closed)

    # ---- propiedades que player.py asigna
    @property
    def dur(self):
        return self._dur

    @dur.setter
    def dur(self, v):
        self._dur = float(v or 0)
        self.hub.bridge._set("dur", self._dur)

    def _call(self, name):
        root = self.rootObject()
        if root is not None:
            QMetaObject.invokeMethod(root, name)

    # ---- ciclo de vida
    def open(self):
        root = self.player.centralWidget()
        self.setGeometry(root.rect())
        self._closing = False
        self.sync()
        self.show()
        self.raise_()
        self.player.backdrop.hide()      # el fondo queda tapado: no se renderiza
        self.player._place_flames()
        self.setFocus()
        self._call("open")

    def dismiss(self):
        if not self.isVisible() or self._closing:
            return
        self._closing = True
        self._call("close")

    def _on_closed(self):
        self._closing = False
        self.hide()
        self.player.backdrop.show()
        self.player.backdrop.lower()
        self.player._place_flames()
        self.player.centralWidget().update()
        self.player.setFocus()

    def hideEvent(self, e):
        super().hideEvent(e)
        self._closing = False

    # ---- datos
    def sync(self):
        pl, b = self.player, self.hub.bridge
        if not (0 <= pl.current_idx < len(pl.entries)):
            b._set("fsTitle", "Nada sonando")
            b._set("fsArtist", "")
            b._set("lines", [])
            self._times = []
            b._set("fsCover", -1)
            return
        e = pl.entries[pl.current_idx]
        try:
            artist, title = pl.meta[pl.current_idx]
        except Exception:
            artist, title = e.get("channel", ""), e.get("title", "")
        b._set("fsTitle", title)
        b._set("fsArtist", artist)
        data = list(getattr(pl, "lyrics_data", []) or [])
        self._times = [float(t) for t, _ in data]
        b._set("lines", [(txt.strip() or "♪") for _, txt in data])
        b._set("lineIdx", -1)
        self.dur = float(getattr(pl, "_cur_dur", 0) or e.get("duration") or 0)
        b._set("playing", not bool(getattr(pl.player, "pause", True)))
        self._load_cover(e["id"])

    def _load_cover(self, vid):
        from widgets import make_square, placeholder
        from yt import have_thumb, thumb_path
        size = int(max(150, min(900, max(self.width(), 600) * 0.45)))
        pm = None
        if have_thumb(vid):
            pm = make_square(QImage(str(thumb_path(vid))), size, 26, not self.player.color_art)
        pm = pm or placeholder(size, 26)
        self.hub.bridge._set("fsCover", self.hub.add_image(pm))

    def set_frame(self, levels, kick):
        now = time.monotonic()
        if now - self._last_lv_t < 0.030:
            return
        self._last_lv_t = now
        b = self.hub.bridge
        if levels is not None and len(levels):
            n = 48
            cur = b._v["levels"]
            out = []
            ln = len(levels)
            for i in range(n):
                v = float(levels[min(ln - 1, i * ln // n)])
                o = cur[i]
                out.append(round(v if v > o else o * 0.78 + v * 0.22, 3))
            b._set("levels", out)
        b._set("playing", not bool(getattr(self.player.player, "pause", True)))

    def set_pos(self, t):
        t = float(t)
        b = self.hub.bridge
        if abs(t - self._last_pos) >= 0.04:
            self._last_pos = t
            b._set("pos", t)
        ts = self._times
        if not ts:
            return
        idx = -1
        for i, lt in enumerate(ts):
            if t >= lt:
                idx = i
            else:
                break
        frac = 0.0
        if idx >= 0:
            end = ts[idx + 1] if idx + 1 < len(ts) else ts[idx] + 6.0
            span = max(0.5, min(end - ts[idx], 9.0))
            frac = max(0.0, min(1.0, (t - ts[idx]) / span * 1.12))
        b._set("lineIdx", idx)
        if abs(frac - b._v["lineFrac"]) > 0.006 or frac in (0.0, 1.0):
            b._set("lineFrac", round(frac, 3))

    def _seek(self, sec):
        try:
            self.player.player.seek(sec, "absolute")
        except Exception:
            pass

    def _seek_line(self, i):
        if 0 <= i < len(self._times):
            self._seek(self._times[i])

    def keyPressEvent(self, e):
        k = e.key()
        if k in (Qt.Key.Key_Escape, Qt.Key.Key_F):
            self.dismiss()
        else:
            super().keyPressEvent(e)
