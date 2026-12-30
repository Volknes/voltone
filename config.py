"""Configuración, paleta, tema y utilidades compartidas de VOLTONE."""
import json
import locale
import math
import os
import re
import subprocess
import sys
import threading
from pathlib import Path

locale.setlocale(locale.LC_NUMERIC, "C")

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QColor

IS_WIN = sys.platform == "win32"
IS_MAC = sys.platform == "darwin"
IS_LINUX = sys.platform.startswith("linux")
FROZEN = bool(getattr(sys, "frozen", False))
APP_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))

# mpv necesita encontrar yt-dlp (y un entorno JS como deno/node): el bin del venv, la carpeta del programa
# empaquetado y su subcarpeta "bin" van al PATH.
_extra = [str(Path(sys.executable).parent), str(APP_DIR), str(APP_DIR / "bin")]
if FROZEN:
    _extra += [str(Path(sys.executable).parent / "bin"), str(Path(sys.executable).parent)]
os.environ["PATH"] = os.pathsep.join(dict.fromkeys(_extra)) + os.pathsep + os.environ.get("PATH", "")
if IS_WIN and hasattr(os, "add_dll_directory"):            # libmpv-2.dll empaquetada junto al programa
    for _d in (APP_DIR, Path(sys.executable).parent):
        try:
            os.add_dll_directory(str(_d))
        except Exception:
            pass


def _js_runtime_option():
    """yt-dlp necesita un entorno JavaScript para YouTube: deno (empaquetado) o node si están disponibles."""
    import shutil
    for name in ("deno", "node"):
        if shutil.which(name):
            return "js-runtimes=" + name
    return ""


JS_RAW = _js_runtime_option()

# ---------------------------------------------------------------- configuración
VERSION = "1.2.0"          # tiene que coincidir con la etiqueta de la release (v1.2.0)
AUTOPLAY = True
COLOR_ART = False
BARS = 48
SAMPLE_RATE = 44100
FFT_SIZE = 2048
COVER = 280
ANIM_MS = 280
PAUSE_UNFOCUSED = True
IDLE_MOTION_MS = 66
BUSY_MOTION_MS = 33
IDLE_FREEZE_S = 30
if IS_WIN:
    CACHE_DIR = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local")) / "VOLTONE" / "cache"
elif IS_MAC:
    CACHE_DIR = Path.home() / "Library" / "Caches" / "VOLTONE"
else:
    CACHE_DIR = Path.home() / ".cache" / "reproductor"
LIBRARY_FILE = CACHE_DIR / "library.json"
THUMB_DIR = CACHE_DIR / "thumbs"

# Paleta monocromática
BG, CARD, SURFACE, BORDER = "#000000", "#000000", "#080808", "#38383c"
LINE = "#3a3a3e"
SHADOW = "#2e2e32"
TEXT, MUTED, DIM = "#f2f2f2", "#bcbcc2", "#a2a2aa"

# Colores de acento predefinidos (tema fijo)
ACCENT_PRESETS = {
    "voltone": TEXT,
    "azul": "#3b82f6",
    "rosa": "#ec4899",
    "verde": "#22c55e",
    "neon": "#22d3ee",
    "naranja": "#f97316",
    "morado": "#a855f7",
}

# ---------------------------------------------------------------- tema
def secondary_color(color):
    """Tono secundario del acento (giro de matiz) para el degradado a dos tonos."""
    c = QColor(color)
    if not c.isValid():
        return QColor(TEXT)
    h, s, v, a = c.getHsv()
    if h < 0:
        return QColor(c)
    c2 = QColor()
    c2.setHsv((h + 42) % 360, s, v, a)
    return c2


# ID pública de la aplicación «VOLTONE» en Discord (Rich Presence)
DISCORD_APP_ID = "1585312015323242700"


class Theme:
    """Estado de tema global: acento dinámico según la carátula, tono y modo compacto."""
    def __init__(self):
        self.accent = QColor(TEXT)
        self.accent2 = QColor(TEXT)
        self.base = QColor(TEXT)
        self.dynamic = True
        self.compact = False
        self.particles = True
        self.splash = True
        self.notifications = True
        self.discord = True
        self.kick = 0.0
        self.accent_name = "voltone"
        self.accent_fixed = None  # QColor cuando no es dinámico
        self.window_alpha = 100   # opacidad de ventanas (70-100)

    def set_accent(self, color):
        self.accent = QColor(color)
        self.accent2 = secondary_color(self.accent)

    def reset(self):
        self.accent = QColor(self.base)
        self.accent2 = secondary_color(self.accent)

    def shadow(self):
        """Sombra dura 'pop': gris oscuro, igual que las líneas."""
        return QColor(SHADOW)

    def tint(self, alpha):
        c = QColor(self.accent)
        c.setAlpha(int(max(0, min(255, alpha))))
        return c

    def mix(self, other, t):
        a, b = self.accent, QColor(other)
        t = max(0.0, min(1.0, t))
        return QColor(
            int(a.red() * (1 - t) + b.red() * t),
            int(a.green() * (1 - t) + b.green() * t),
            int(a.blue() * (1 - t) + b.blue() * t),
        )

    @property
    def hex(self):
        return self.accent.name()


theme = Theme()


def accent_from_image(img, fallback=None):
    """Extrae un color de acento representativo (hue dominante saturado) de una carátula."""
    fallback = fallback or QColor(TEXT)
    try:
        if img.isNull():
            return fallback
        small = img.scaled(48, 48, __import__("PySide6.QtCore", fromlist=["Qt"]).Qt.IgnoreAspectRatio,
                           __import__("PySide6.QtCore", fromlist=["Qt"]).Qt.SmoothTransformation).convertToFormat(
            __import__("PySide6.QtGui", fromlist=["QImage"]).QImage.Format_RGB32)
        rr = gg = bb = wsum = 0.0
        for y in range(small.height()):
            for x in range(small.width()):
                col = QColor(small.pixel(x, y))
                h, s, l, _ = col.getHsl()
                if s < 50 or l < 35 or l > 205:
                    continue
                w = (s / 255.0) ** 1.6 * (1.0 - abs(l - 130) / 130.0)
                if w <= 0:
                    continue
                rr += col.red() * w
                gg += col.green() * w
                bb += col.blue() * w
                wsum += w
        if wsum <= 0:
            return fallback
        avg = QColor(int(rr / wsum), int(gg / wsum), int(bb / wsum))
        h, s, _, _ = avg.getHsl()
        sat = min(242, int(s * 1.1 + 55))
        return QColor.fromHsl(h, sat, 158)
    except Exception:
        return fallback


# ---------------------------------------------------------------- utilidades
def fmt_time(seconds):
    seconds = max(0, int(seconds or 0))
    return f"{seconds // 60}:{seconds % 60:02d}"


def fmt_long(seconds):
    seconds = max(0, int(seconds or 0))
    h, rem = divmod(seconds, 3600)
    return f"{h}:{rem // 60:02d}:{rem % 60:02d}" if h else f"{rem // 60}:{rem % 60:02d}"


def entry_duration(e):
    """Duración en segundos de una entrada; 0 si no se conoce."""
    try:
        d = float(e.get("duration") or 0)
        return d if d > 0 else 0.0
    except (TypeError, ValueError):
        return 0.0


NOISE = re.compile(
    r"\s*[\(\[][^)\]]*(official|video|audio|lyric|clip|hd|hq|4k|remaster|visualizer)[^)\]]*[\)\]]",
    re.I)


def split_title(title, channel=""):
    t = NOISE.sub("", title).strip()
    for sep in (" - ", " – ", " — "):
        if sep in t:
            artist, song = t.split(sep, 1)
            return artist.strip(), song.strip()
    ch = re.sub(r"\s*-\s*Topic$", "", channel or "").strip()
    return ch, t


def compute_meta(entries):
    return [split_title(e["title"], e.get("channel", "")) for e in entries]


LIST_RE = re.compile(r"[?&]list=([A-Za-z0-9_-]+)")
BARE_ID_RE = re.compile(r"(PL|UU|OL|FL|LL)[A-Za-z0-9_-]{10,}")


def parse_playlist_link(text):
    t = (text or "").strip()
    if not t:
        return None
    m = LIST_RE.search(t)
    if m:
        pid = m.group(1)
        if pid.startswith("RD"):
            return pid, t
        return pid, f"https://www.youtube.com/playlist?list={pid}"
    if BARE_ID_RE.fullmatch(t):
        return t, f"https://www.youtube.com/playlist?list={t}"
    return None


def clean_error(msg):
    msg = re.sub(r"\x1b\[[0-9;]*m", "", str(msg)).replace("ERROR: ", "").strip()
    return (msg.splitlines() or ["Error desconocido"])[0][:200]


def classify_end_reason(event):
    try:
        ev = event if isinstance(event, dict) else event.as_dict()
        inner = ev.get("event", ev)
        reason = inner.get("reason") if isinstance(inner, dict) else None
        if reason is None:
            reason = ev.get("reason")
    except Exception:
        return "other"
    if isinstance(reason, bytes):
        reason = reason.decode(errors="ignore")
    r = str(reason).lower()
    if r == "0" or "eof" in r:
        return "eof"
    if r == "4" or "error" in r:
        return "error"
    return "other"


def ffmpeg_has_rubberband():
    import subprocess
    try:
        out = subprocess.run(["ffmpeg", "-hide_banner", "-filters"], capture_output=True, text=True, timeout=8).stdout
        return "rubberband" in out
    except Exception:
        return False


def ease_out_back(x, c=1.70158):
    x = max(0.0, min(1.0, x)) - 1.0
    return 1.0 + (c + 1.0) * x ** 3 + c * x ** 2


def mix_color(a, b, t):
    t = max(0.0, min(1.0, t))
    return QColor(
        int(a.red() + (b.red() - a.red()) * t),
        int(a.green() + (b.green() - a.green()) * t),
        int(a.blue() + (b.blue() - a.blue()) * t),
        int(a.alpha() + (b.alpha() - a.alpha()) * t),
    )


def _lerp(a, b, k):
    return a + (b - a) * k


def _smooth(x, a, b):
    k = max(0.0, min(1.0, (x - a) / (b - a)))
    return k * k * (3.0 - 2.0 * k)


# Inicializar locale numérico (ya se configuró al importar este módulo)


# ---------------------------------------------------------------- vigilante de escritorio (i3)
class DesktopWatcher(QObject):
    """Detecta si la ventana está en el escritorio de i3 visible para ahorrar recursos."""

    changed = Signal(bool)

    def __init__(self, title=None, wid=None):
        super().__init__()
        self.title = title
        self.wid = wid
        self._last = None
        self._stop = False
        self._proc = None
        import shutil
        if shutil.which("i3-msg"):                           # solo existe en i3; en otros sistemas no hace nada
            threading.Thread(target=self._run, daemon=True).start()

    def _window_visible(self):
        try:
            tree = json.loads(
                subprocess.run(
                    ["i3-msg", "-t", "get_tree"],
                    capture_output=True, text=True, timeout=2,
                ).stdout
            )
        except Exception:
            return True
        focused = None
        window = None

        def walk(node, parent_ws):
            nonlocal focused, window
            if node.get("type") == "workspace":
                parent_ws = node
                if node.get("focused"):
                    focused = node
            props = node.get("window_properties") or {}
            klass = f"{props.get('class', '')} {props.get('instance', '')}".lower()
            if (
                (self.wid and node.get("window") == self.wid)
                or (self.title and props.get("title") == self.title)
                or "reproductor" in klass
            ):
                window = parent_ws
            for c in node.get("nodes", []) + node.get("floating_nodes", []):
                walk(c, parent_ws)

        walk(tree, None)
        if focused is None or window is None:
            return True
        return focused.get("id") == window.get("id")

    def _emit(self, value):
        if value != self._last:
            self._last = value
            self.changed.emit(value)

    def _run(self):
        self._emit(self._window_visible())
        try:
            self._proc = subprocess.Popen(
                ["i3-msg", "-t", "subscribe", "-m", '["workspace","window"]'],
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
            )
        except Exception:
            return
        for line in self._proc.stdout:
            if self._stop:
                break
            try:
                change = (json.loads(line) or {}).get("change")
            except Exception:
                change = None
            if change in ("title", "mark", "urgent"):
                continue
            self._emit(self._window_visible())

    def stop(self):
        self._stop = True
        if self._proc:
            try:
                self._proc.terminate()
                self._proc.wait(timeout=1)
            except Exception:
                try:
                    self._proc.kill()
                except Exception:
                    pass


# ---------------------------------------------------------------- teclas multimedia globales (X11)
class MediaGrabber(QObject):
    """Captura teclas multimedia a nivel global (X11) en un hilo aparte.

    Abre una conexión X propia y hace XGrabKey sobre la raíz; los eventos llegan a
    esta conexión aunque la ventana no tenga el foco. En Wayland se desactiva en
    silencio (siguen funcionando las QShortcut de la ventana)."""
    pressed = Signal(str)
    ACTIONS = {
        0x1008FF14: "play",  # XF86AudioPlay
        0x1008FF19: "play",  # XF86AudioPause
        0x1008FF15: "play",  # XF86AudioStop
        0x1008FF16: "prev",  # XF86AudioPrev
        0x1008FF17: "next",  # XF86AudioNext
        0x1008FF11: "vdown", # XF86AudioLowerVolume
        0x1008FF13: "vup",   # XF86AudioRaiseVolume
        0x1008FF12: "mute",  # XF86AudioMute
    }
    def start(self):
        if not IS_LINUX: return
        if "DISPLAY" not in os.environ: return
        if os.environ.get("XDG_SESSION_TYPE", "").lower() == "wayland": return
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        try:
            import ctypes
            x11 = ctypes.cdll.LoadLibrary("libX11.so.6")
        except Exception:
            return
        class XKeyEvent(ctypes.Structure):
            _fields_ = [("type", ctypes.c_int),
                        ("serial", ctypes.c_ulong),
                        ("send_event", ctypes.c_int),
                        ("display", ctypes.c_void_p),
                        ("window", ctypes.c_ulong),
                        ("root", ctypes.c_ulong),
                        ("subwindow", ctypes.c_ulong),
                        ("time", ctypes.c_ulong),
                        ("x", ctypes.c_int),
                        ("y", ctypes.c_int),
                        ("x_root", ctypes.c_int),
                        ("y_root", ctypes.c_int),
                        ("state", ctypes.c_uint),
                        ("keycode", ctypes.c_uint),
                        ("same_screen", ctypes.c_int)]
        class XEvent(ctypes.Structure):
            _fields_ = [("type", ctypes.c_int), ("pad", ctypes.c_byte * 200)]
        XErrorHandler = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p)
        @XErrorHandler
        def _noop_x_error(dpy, ev):
            return 0  # Ignora errores (p.ej. BadAccess si otra app ya grabó la tecla)
        x11.XSetErrorHandler(_noop_x_error)
        x11.XOpenDisplay.argtypes = [ctypes.c_char_p]
        x11.XOpenDisplay.restype = ctypes.c_void_p
        x11.XDefaultRootWindow.argtypes = [ctypes.c_void_p]
        x11.XDefaultRootWindow.restype = ctypes.c_ulong
        x11.XKeysymToKeycode.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
        x11.XKeysymToKeycode.restype = ctypes.c_ubyte
        x11.XGrabKey.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_uint, ctypes.c_ulong, ctypes.c_int, ctypes.c_int, ctypes.c_int]
        x11.XSync.argtypes = [ctypes.c_void_p, ctypes.c_int]
        x11.XNextEvent.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        x11.XCloseDisplay.argtypes = [ctypes.c_void_p]
        x11.XKeycodeToKeysym.argtypes = [ctypes.c_void_p, ctypes.c_ubyte, ctypes.c_int]
        x11.XKeycodeToKeysym.restype = ctypes.c_ulong
        try:
            dpy = x11.XOpenDisplay(None)
            if not dpy: return
            root = x11.XDefaultRootWindow(dpy)
            AnyModifier = 0x8000
            grabbed = []
            for keysym in self.ACTIONS:
                kc = x11.XKeysymToKeycode(dpy, keysym)
                if kc:
                    x11.XGrabKey(dpy, kc, AnyModifier, root, 0, 0, 0)
                    grabbed.append((kc, keysym))
            x11.XSync(dpy, 0)
            ev = XEvent()
            while grabbed:
                if not x11.XNextEvent(dpy, ctypes.byref(ev)): break
                if ev.type == 2:  # KeyPress
                    ke = ctypes.cast(ctypes.byref(ev), ctypes.POINTER(XKeyEvent)).contents
                    ks = x11.XKeycodeToKeysym(dpy, ke.keycode, 0)
                    act = self.ACTIONS.get(ks)
                    if act: self.pressed.emit(act)
        finally:
            try:
                if dpy is not None: x11.XCloseDisplay(dpy)
            except Exception: pass


# ---------------------------------------------------------------- teclas multimedia globales (Windows)
class WinMediaGrabber(QObject):
    """Teclas multimedia globales en Windows (RegisterHotKey en un hilo con su bucle de mensajes)."""
    pressed = Signal(str)
    ACTIONS = {0xB3: "play", 0xB2: "play", 0xB0: "next", 0xB1: "prev"}   # VK_MEDIA_*

    def start(self):
        if IS_WIN:
            threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        try:
            import ctypes
            from ctypes import wintypes
            user32 = ctypes.windll.user32
            ids = {}
            for i, vk in enumerate(self.ACTIONS, 1):
                if user32.RegisterHotKey(None, i, 0x4000, vk):          # MOD_NOREPEAT
                    ids[i] = vk
            msg = wintypes.MSG()
            while ids and user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                if msg.message == 0x0312:                                # WM_HOTKEY
                    act = self.ACTIONS.get(ids.get(msg.wParam))
                    if act:
                        self.pressed.emit(act)
        except Exception:
            pass


def make_media_grabber():
    return WinMediaGrabber() if IS_WIN else MediaGrabber()
