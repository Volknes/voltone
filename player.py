"""Lógica principal del reproductor VOLTONE: Player, colas, playlists, mpv, letras, ajustes."""
import copy
import hashlib
import json
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PySide6.QtCore import (
    QEasingCurve, QEvent, QObject, QPoint, QPropertyAnimation, QRect, Qt, QTimer, QVariantAnimation, Signal,
)
from PySide6.QtGui import QColor, QFont, QGuiApplication, QImage, QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QAbstractButton, QAbstractItemView, QApplication, QButtonGroup, QDialog, QFrame, QHBoxLayout, QLabel,
    QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QMenu, QPushButton, QScrollArea,
    QFileDialog, QSizePolicy, QSlider, QStackedWidget, QVBoxLayout, QWidget,
    QGraphicsOpacityEffect,
)

import mpv

import net
import stream
from discord_rpc import Presence
from smtc import Smtc
from audio import AudioCapture
from config import (
    ACCENT_PRESETS, AUTOPLAY, JS_RAW, BORDER, BUSY_MOTION_MS, CACHE_DIR, COLOR_ART, COVER, DIM,
    IDLE_MOTION_MS, LIBRARY_FILE, LINE, MUTED, PAUSE_UNFOCUSED, SURFACE, TEXT, THUMB_DIR,
    accent_from_image, clean_error, compute_meta, entry_duration, fmt_long, fmt_time,
    parse_playlist_link, secondary_color, theme,
)
from fx import make_backdrop, make_hub, QmlFocus
from spotify import import_csv, import_spotify, is_csv_source, is_spotify_link
from yt import (
    download_thumb, fetch_lyrics_lrclib, fetch_playlist, fetch_video, have_thumb, notify_desktop, thumb_path,
)
from widgets import (
    AccentSlider, AnimatedStack, Backdrop, build_style, ClickableFrame, ConfirmDialog, CoverWidget, ElidedLabel,
    FlameLayer, FocusOverlay, LyricsView, LogoWidget, PlayControls, PopButton, PlaylistDelegate, SettingsOverlay,
    TextPromptDialog, TrackDelegate, Visualizer, VolumeButton, VolumeOverlay, WarnGlitch, WelcomeScreen,
    make_square, placeholder,
)


class TrackPickerDialog(QDialog):
    results_ready = Signal(int, object)

    def __init__(self, playlist_title, parent=None):
        super().__init__(parent)
        self.entry = None
        self.direct_text = ""
        self._seq = 0
        self.setWindowTitle("Añadir canción")
        self.setModal(True)
        self.resize(680, 560)
        self._debounce = QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.setInterval(550)
        self._debounce.timeout.connect(self._start_search)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 20, 22, 18)
        lay.setSpacing(10)
        title = QLabel("Añadir canción")
        title.setObjectName("h1")
        hint = QLabel(f"Para «{playlist_title}». Pegá un enlace/ID o escribí un nombre y elegí el resultado correcto.")
        hint.setObjectName("sub")
        hint.setWordWrap(True)
        self.edit = QLineEdit()
        self.edit.setPlaceholderText("Enlace de YouTube, ID o nombre de la canción…")
        self.edit.setClearButtonEnabled(True)
        self.edit.textChanged.connect(self._on_text)
        self.edit.returnPressed.connect(self._on_enter)
        self.status = QLabel("Escribí al menos 3 letras para buscar, o pegá un enlace.")
        self.status.setObjectName("sub")
        self.results = QListWidget()
        self.results.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.results.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.results.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.results.itemActivated.connect(self._accept_item)
        self.results.itemSelectionChanged.connect(self._update_add)
        row = QHBoxLayout()
        row.addStretch(1)
        self.b_cancel = PopButton("Cancelar", self)
        self.b_add = PopButton("Añadir", self)
        self.b_add.setObjectName("solid")
        self.b_add.setEnabled(False)
        self.b_cancel.clicked.connect(self.reject)
        self.b_add.clicked.connect(self._on_add)
        row.addWidget(self.b_cancel)
        row.addWidget(self.b_add)
        lay.addWidget(title)
        lay.addWidget(hint)
        lay.addWidget(self.edit)
        lay.addWidget(self.status)
        lay.addWidget(self.results, 1)
        lay.addLayout(row)
        self.results_ready.connect(self._on_results)
        self.setStyleSheet(
            "QDialog { background: #0b0b0d; }"
            "QListWidget { background: #070708; border: 1px solid #333338; border-radius: 14px; padding: 5px; }"
            "QListWidget::item { padding: 8px 10px; border-radius: 8px; }"
            "QListWidget::item:hover { background: #17171b; }"
            "QListWidget::item:selected { background: #26262c; color: #ffffff; }"
        )
        self.edit.setFocus()

    @staticmethod
    def _is_direct(text):
        if text.startswith(("http://", "https://")):
            return True
        return len(text) == 11 and all(c.isalnum() or c in "-_" for c in text)

    @staticmethod
    def _label(entry):
        title = entry.get("title") or entry.get("id") or ""
        channel = entry.get("channel") or ""
        dur = fmt_time(entry.get("duration") or 0)
        parts = [title]
        if channel:
            parts.append(channel)
        if dur and dur != "0:00":
            parts.append(dur)
        return "  ·  ".join(parts)

    def _on_text(self, text):
        text = text.strip()
        self._seq += 1
        self._debounce.stop()
        self.results.clear()
        self.entry = None
        self.direct_text = ""
        if not text:
            self.status.setText("Escribí al menos 3 letras para buscar, o pegá un enlace.")
            self.b_add.setEnabled(False)
            return
        if self._is_direct(text):
            self.status.setText("Enlace directo: se añadirá al confirmar.")
            self.b_add.setEnabled(True)
            return
        if len(text) < 3:
            self.status.setText("Escribí al menos 3 letras para buscar.")
            self.b_add.setEnabled(False)
            return
        self.status.setText("Buscando coincidencias…")
        self.b_add.setEnabled(False)
        self._debounce.start()

    def _on_enter(self):
        text = self.edit.text().strip()
        if self._is_direct(text):
            self.direct_text = text
            self.accept()
        elif self.results.currentItem() is not None:
            self._accept_item(self.results.currentItem())
        elif text:
            self._debounce.stop()
            self._start_search()

    def _start_search(self):
        query = self.edit.text().strip()
        if len(query) < 3 or self._is_direct(query):
            return
        self._seq += 1
        seq = self._seq
        self.results.clear()
        self.entry = None
        self.b_add.setEnabled(False)
        self.status.setText(f"Buscando «{query}»…")
        threading.Thread(target=self._search_worker, args=(seq, query), daemon=True).start()

    def _search_worker(self, seq, query):
        try:
            _, _, entries = fetch_playlist(f"ytsearch12:{query}")
            payload = entries
        except Exception as ex:
            payload = {"error": clean_error(ex)}
        self.results_ready.emit(seq, payload)

    def _on_results(self, seq, payload):
        if seq != self._seq or not self.isVisible():
            return
        self.results.clear()
        if isinstance(payload, dict) and payload.get("error"):
            self.status.setText(f"No se pudo buscar: {payload['error']}")
            return
        for entry in payload or []:
            it = QListWidgetItem(self._label(entry))
            it.setData(Qt.ItemDataRole.UserRole, entry)
            self.results.addItem(it)
        if self.results.count():
            self.status.setText(f"{self.results.count()} canciones encontradas. Elegí una.")
        else:
            self.status.setText("No se encontraron canciones con ese nombre.")
        self._update_add()

    def _update_add(self):
        self.b_add.setEnabled(self.results.currentItem() is not None)

    def _accept_item(self, item):
        self.entry = item.data(Qt.ItemDataRole.UserRole)
        self.accept()

    def _on_add(self):
        if self.entry is not None:
            self.accept()
        elif self._is_direct(self.edit.text().strip()):
            self.direct_text = self.edit.text().strip()
            self.accept()
        elif self.results.currentItem() is not None:
            self._accept_item(self.results.currentItem())


class Player(QMainWindow):
    fetch_done = Signal(object)
    import_progress = Signal(str)
    time_changed = Signal(float)
    duration_changed = Signal(float)
    net_checked = Signal(int, bool)          # (número de carga, hay internet) tras un fallo
    net_back = Signal()
    track_ended = Signal(str)
    thumb_ready = Signal(str)
    lyrics_ready = Signal(str, list)
    track_fetched = Signal(str, object)
    media_key = Signal(str)
    stream_ready = Signal(str, str, str)
    notify_ready = Signal(str, str, str)

    PAGE_LIBRARY, PAGE_NOW, PAGE_SEARCH, PAGE_PLAYLISTS, PAGE_QUEUE, PAGE_HISTORY = range(6)

    def __init__(self, initial_url=None):
        super().__init__()
        self.setAcceptDrops(True)
        self.initial_url = initial_url
        self.playlists = {}
        self.view_pid = None
        self.q_pid = None
        self.view_meta = []
        self.entries = []
        self.meta = []
        self.order = []
        self.user_queue = []
        self.pos = -1
        self.current_idx = -1
        self.shuffle = False
        self.repeat = 0
        self.errors = 0
        self.loading = False
        self.search_mode = "idle"
        self._rec_for = {}
        self.state_text = ""
        self.rows_by_id = {}
        self.color_art = COLOR_ART
        self.small = {}
        self.big = {}
        self.pool = ThreadPoolExecutor(max_workers=4)

        self.lyrics_data = []
        self.current_lyric_idx = -1
        self.saved_time_pos = 0.0
        self.current_id = None
        self._resumed_paused = False

        self.semitones = 0
        self.speed = 1.0
        self.pitch_correction = True
        self.loop_a = None
        self.loop_b = None
        self.keep_settings = False
        self.has_rubberband = self._ffmpeg_has_rubberband()
        self.volume_value = 70
        self.compact_mode = "auto"
        self.compact = False
        self._undo = None
        self._accent_cache = {}
        self._accent_to = QColor(TEXT)
        self._accent_anim = QVariantAnimation(self)
        self._accent_anim.setDuration(650)
        self._accent_anim.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self._accent_anim.valueChanged.connect(self._on_accent_tick)
        self._accent_anim.finished.connect(self._on_accent_done)
        self._load_settings_file()

        self.player = mpv.MPV(
            vid="no", ytdl=True, ytdl_format="bestaudio/best",
            ytdl_raw_options=JS_RAW, input_default_bindings=False,
            input_vo_keyboard=False, osc=False, idle="yes", volume=self.volume_value,
            network_timeout=15, cache_pause_initial="no",
            demuxer_lavf_analyzeduration=0.5, demuxer_lavf_probesize=131072,
        )
        self._hook_mpv()
        self._build_ui()
        self._attach_flames()
        self._build_shortcuts()
        self._start_media_keys()

        self.settings_overlay = SettingsOverlay(self)
        self.focus_overlay = QmlFocus(self, self._fx_hub) if self._fx_hub is not None else FocusOverlay(self)
        self.volume_overlay = VolumeOverlay(self)
        self._refresh_style()

        self.fetch_done.connect(self.on_fetch_done)
        self.stream_ready.connect(self._on_stream_ready)
        self.import_progress.connect(lambda t: self.pl_status.setText(t))
        self.time_changed.connect(self.on_time)
        self.duration_changed.connect(self.on_duration)
        self.track_ended.connect(self.on_track_ended)
        self.net_checked.connect(self._on_net_checked)
        self.net_back.connect(self._on_net_back)
        self.thumb_ready.connect(self.on_thumb)
        self.lyrics_ready.connect(self.on_lyrics_ready)
        self.track_fetched.connect(self.on_track_fetched)

        self.active = True
        self._ws_visible = True
        self._app_active = True
        self._sleep_timer = QTimer(self)
        self._sleep_timer.setSingleShot(True)
        self._sleep_timer.timeout.connect(self._maybe_sleep)
        _qapp = QGuiApplication.instance()
        if _qapp is not None:
            _qapp.applicationStateChanged.connect(self._on_app_state)
        self._last_levels = None
        self._hype = 0.0
        self._quiet = 0.0
        self._peak = 0.0
        self._last_tick = time.monotonic()
        self._pulse_v = 0.0
        self._soft_frac = 0.0
        self.notify_ready.connect(self._notify_now)
        stream.warmup()
        self.presence = Presence()
        self.presence.enabled = bool(theme.discord)
        self.smtc = Smtc()
        self.smtc.play.connect(lambda: self.toggle_pause() if getattr(self.player, "pause", False) else None)
        self.smtc.pause.connect(lambda: self.toggle_pause() if not getattr(self.player, "pause", True) else None)
        self.smtc.next.connect(self.next_track)
        self.smtc.prev.connect(self.prev_track)
        self._presence_timer = QTimer(self)
        self._presence_timer.timeout.connect(self._presence_tick)
        self._presence_timer.start(1000)
        self.capture = AudioCapture()
        self.capture.start()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick_viz)
        self.timer.start(16)
        self._init_library()

        self.welcome = WelcomeScreen(self)
        self.welcome.setGeometry(self.rect())
        self.welcome.show()
        self.welcome.raise_()
        self._boot_done = False
        self._boot_waits = set()
        self._boot_started = time.monotonic()
        self._ready_timer = QTimer(self)
        self._ready_timer.setSingleShot(True)
        self._ready_timer.timeout.connect(self._finish_boot)
        self._ready_timer.start(8000)
        self._start_boot()
        QTimer.singleShot(900, self._try_boot_close)
        self._try_boot_close()

        # Nuevas funcionalidades
        self._sleep_remaining = 0
        self._sleep_timer_id = None
        self._crossfade_enabled = False
        self._crossfade_duration = 2.0
        self._crossfading = False
        self._next_track_queued = None

    # ---------------------------------------------------------------- utilidades internas
    def _ffmpeg_has_rubberband(self):
        try:
            out = subprocess.run(["ffmpeg", "-hide_banner", "-filters"], capture_output=True, text=True, timeout=8).stdout
            return "rubberband" in out
        except Exception:
            return False

    def _hook_mpv(self):
        @self.player.property_observer("time-pos")
        def _t(_name, value):
            if value is not None:
                self.time_changed.emit(float(value))

        @self.player.property_observer("duration")
        def _d(_name, value):
            self.duration_changed.emit(float(value or 0))

        @self.player.event_callback("end-file")
        def _e(event):
            from config import classify_end_reason
            self.track_ended.emit(classify_end_reason(event))

    def _mpv_set(self, name, value):
        try:
            setattr(self.player, name, value)
            return True
        except Exception as ex:
            self.np_note.setText(f"mpv: no se pudo cambiar {name}: {clean_error(ex)}")
            return False

    # ---------------------------------------------------------------- UI
    def _build_ui(self):
        self.setWindowTitle("VOLTONE.")
        self.resize(1300, 750)
        self.setMinimumSize(800, 500)
        root = QWidget()
        self.setCentralWidget(root)
        self.backdrop, self._fx_hub = make_backdrop(root, self)   # capa GPU (Qt Quick) si está disponible
        self.qml = self.backdrop is not None
        if not self.qml:
            self.backdrop = Backdrop(root)
            self._fx_hub = make_hub(self)
        self.backdrop.setGeometry(root.rect())
        self.backdrop.lower()
        outer = QHBoxLayout(root)
        outer.setContentsMargins(16, 16, 16, 16)
        outer.setSpacing(16)

        self._build_sidebar(outer)
        right = QWidget()
        rv = QVBoxLayout(right)
        rv.setContentsMargins(0, 0, 0, 0)
        rv.setSpacing(12)
        rv.addWidget(self._build_topbar())
        self.stack = AnimatedStack()
        self.stack.add_page(self._build_library_page())
        self.stack.add_page(self._build_now_page())
        self.stack.add_page(self._build_search_page())
        self.stack.add_page(self._build_playlists_page())
        self.stack.add_page(self._build_queue_page())
        self.stack.add_page(self._build_history_page())
        rv.addWidget(self.stack, 1)
        rv.addWidget(self._build_mini_bar())
        outer.addWidget(right, 1)
        self.controls = [self.lib_controls, self.np_controls]
        self._transport_plays = [self.top_play, self.cm_play, self.mb_play, self.lib_controls.b_play, self.np_controls.b_play]
        self._vol_btns = [self.vol_btn, self.top_vol]
        self._render_queue()

        # Opacidad de ventana aplicada al fondo del backdrop (sin QGraphicsOpacityEffect
        # para evitar conflictos de pintor con los overlays).
        self.set_window_opacity(theme.window_alpha)

    def set_window_opacity(self, value):
        """Aplica opacidad al fondo del backdrop (70-100)."""
        theme.window_alpha = value
        drop = getattr(self, "backdrop", None)
        if drop is not None:
            drop.set_window_opacity(value / 100.0)
        self._refresh_style()

    def _build_mini_bar(self):
        """Mini-reproductor inferior: sólo en modo compacto (sin barra lateral)."""
        from widgets import IconButton
        self.mini_bar = ClickableFrame()
        self.mini_bar.setObjectName("card")
        self.mini_bar.clicked.connect(lambda: self.go_page(self.PAGE_NOW))
        h = QHBoxLayout(self.mini_bar)
        h.setContentsMargins(12, 8, 12, 8)
        h.setSpacing(10)
        self.cmini_cover = QLabel()
        self.cmini_cover.setFixedSize(44, 44)
        self.cmini_cover.setPixmap(placeholder(44, 10))
        h.addWidget(self.cmini_cover)
        t = QVBoxLayout()
        t.setSpacing(0)
        self.cmini_title = ElidedLabel("Nada sonando")
        self.cmini_artist = ElidedLabel("")
        self.cmini_artist.setObjectName("sub")
        t.addStretch(1)
        t.addWidget(self.cmini_title)
        t.addWidget(self.cmini_artist)
        t.addStretch(1)
        h.addLayout(t, 1)
        self.cm_prev = IconButton("prev", 32)
        self.cm_play = IconButton("play", 40, filled=True)
        self.cm_next = IconButton("next", 32)
        self.cm_prev.clicked.connect(self.prev_track)
        self.cm_play.clicked.connect(self.toggle_pause)
        self.cm_next.clicked.connect(lambda: self.next_track())
        self.cm_full = self._pill("⤢", "Pantalla completa (F)", checkable=False, name="ghost")
        self.cm_full.setFixedWidth(46)
        self.cm_full.clicked.connect(self.toggle_focus)
        for b in (self.cm_prev, self.cm_play, self.cm_next, self.cm_full):
            h.addWidget(b)
        self.mini_bar.setVisible(False)
        return self.mini_bar

    def _build_topbar(self):
        self.topbar = QFrame()
        self.topbar.setObjectName("card")
        h = QHBoxLayout(self.topbar)
        h.setContentsMargins(12, 8, 12, 8)
        h.setSpacing(6)
        self.top_nav_btns = []
        self._top_nav_labels = [
            ("Biblioteca", "Biblio", "Ctrl+1"),
            ("Reproduciendo", "Ahora", "Ctrl+2"),
            ("Buscar", "Buscar", "Ctrl+3"),
            ("Playlists", "Listas", "Ctrl+4"),
            ("Cola", "Cola", "Ctrl+5"),
            ("Historial", "Hist.", "Ctrl+6"),
        ]
        for i, (text, _short, tip) in enumerate(self._top_nav_labels):
            b = self._pill(text, tip, name="nav")
            self.top_nav_btns.append(b)
            h.addWidget(b)
            b.clicked.connect(lambda _=False, idx=i: self.go_page(idx))
        h.addStretch(1)
        from widgets import IconButton
        self.top_play = IconButton("play", 40, filled=True)
        self.top_play.clicked.connect(self.toggle_pause)
        self.top_settings = self._pill("⚙", "Configuración (Ctrl+,)", checkable=False, name="ghost")
        self.top_settings.clicked.connect(self.open_settings)
        self.top_vol = VolumeButton()
        self.top_vol.set_value(self.volume_value)
        self.top_vol.clicked.connect(lambda: self.open_volume(self.top_vol))
        h.addWidget(self.top_play)
        h.addSpacing(14)
        h.addWidget(self.top_vol)
        h.addSpacing(14)
        h.addWidget(self.top_settings)
        self.topbar.setVisible(False)
        return self.topbar

    def _build_sidebar(self, outer):
        self.sidebar = QFrame()
        self.sidebar.setObjectName("card")
        self.sidebar.setFixedWidth(224)
        v = QVBoxLayout(self.sidebar)
        v.setContentsMargins(14, 20, 14, 16)
        v.setSpacing(6)
        self.logo = LogoWidget()
        v.addWidget(self.logo)
        v.addSpacing(14)

        self.nav_group = QButtonGroup(self)
        self.nav_btns = []
        for i, (text, tip) in enumerate((
            ("Biblioteca", "Ctrl+1"),
            ("Reproduciendo", "Ctrl+2"),
            ("Buscar", "Ctrl+3"),
            ("Playlists", "Ctrl+4"),
            ("Cola", "Ctrl+5"),
            ("Historial", "Ctrl+6"),
        )):
            b = self._pill(text, tip, name="nav")
            self.nav_group.addButton(b, i)
            self.nav_btns.append(b)
            v.addWidget(b)
            b.clicked.connect(lambda _=False, idx=i: self.go_page(idx))
        self.nav_btns[0].setChecked(True)
        v.addStretch(1)

        mini = ClickableFrame()
        mini.setCursor(Qt.CursorShape.PointingHandCursor)
        mini.clicked.connect(lambda: self.go_page(self.PAGE_NOW))
        mh = QHBoxLayout(mini)
        mh.setContentsMargins(0, 0, 0, 0)
        mh.setSpacing(10)
        self.mini_cover = QLabel()
        self.mini_cover.setFixedSize(52, 52)
        self.mini_cover.setPixmap(placeholder(52, 12))
        mh.addWidget(self.mini_cover)
        mt = QVBoxLayout()
        mt.setSpacing(2)
        self.mini_title = ElidedLabel("Nada sonando")
        self.mini_artist = ElidedLabel("")
        self.mini_artist.setObjectName("sub")
        mt.addStretch(1)
        mt.addWidget(self.mini_title)
        mt.addWidget(self.mini_artist)
        mt.addStretch(1)
        mh.addLayout(mt, 1)
        v.addWidget(mini)

        mc = QHBoxLayout()
        from widgets import IconButton
        self.mb_prev = IconButton("prev", 36)
        self.mb_play = IconButton("play", 44, filled=True)
        self.mb_next = IconButton("next", 36)
        self.mb_prev.clicked.connect(self.prev_track)
        self.mb_play.clicked.connect(self.toggle_pause)
        self.mb_next.clicked.connect(lambda: self.next_track())
        mc.addStretch(1)
        mc.addWidget(self.mb_prev)
        mc.addWidget(self.mb_play)
        mc.addWidget(self.mb_next)
        mc.addStretch(1)
        v.addLayout(mc)

        self.vol = QSlider(Qt.Orientation.Horizontal, self.sidebar)
        self.vol.setRange(0, 100)
        self.vol.setValue(self.volume_value)
        self.vol.hide()
        self.vol_label = QLabel(f"{self.volume_value}%", self.sidebar)
        self.vol_label.hide()
        self.vol.valueChanged.connect(self._volume_changed)
        self.vol_btn = self.vol_bars = VolumeButton()
        self.vol_btn.set_value(self.volume_value)
        self.vol_btn.clicked.connect(lambda: self.open_volume(self.vol_btn))
        v.addWidget(self.vol_btn)
        v.addSpacing(4)

        self.b_settings = self._pill("⚙  Ajustes", "Abrir configuración (Ctrl+,)", checkable=False, name="ghost")
        self.b_settings.clicked.connect(self.open_settings)
        v.addWidget(self.b_settings)
        outer.addWidget(self.sidebar)

    def _build_library_page(self):
        page = QWidget()
        lay = QHBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(16)
        left = self.cover_card = QFrame()
        left.setObjectName("card")
        left.setFixedWidth(COVER + 40)
        lv = QVBoxLayout(left)
        lv.setContentsMargins(20, 20, 20, 18)
        lv.setSpacing(8)
        self.cover = CoverWidget(COVER)
        lv.addWidget(self.cover)
        lv.addSpacing(6)
        self.artist_label = QLabel("")
        self.artist_label.setObjectName("artist")
        self.title_label = QLabel("Cargando…")
        self.title_label.setObjectName("title")
        self.title_label.setWordWrap(True)
        self.title_label.setMaximumHeight(60)
        self.state_label = QLabel("")
        self.state_label.setObjectName("sub")
        lv.addWidget(self.artist_label)
        lv.addWidget(self.title_label)
        lv.addWidget(self.state_label)
        lv.addStretch(1)
        self.lib_controls = PlayControls()
        lv.addWidget(self.lib_controls)

        p1, p2 = QHBoxLayout(), QHBoxLayout()
        self.b_shuf = self._pill("Aleatorio", "Orden aleatorio (F4)")
        self.b_rep = self._pill("Repetir", "Repetir: no / toda la lista / una canción (F5)")
        self.b_mute = self._pill("Silencio", "Silenciar (F8)")
        self.b_refresh = self._pill("Actualizar", "Volver a leer esta playlist de YouTube", checkable=False)
        self.b_shuf.setChecked(self.shuffle)
        self.b_rep.setText(["Repetir", "Repetir todo", "Repetir 1"][self.repeat])
        self.b_rep.setChecked(self.repeat != 0)
        self.b_shuf.clicked.connect(self.toggle_shuffle)
        self.b_rep.clicked.connect(self.cycle_repeat)
        self.b_mute.clicked.connect(self.toggle_mute)
        self.b_refresh.clicked.connect(self.refresh_view_playlist)
        p1.addWidget(self.b_shuf)
        p1.addWidget(self.b_rep)
        p2.addWidget(self.b_mute)
        p2.addWidget(self.b_refresh)
        lv.addLayout(p1)
        lv.addLayout(p2)
        lay.addWidget(left)

        right = QVBoxLayout()
        right.setSpacing(16)
        vcard = self.lib_viz_card = QFrame()
        vcard.setObjectName("card")
        vl2 = QVBoxLayout(vcard)
        vl2.setContentsMargins(20, 16, 20, 16)
        self.viz = Visualizer()
        vl2.addWidget(self.viz)
        right.addWidget(vcard)

        lcard = QFrame()
        lcard.setObjectName("card")
        ll = QVBoxLayout(lcard)
        ll.setContentsMargins(10, 14, 10, 10)
        ll.setSpacing(8)
        head = QHBoxLayout()
        head.setContentsMargins(10, 0, 6, 0)
        ht = QVBoxLayout()
        ht.setSpacing(0)
        self.lib_title = ElidedLabel("")
        self.lib_title.setObjectName("h2")
        self.lib_count = QLabel("")
        self.lib_count.setObjectName("muted")
        ht.addWidget(self.lib_title)
        ht.addWidget(self.lib_count)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Filtrar lista…  (/)")
        self.search.setFixedWidth(200)
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.apply_filter)
        self.b_add_track = self._pill("＋ Añadir canción", "Añadir una canción a esta playlist (Ctrl+N)", checkable=False)
        self.b_add_track.clicked.connect(lambda: self.add_track_from_link())
        head.addLayout(ht, 1)
        head.addWidget(self.b_add_track)
        head.addWidget(self.search)
        ll.addLayout(head)
        self.listw = QListWidget()
        self.delegate = TrackDelegate(self.listw)
        self.listw.setItemDelegate(self.delegate)
        self.listw.setMouseTracking(True)
        self.listw.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.listw.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.listw.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.listw.customContextMenuRequested.connect(self._show_context_menu)
        self.listw.itemActivated.connect(lambda it: self.play_from_list(self.listw.row(it)))
        self.listw.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.listw.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.listw.model().rowsMoved.connect(lambda *a: self._on_library_reordered())
        ll.addWidget(self.listw, 1)
        hint = QLabel("F1 pausa · F2/F3 cambiar · F4 aleatorio · F5 repetir · Q encolar\n"
                      "Ctrl+N añadir canción · Ctrl+Z deshacer · clic derecho: editar playlist")
        hint.setObjectName("muted")
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hint.setWordWrap(True)
        ll.addWidget(hint)
        right.addWidget(lcard, 1)
        lay.addLayout(right, 1)
        self._wire_controls(self.lib_controls)
        return page

    def _build_now_page(self):
        page = QWidget()
        lay = QHBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(16)

        left_panel = QWidget()
        left_lay = QVBoxLayout(left_panel)
        left_lay.setContentsMargins(0, 0, 0, 0)
        left_lay.setSpacing(16)

        top = QFrame()
        top.setObjectName("card")
        th = QHBoxLayout(top)
        th.setContentsMargins(20, 20, 24, 20)
        th.setSpacing(24)
        self.cover2 = CoverWidget(COVER)
        th.addWidget(self.cover2)
        info = QVBoxLayout()
        info.setSpacing(6)
        self.np_artist = QLabel("")
        self.np_artist.setObjectName("artist")
        self.np_title = QLabel("Nada sonando")
        self.np_title.setObjectName("h1")
        self.np_title.setWordWrap(True)
        self.np_title.setMaximumHeight(72)
        self.np_state = QLabel("")
        self.np_state.setObjectName("sub")
        info.addStretch(1)
        info.addWidget(self.np_artist)
        info.addWidget(self.np_title)
        info.addWidget(self.np_state)
        info.addSpacing(6)
        self.viz2 = Visualizer(min_height=100)
        info.addWidget(self.viz2)
        info.addSpacing(6)
        self.np_controls = PlayControls(big=True)
        info.addWidget(self.np_controls)
        self.b_focus = self._pill("Pantalla completa", "Pantalla completa (F)", checkable=False)
        self.b_focus.clicked.connect(self.toggle_focus)
        info.addWidget(self.b_focus, 0, Qt.AlignmentFlag.AlignLeft)
        info.addStretch(1)
        th.addLayout(info, 1)
        left_lay.addWidget(top, 1)
        self._wire_controls(self.np_controls)

        row = QHBoxLayout()
        row.setSpacing(16)
        tone = self.tone_card = QFrame()
        tone.setObjectName("card")
        tv = QVBoxLayout(tone)
        tv.setContentsMargins(16, 12, 16, 12)
        tv.setSpacing(4)
        cap_lbl = QLabel("TONO")
        cap_lbl.setObjectName("cap")
        tv.addWidget(cap_lbl)
        tv.addStretch(1)
        tr = QHBoxLayout()
        self.tone_minus = self._pill("−", "Bajar un semitono", checkable=False, name="round")
        self.tone_plus = self._pill("+", "Subir un semitono", checkable=False, name="round")
        self.tone_label = QLabel("0")
        self.tone_label.setObjectName("big")
        self.tone_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.tone_label.setMinimumWidth(74)
        tr.addStretch(1)
        tr.addWidget(self.tone_minus)
        tr.addSpacing(10)
        tr.addWidget(self.tone_label)
        tr.addSpacing(10)
        tr.addWidget(self.tone_plus)
        tr.addStretch(1)
        self.tone_minus.clicked.connect(lambda: self.set_semitones(self.semitones - 1))
        self.tone_plus.clicked.connect(lambda: self.set_semitones(self.semitones + 1))
        tv.addLayout(tr)
        tsub = QLabel("semitonos")
        tsub.setObjectName("muted")
        tsub.setAlignment(Qt.AlignmentFlag.AlignCenter)
        tv.addWidget(tsub)
        tv.addStretch(1)
        self.tone_reset = self._pill("Restablecer", "Volver al tono original", checkable=False)
        self.tone_reset.clicked.connect(lambda: self.set_semitones(0))
        tv.addWidget(self.tone_reset)
        row.addWidget(tone, 1)

        spd = self.spd_card = QFrame()
        spd.setObjectName("card")
        sv = QVBoxLayout(spd)
        sv.setContentsMargins(16, 12, 16, 12)
        sv.setSpacing(4)
        cap_lbl2 = QLabel("VELOCIDAD")
        cap_lbl2.setObjectName("cap")
        sv.addWidget(cap_lbl2)
        self.speed_label = QLabel("1.00×")
        self.speed_label.setObjectName("big")
        self.speed_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sv.addWidget(self.speed_label)
        ssub = QLabel("de la original")
        ssub.setObjectName("muted")
        ssub.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sv.addWidget(ssub)
        self.speed_slider = AccentSlider()
        self.speed_slider.setRange(50, 200)
        self.speed_slider.setSingleStep(5)
        self.speed_slider.setPageStep(10)
        self.speed_slider.setValue(100)
        self.speed_slider.valueChanged.connect(lambda v: self.set_speed(v / 100))
        sv.addWidget(self.speed_slider)
        sv.addSpacing(4)
        sr = QHBoxLayout()
        for val in (0.75, 1.0, 1.25):
            b = self._pill(f"{val:g}×", f"Velocidad {val:g}×", checkable=False)
            b.clicked.connect(lambda _=False, val=val: self.set_speed(val))
            sr.addWidget(b)
        sv.addLayout(sr)
        self.b_pitchfix = self._pill("Conservar tono", "Al cambiar la velocidad, mantener el tono")
        self.b_pitchfix.setChecked(True)
        self.b_pitchfix.clicked.connect(self.toggle_pitch_correction)
        sv.addWidget(self.b_pitchfix)
        row.addWidget(spd, 1)

        loop = self.loop_card = QFrame()
        loop.setObjectName("card")
        lv = QVBoxLayout(loop)
        lv.setContentsMargins(16, 12, 16, 12)
        lv.setSpacing(4)
        cap_lbl3 = QLabel("BUCLE A–B")
        cap_lbl3.setObjectName("cap")
        lv.addWidget(cap_lbl3)
        self.loop_label = QLabel("—")
        self.loop_label.setObjectName("big")
        self.loop_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lv.addWidget(self.loop_label)
        self.loop_sub = QLabel("marcá un tramo")
        self.loop_sub.setObjectName("muted")
        self.loop_sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lv.addWidget(self.loop_sub)
        lv.addStretch(1)
        self.b_la = self._pill("Marcar A", "Inicio del bucle", checkable=False)
        self.b_lb = self._pill("Marcar B", "Fin del bucle", checkable=False)
        self.b_lc = self._pill("Borrar bucle", "Quitar el bucle", checkable=False)
        self.b_la.clicked.connect(self.mark_a)
        self.b_lb.clicked.connect(self.mark_b)
        self.b_lc.clicked.connect(self.clear_loop)
        lr = QHBoxLayout()
        lr.addWidget(self.b_la)
        lr.addWidget(self.b_lb)
        lv.addLayout(lr)
        lv.addWidget(self.b_lc)
        row.addWidget(loop, 1)
        left_lay.addLayout(row)

        foot = QHBoxLayout()
        foot.setContentsMargins(6, 0, 6, 0)
        self.b_keep = self._pill("Mantener ajustes al cambiar de canción", "Si está apagado, se reinician en cada canción")
        self.b_keep.clicked.connect(lambda: setattr(self, "keep_settings", self.b_keep.isChecked()))
        self.np_note = QLabel("[ ] tono · , . velocidad · A / B bucle")
        self.np_note.setObjectName("muted")
        foot.addWidget(self.b_keep)
        foot.addStretch(1)
        foot.addWidget(self.np_note)
        left_lay.addLayout(foot)

        self.lyrics_list = LyricsView()
        self.lyrics_list.setObjectName("lyrics")
        self.lyrics_list.setWordWrap(True)
        self.lyrics_list.itemClicked.connect(self._on_lyric_click)

        self.lyrics_warn = WarnGlitch()
        self.right_panel = QStackedWidget()
        self.right_panel.addWidget(self.lyrics_warn)
        self.right_panel.addWidget(self.lyrics_list)

        lay.addWidget(left_panel, 6)
        lay.addWidget(self.right_panel, 4)

        self.update_tone_ui()
        self.update_speed_ui()
        self.update_loop_ui()
        return page

    def _build_search_page(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(16)

        lcard = QFrame()
        lcard.setObjectName("card")
        ll = QVBoxLayout(lcard)
        ll.setContentsMargins(10, 14, 10, 10)
        ll.setSpacing(8)

        head = QHBoxLayout()
        head.setContentsMargins(10, 0, 6, 0)
        self.search_input_yt = QLineEdit()
        self.search_input_yt.setPlaceholderText("Ej: System of a Down Chop Suey…")
        self.search_input_yt.setClearButtonEnabled(True)
        self.search_input_yt.returnPressed.connect(self.do_youtube_search)
        self.search_input_yt.textChanged.connect(self._on_search_text)

        self.b_do_search = self._pill("Buscar en YouTube", "Buscar canciones", checkable=False, name="solid")
        self.b_do_search.clicked.connect(self.do_youtube_search)

        head.addWidget(self.search_input_yt, 1)
        head.addWidget(self.b_do_search)
        ll.addLayout(head)

        self.search_status = QLabel("Escribe una canción o artista y presiona Buscar.")
        self.search_status.setObjectName("sub")
        self.search_status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.search_status.setWordWrap(True)
        ll.addWidget(self.search_status)

        self.search_list = QListWidget()
        self.search_delegate = TrackDelegate(self.search_list)
        self.search_list.setItemDelegate(self.search_delegate)
        self.search_list.setMouseTracking(True)
        self.search_list.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.search_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.search_list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.search_list.customContextMenuRequested.connect(lambda pos: self._show_context_menu(pos, is_search=True))
        self.search_list.itemActivated.connect(lambda it: self.play_search_result(self.search_list.row(it)))
        ll.addWidget(self.search_list, 1)

        lay.addWidget(lcard, 1)
        return page

    def _build_playlists_page(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(16)
        add = QFrame()
        add.setObjectName("card")
        av = QVBoxLayout(add)
        av.setContentsMargins(24, 20, 24, 20)
        av.setSpacing(10)
        h = QLabel("Agregar playlist")
        h.setObjectName("h1")
        av.addWidget(h)
        sub = QLabel("Pegá un enlace de YouTube o de Spotify, o importá un CSV (botón «CSV…»), que no tiene límite de canciones.")
        sub.setObjectName("sub")
        av.addWidget(sub)
        ar = QHBoxLayout()
        ar.setSpacing(10)
        self.link_edit = QLineEdit()
        self.link_edit.setPlaceholderText("https://www.youtube.com/playlist?list=...  ·  https://open.spotify.com/playlist/...")
        self.link_edit.returnPressed.connect(self.add_playlist_from_input)
        self.b_add = self._pill("Agregar playlist", "Leer el enlace y crear la playlist", checkable=False, name="solid")
        self.b_add.clicked.connect(self.add_playlist_from_input)
        ar.addWidget(self.link_edit, 1)
        ar.addWidget(self.b_add)
        self.b_csv = self._pill("CSV…", "Importar un archivo CSV (p. ej. exportado con Exportify)", checkable=False)
        self.b_csv.clicked.connect(self.import_csv_dialog)
        self.b_new_pl = self._pill("Nueva playlist", "Crear una playlist vacía que solo vive en esta app", checkable=False)
        self.b_new_pl.clicked.connect(self.new_playlist_dialog)
        ar.addWidget(self.b_csv)
        ar.addWidget(self.b_new_pl)
        av.addLayout(ar)
        self.pl_status = QLabel("")
        self.pl_status.setObjectName("sub")
        av.addWidget(self.pl_status)
        lay.addWidget(add)

        lc = QFrame()
        lc.setObjectName("card")
        lv = QVBoxLayout(lc)
        lv.setContentsMargins(10, 12, 10, 12)
        self.pl_list = QListWidget()
        self.pl_delegate = PlaylistDelegate(self.pl_list)
        self.pl_list.setItemDelegate(self.pl_delegate)
        self.pl_list.setMouseTracking(True)
        self.pl_list.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.pl_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.pl_list.itemActivated.connect(
            lambda it: self.open_playlist(it.data(Qt.ItemDataRole.UserRole)))
        lv.addWidget(self.pl_list, 1)
        br = QHBoxLayout()
        br.setContentsMargins(8, 0, 8, 0)
        self.b_open = self._pill("Abrir", "Ver las canciones de la playlist elegida", checkable=False)
        self.b_pl_rename = self._pill("Renombrar", "Cambiar el nombre de la playlist elegida", checkable=False)
        self.b_pl_refresh = self._pill("Actualizar", "Volver a leerla desde su fuente", checkable=False)
        self.b_pl_del = self._pill("Eliminar", "Quitar de la lista", checkable=False)
        self.b_open.clicked.connect(lambda: self.open_playlist(self._selected_pid()))
        self.b_pl_rename.clicked.connect(self.rename_selected_playlist)
        self.b_pl_refresh.clicked.connect(self.refresh_selected_playlist)
        self.b_pl_del.clicked.connect(self.delete_selected_playlist)
        br.addWidget(self.b_open)
        br.addWidget(self.b_pl_rename)
        br.addWidget(self.b_pl_refresh)
        br.addStretch(1)
        br.addWidget(self.b_pl_del)
        lv.addLayout(br)
        lay.addWidget(lc, 1)
        return page

    def _build_queue_page(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(16)
        lcard = QFrame()
        lcard.setObjectName("card")
        ll = QVBoxLayout(lcard)
        ll.setContentsMargins(10, 14, 10, 12)
        ll.setSpacing(8)
        head = QHBoxLayout()
        head.setContentsMargins(10, 0, 6, 0)
        ht = QVBoxLayout()
        ht.setSpacing(0)
        t = QLabel("Cola de reproducción")
        t.setObjectName("h2")
        self.queue_sub = ElidedLabel("")
        self.queue_sub.setObjectName("muted")
        ht.addWidget(t)
        ht.addWidget(self.queue_sub)
        self.b_q_clear = self._pill("Vaciar cola", "Quitar todas las canciones de la cola", checkable=False)
        self.b_q_clear.clicked.connect(self.clear_queue)
        head.addLayout(ht, 1)
        head.addWidget(self.b_q_clear)
        ll.addLayout(head)

        self.queue_list = QListWidget()
        self.queue_delegate = TrackDelegate(self.queue_list)
        self.queue_list.setItemDelegate(self.queue_delegate)
        self.queue_list.setMouseTracking(True)
        self.queue_list.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.queue_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.queue_list.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.queue_list.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.queue_list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.queue_list.customContextMenuRequested.connect(self._queue_context_menu)
        self.queue_list.itemActivated.connect(lambda it: self.play_queue_row(self.queue_list.row(it)))
        self.queue_list.currentRowChanged.connect(lambda _r: self._queue_buttons())
        self.queue_list.model().rowsMoved.connect(lambda *a: self._queue_reordered())
        ll.addWidget(self.queue_list, 1)

        self.queue_empty = QLabel("La cola está vacía.\nEn Biblioteca o Buscar, pulsa Q sobre una canción\n(o clic derecho) para encolarla.")
        self.queue_empty.setObjectName("sub")
        self.queue_empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.queue_empty.setWordWrap(True)
        ll.addWidget(self.queue_empty, 1)

        br = QHBoxLayout()
        br.setContentsMargins(8, 0, 8, 0)
        self.b_q_play = self._pill("Reproducir ahora", "Saltar a la canción elegida (Enter)", checkable=False, name="solid")
        self.b_q_up = self._pill("Subir", "Mover arriba (Alt+↑)", checkable=False)
        self.b_q_down = self._pill("Bajar", "Mover abajo (Alt+↓)", checkable=False)
        self.b_q_del = self._pill("Quitar", "Quitar de la cola (Supr)", checkable=False)
        self.b_q_play.clicked.connect(lambda: self.play_queue_row(self.queue_list.currentRow()))
        self.b_q_up.clicked.connect(lambda: self.move_queue(-1))
        self.b_q_down.clicked.connect(lambda: self.move_queue(1))
        self.b_q_del.clicked.connect(self.remove_selected_queue)
        br.addWidget(self.b_q_play)
        br.addWidget(self.b_q_up)
        br.addWidget(self.b_q_down)
        br.addStretch(1)
        br.addWidget(self.b_q_del)
        ll.addLayout(br)
        hint = QLabel("Enter reproducir · Supr quitar · Alt+↑/↓ mover · arrastra para reordenar")
        hint.setObjectName("muted")
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ll.addWidget(hint)
        lay.addWidget(lcard, 1)
        return page

    def _build_history_page(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(16)

        lcard = QFrame()
        lcard.setObjectName("card")
        ll = QVBoxLayout(lcard)
        ll.setContentsMargins(10, 14, 10, 12)
        ll.setSpacing(8)
        head = QHBoxLayout()
        head.setContentsMargins(10, 0, 6, 0)
        ht = QVBoxLayout()
        ht.setSpacing(0)
        t = QLabel("Historial")
        t.setObjectName("h2")
        self.hist_sub = ElidedLabel("")
        self.hist_sub.setObjectName("muted")
        ht.addWidget(t)
        ht.addWidget(self.hist_sub)
        self.b_hist_clear = self._pill("Vaciar historial", "Quitar todo el historial de reproducción", checkable=False)
        self.b_hist_clear.clicked.connect(self.clear_history)
        head.addLayout(ht, 1)
        head.addWidget(self.b_hist_clear)
        ll.addLayout(head)

        self.hist_list = QListWidget()
        self.hist_delegate = TrackDelegate(self.hist_list)
        self.hist_list.setItemDelegate(self.hist_delegate)
        self.hist_list.setMouseTracking(True)
        self.hist_list.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.hist_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.hist_list.itemActivated.connect(lambda it: self.play_history_row(self.hist_list.row(it)))
        ll.addWidget(self.hist_list, 1)

        self.hist_empty = QLabel("Aún no has reproducido ninguna canción.\nEl historial se llenará automáticamente.")
        self.hist_empty.setObjectName("sub")
        self.hist_empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.hist_empty.setWordWrap(True)
        ll.addWidget(self.hist_empty, 1)

        br = QHBoxLayout()
        br.setContentsMargins(8, 0, 8, 0)
        self.b_hist_play = self._pill("Reproducir ahora", "Saltar a la canción elegida", checkable=False, name="solid")
        self.b_hist_del = self._pill("Quitar", "Quitar del historial (Supr)", checkable=False)
        self.b_hist_play.clicked.connect(lambda: self.play_history_row(self.hist_list.currentRow()))
        self.b_hist_del.clicked.connect(self.remove_selected_history)
        br.addWidget(self.b_hist_play)
        br.addWidget(self.b_hist_del)
        br.addStretch(1)
        ll.addLayout(br)
        lay.addWidget(lcard, 1)
        return page

    # ---------------------------------------------------------------- atajos y eventos
    def _attach_flames(self):
        """Capa de llamas y luz por encima de todo el contenido (transparente al ratón)."""
        root = self.centralWidget()
        self.flames = self.backdrop.make_flames(root) if self.qml else FlameLayer(root, self.backdrop)
        self._place_flames()
        self.flames.show()

    def _place_flames(self):
        fl, root = getattr(self, "flames", None), self.centralWidget()
        if fl is None or root is None:
            return
        fl.setGeometry(root.rect())
        fo = getattr(self, "focus_overlay", None)
        if fo is not None and fo.isVisible():
            fo.setGeometry(root.rect())
        fl.raise_()
        # los paneles modales y la bienvenida siguen estando por encima
        for name in ("settings_overlay", "volume_overlay", "welcome"):
            o = getattr(self, name, None)
            if o is not None and o.isVisible():
                o.raise_()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        auto = self.width() < 1000 or self.height() < 620
        if self.compact_mode == "on":
            on = True
        elif self.compact_mode == "off":
            on = False
        else:
            on = auto
        self.set_compact(on)
        root = self.centralWidget()
        if root is not None:
            if getattr(self, "backdrop", None):
                self.backdrop.setGeometry(root.rect())
                self.backdrop.lower()
                self._place_flames()
            if getattr(self, "settings_overlay", None) and self.settings_overlay.isVisible():
                self.settings_overlay.setGeometry(root.rect())
            if getattr(self, "volume_overlay", None) and self.volume_overlay.isVisible():
                self.volume_overlay.setGeometry(root.rect())
            if getattr(self, "welcome", None) and not self._boot_done:
                self.welcome.setGeometry(root.rect())

    def _sync_top_nav_labels(self):
        labels = getattr(self, "_top_nav_labels", None)
        buttons = getattr(self, "top_nav_btns", None)
        if not labels or not buttons:
            return
        n = len(getattr(self, "user_queue", []))
        for i, (full, short, tip) in enumerate(labels):
            if i >= len(buttons):
                break
            text = short if self.compact else full
            if i == 4:
                text = f"Cola ({n})" if n else "Cola"
            buttons[i].setText(text)
            buttons[i].setToolTip(f"{full} · {tip}")

    def set_compact(self, on):
        if on == self.compact:
            return
        self.compact = on
        theme.compact = on
        self._sync_top_nav_labels()
        sidebar = getattr(self, "sidebar", None)
        topbar = getattr(self, "topbar", None)
        if sidebar is not None:
            sidebar.setVisible(not on)
        if topbar is not None:
            topbar.setVisible(on)
        mb = getattr(self, "mini_bar", None)
        if mb is not None:
            mb.setVisible(on)
        for name in ("right_panel", "cover_card", "lib_viz_card",
                     "tone_card", "spd_card", "loop_card", "viz2", "b_keep", "np_note"):
            w = getattr(self, name, None)
            if w is not None:
                w.setVisible(not on)
        self._last_levels = None

    def _wire_controls(self, c):
        c.prev.connect(self.prev_track)
        c.toggle.connect(self.toggle_pause)
        c.next.connect(lambda: self.next_track())
        c.seek.connect(lambda t: self.player.seek(t, "absolute"))

    def _build_shortcuts(self):
        keys = {
            "F1": self.toggle_pause,
            "F2": lambda: self.next_track(),
            "F3": self.prev_track,
            "F4": self.toggle_shuffle,
            "F5": self.cycle_repeat,
            "F6": lambda: self.vol.setValue(self.vol.value() - 5),
            "F7": lambda: self.vol.setValue(self.vol.value() + 5),
            "F8": self.toggle_mute,
            "F9": self.close,
            "C": self.toggle_color,
            "Ctrl+1": lambda: self.go_page(0),
            "Ctrl+2": lambda: self.go_page(1),
            "Ctrl+3": lambda: self.go_page(2),
            "Ctrl+4": lambda: self.go_page(3),
            "Ctrl+5": lambda: self.go_page(4),
            "Ctrl+6": lambda: self.go_page(5),
            "Delete": self._delete_key,
            "Alt+Up": lambda: self.move_queue(-1),
            "Alt+Down": lambda: self.move_queue(1),
            "Ctrl+F": self.focus_search,
            "/": self.focus_search,
            "Ctrl+N": self.add_track_from_link,
            "Ctrl+Z": self.undo_last,
            "Ctrl+,": self.open_settings,
            "Escape": self._escape,
            "[": lambda: self.set_semitones(self.semitones - 1),
            "]": lambda: self.set_semitones(self.semitones + 1),
            ",": lambda: self.set_speed(self.speed - 0.05),
            ".": lambda: self.set_speed(self.speed + 0.05),
            "A": self.mark_a,
            "B": self.mark_b,
            "X": self.clear_loop,
            "Q": self.enqueue_selected,
            "V": self.open_volume,
            "F": self.toggle_focus,
            "F12": self.toggle_diag,
            "F10": lambda: self._toggle_layer("flames"),
            "F11": lambda: self._toggle_layer("backdrop"),
        }
        self._shortcuts = []
        for k, fn in keys.items():
            sc = QShortcut(QKeySequence(k), self)
            sc.activated.connect(fn)
            self._shortcuts.append(sc)

        for seq, fn in [(Qt.Key_MediaPlay, self.toggle_pause),
                        (Qt.Key_MediaNext, lambda: self.next_track()),
                        (Qt.Key_MediaPrevious, self.prev_track)]:
            sc = QShortcut(QKeySequence(seq), self)
            sc.activated.connect(fn)
            self._shortcuts.append(sc)

        for le in (self.search, self.search_input_yt, self.link_edit):
            le.installEventFilter(self)

    def _start_media_keys(self):
        try:
            from config import make_media_grabber
            self._media = make_media_grabber()
            self._media.pressed.connect(self._on_media_action)
            self._media.start()
        except Exception:
            self._media = None

    def _on_media_action(self, action):
        if action == "next":
            self.next_track()
        elif action == "prev":
            self.prev_track()
        elif action == "play":
            self.toggle_pause()
        elif action == "mute":
            self.toggle_mute()
        elif action == "vup":
            self.vol.setValue(min(100, self.vol.value() + 5))
        elif action == "vdown":
            self.vol.setValue(max(0, self.vol.value() - 5))

    def eventFilter(self, obj, event):
        if event.type() == QEvent.ShortcutOverride:
            from PySide6.QtWidgets import QLineEdit
            if isinstance(obj, QLineEdit):
                if not (event.modifiers() & (Qt.ControlModifier | Qt.AltModifier | Qt.MetaModifier)):
                    text = event.text()
                    if text and text.isprintable():
                        event.accept()
                        return True
        return super().eventFilter(obj, event)

    # ---------------------------------------------------------------- context menus biblioteca
    def _menu_style(self, menu):
        menu.setStyleSheet(f"QMenu {{ background: {SURFACE}; color: {TEXT}; font-size: 14px; padding: 5px; }} QMenu::item:selected {{ background: {BORDER}; }}")
        return menu

    def _add_playlist_actions(self, menu, entries):
        """Submenú «Añadir a playlist» con todas las playlists reales."""
        sub = menu.addMenu("Añadir a playlist")
        for pid, pl in self.playlists.items():
            if pid in ("search_temp", "rec_temp"):
                continue
            act = sub.addAction(pl.get("title") or pid)
            act.triggered.connect(lambda _=False, pid=pid: self.add_entries_to_playlist(pid, entries))
        sub.addSeparator()
        act = sub.addAction("Nueva playlist…")
        act.triggered.connect(lambda _=False: self._prompt_new_playlist(entries))
        return sub

    def _show_context_menu(self, pos, is_search=False):
        current_list = self.search_list if is_search else self.listw
        it = current_list.itemAt(pos)
        if not it:
            return
        row = current_list.row(it)
        pid = (self._displayed_search_pid() or "search_temp") if is_search else self.view_pid
        pl = self.playlists.get(pid)
        if not pl or not (0 <= row < len(pl["entries"])):
            return
        entry = pl["entries"][row]
        menu = self._menu_style(QMenu(self))
        a_next = menu.addAction("Reproducir a continuación")
        a_end = menu.addAction("Añadir al final de la cola")
        menu.addSeparator()
        self._add_playlist_actions(menu, [entry])
        a_up = a_down = a_del = None
        if not is_search:
            menu.addSeparator()
            a_up = menu.addAction("Mover arriba")
            a_down = menu.addAction("Mover abajo")
            a_del = menu.addAction("Quitar de esta playlist")
        chosen = menu.exec_(current_list.mapToGlobal(pos))
        if chosen == a_next:
            self.enqueue_track(row, is_search, front=True)
        elif chosen == a_end:
            self.enqueue_track(row, is_search)
        elif chosen == a_del:
            self.remove_entry_from_playlist(pid, row)
        elif chosen == a_up:
            self.move_playlist_entry(pid, row, -1)
        elif chosen == a_down:
            self.move_playlist_entry(pid, row, 1)

    def enqueue_selected(self):
        if self.stack.cur == self.PAGE_LIBRARY:
            r = self.listw.currentRow()
            if r >= 0:
                self.enqueue_track(r, is_search=False)
        elif self.stack.cur == self.PAGE_SEARCH:
            r = self.search_list.currentRow()
            if r >= 0:
                self.enqueue_track(r, is_search=True)

    def enqueue_track(self, row, is_search=False, front=False):
        if is_search:
            pid_target = self._displayed_search_pid() or "search_temp"
        else:
            pid_target = self.view_pid
        pl = self.playlists.get(pid_target)
        if not pl or not (0 <= row < len(pl["entries"])):
            return
        e = pl["entries"][row]
        self.queue_add(e, front)
        notify_desktop("Canción Encolada", e["title"], thumb_path(e["id"]), theme.notifications)
        self._set_state(f"Encolada: {e['title']}")

    def _persist_saved(self):
        try:
            CACHE_DIR.mkdir(parents=True, exist_ok=True)
            LIBRARY_FILE.write_text(json.dumps(self._saved))
        except Exception:
            pass

    # ---------------------------------------------------------------- historial
    def _history(self):
        return list(self._saved.get("history", []))

    def _add_history(self, e):
        hist = self._history()
        hist = [h for h in hist if h.get("id") != e["id"]]
        hist.insert(0, {
            "id": e["id"],
            "title": e.get("title", ""),
            "channel": e.get("channel", ""),
            "duration": entry_duration(e),
            "played_at": time.time(),
        })
        hist = hist[:100]
        self._saved["history"] = hist
        self._persist_saved()

    def _render_history(self):
        ql = getattr(self, "hist_list", None)
        if ql is None:
            return
        ql.blockSignals(True)
        ql.clear()
        for h in self._history():
            artist, song = compute_meta([{"title": h.get("title", ""), "channel": h.get("channel", "")}])[0]
            it = QListWidgetItem(song)
            it.setData(Qt.ItemDataRole.UserRole, artist)
            it.setData(Qt.ItemDataRole.UserRole + 1, h["id"])
            it.setData(Qt.ItemDataRole.UserRole + 2, h)
            self._request_thumb(h["id"])
            if h["id"] in self.small:
                it.setData(Qt.ItemDataRole.DecorationRole, self.small[h["id"]])
            ql.addItem(it)
        ql.blockSignals(False)
        n = len(self._history())
        self.hist_sub.setText(f"{n} canción" if n == 1 else f"{n} canciones" if n else "Sin historial")
        ql.setVisible(n > 0)
        self.hist_empty.setVisible(n == 0)
        self.b_hist_play.setEnabled(n > 0)
        self.b_hist_clear.setEnabled(n > 0)

    def _hist_context_menu(self, pos):
        it = self.hist_list.itemAt(pos)
        if not it:
            return
        row = self.hist_list.row(it)
        self.hist_list.setCurrentRow(row)
        menu = QMenu(self)
        menu.setStyleSheet(f"QMenu {{ background: {SURFACE}; color: {TEXT}; font-size: 14px; padding: 5px; }} QMenu::item:selected {{ background: {BORDER}; }}")
        a_play = menu.addAction("Reproducir ahora")
        a_del = menu.addAction("Quitar del historial")
        h = it.data(Qt.ItemDataRole.UserRole + 2) or {}
        if h.get("id"):
            menu.addSeparator()
            self._add_playlist_actions(menu, [self._normalize_entry(h)])
        chosen = menu.exec_(self.hist_list.mapToGlobal(pos))
        if chosen == a_play:
            self.play_history_row(row)
        elif chosen == a_del:
            self.remove_selected_history()

    def play_history_row(self, row):
        if not (0 <= row < self.hist_list.count()):
            return
        h = self.hist_list.item(row).data(Qt.ItemDataRole.UserRole + 2)
        vid = h["id"]
        e = self._find_entry_by_id(vid)
        if not e:
            e = {"id": vid, "title": h.get("title", ""), "channel": h.get("channel", ""), "duration": h.get("duration", 0)}
        if self.q_pid != self.view_pid:
            self.set_queue(self.view_pid)
        self.entries.append(e)
        self.meta = compute_meta(self.entries)
        new = len(self.entries) - 1
        self.order.insert(self.pos + 1, new)
        self.play_entry(new)

    def remove_selected_history(self):
        r = self.hist_list.currentRow()
        if not (0 <= r < self.hist_list.count()):
            return
        vid = self.hist_list.item(r).data(Qt.ItemDataRole.UserRole + 1)
        self._push_undo("quitar una canción del historial",
                        {"kind": "history", "history": self._history()})
        hist = [h for h in self._history() if h.get("id") != vid]
        self._saved["history"] = hist
        self._persist_saved()
        self._render_history()
        self._set_state("Quitada del historial · Ctrl+Z para deshacer")

    def clear_history(self):
        hist = self._history()
        if not hist:
            return
        if not ConfirmDialog.ask(
            self, "Vaciar historial",
            f"Se quitarán {len(hist)} canciones del historial de reproducción.",
            "Vaciar",
        ):
            return
        self._push_undo("vaciar el historial", {"kind": "history", "history": hist})
        self._saved["history"] = []
        self._persist_saved()
        self._render_history()
        self._set_state("Historial vaciado · Ctrl+Z para deshacer")

    # ---------------------------------------------------------------- ecualizador
    def _apply_eq(self):
        eq = self._saved.get("equalizer", {"bass": 0, "mid": 0, "treble": 0})
        bass = eq.get("bass", 0)
        mid = eq.get("mid", 0)
        treble = eq.get("treble", 0)
        af = f"equalizer={bass}:{mid}:{treble}"
        self._mpv_set("af", af)

    def set_eq_preset(self, preset):
        presets = {
            "plano": (0, 0, 0),
            "bajo": (6, 2, 0),
            "voz": (0, 4, 2),
            "viva": (2, 0, 6),
        }
        if preset in presets:
            b, m, t = presets[preset]
            self._saved["equalizer"] = {"bass": b, "mid": m, "treble": t}
            self._persist_saved()
            self._apply_eq()

    # ---------------------------------------------------------------- temporizador de sueño
    def set_sleep_timer(self, minutes):
        if self._sleep_timer_id is not None:
            try:
                self.killTimer(self._sleep_timer_id)
            except Exception:
                pass
            self._sleep_timer_id = None
        self._sleep_remaining = minutes * 60
        if minutes > 0:
            self._sleep_timer_id = self.startTimer(1000)
            self._set_state(f"Temporizador de sueño: {minutes} min")
        else:
            self._set_state("Temporizador de sueño desactivado")

    def timerEvent(self, event):
        if event.timerId() == self._sleep_timer_id and self._sleep_remaining > 0:
            self._sleep_remaining -= 1
            if self._sleep_remaining <= 0:
                self.set_sleep_timer(0)
                self.player.command("stop")
                self._set_playing_ui(False)
                self._set_state("Temporizador de sueño: reproducción detenida")

    # ---------------------------------------------------------------- crossfade
    def set_crossfade(self, enabled, duration=2.0):
        self._crossfade_enabled = enabled
        self._crossfade_duration = duration

    # ---------------------------------------------------------------- letras con fallback
    def _fetch_lyrics_fallback(self, artist, track):
        try:
            import urllib.parse
            import urllib.request
            q = urllib.parse.quote(f"{artist} {track} lyrics")
            url = f"https://genius.com/search?q={q}"
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=8) as r:
                html = r.read().decode("utf-8", errors="ignore")
            if "lyrics" in html.lower():
                return []
        except Exception:
            pass
        return []

    def _lyrics_worker(self, vid, artist, song):
        from yt import fetch_lyrics_lrclib
        lines = fetch_lyrics_lrclib(artist, song)
        if not lines:
            lines = self._fetch_lyrics_fallback(artist, song)
        try:
            self.lyrics_ready.emit(vid, lines)
        except RuntimeError:
            pass

    # ---------------------------------------------------------------- persistencia y biblioteca
    def _load_settings_file(self):
        self._saved = {}
        try:
            self._saved = json.loads(LIBRARY_FILE.read_text())
        except Exception:
            pass
        pls = self._saved.get("playlists") or {}
        for pid, pl in pls.items():
            if not isinstance(pl, dict):
                continue
            entries = [e for e in (pl.get("entries") or []) if isinstance(e, dict) and e.get("id")]
            if not pl.get("url") and not pl.get("local") and not entries:
                continue
            out = dict(pl)
            out.update(id=pid, title=pl.get("title") or "Playlist", url=pl.get("url") or "", entries=entries)
            self.playlists[pid] = out
        self.volume_value = int(self._saved.get("volume", 70))
        self.color_art = bool(self._saved.get("color_art", COLOR_ART))
        self.view_pid = self._saved.get("current") if self._saved.get("current") in self.playlists else None
        self.q_pid = self._saved.get("q_pid")
        self.user_queue = [
            {"id": x["id"], "title": str(x.get("title") or ""), "channel": str(x.get("channel") or ""),
             "duration": entry_duration(x)}
            for x in (self._saved.get("queue") or []) if isinstance(x, dict) and x.get("id")
        ]
        self.current_idx = self._saved.get("current_idx", -1)
        self.current_id = self._saved.get("current_id")
        self.saved_time_pos = self._saved.get("time_pos", 0.0)
        self.shuffle = self._saved.get("shuffle", False)
        self.repeat = self._saved.get("repeat", 0)
        theme.dynamic = bool(self._saved.get("dynamic", True))
        theme.particles = bool(self._saved.get("particles", True))
        theme.splash = bool(self._saved.get("splash", True))
        theme.notifications = bool(self._saved.get("notifications", True))
        theme.discord = bool(self._saved.get("discord", True))
        theme.accent_name = self._saved.get("accent_name", "voltone")
        if self._saved.get("accent_fixed"):
            theme.accent_fixed = QColor(self._saved.get("accent_fixed"))
            theme.set_accent(theme.accent_fixed)
        else:
            theme.accent_fixed = None
        if int(self._saved.get("version", 0) or 0) < 7:
            self.compact_mode = "auto"
        else:
            self.compact_mode = self._saved.get("compact_mode", "auto")
        if self.compact_mode not in ("auto", "on", "off"):
            self.compact_mode = "auto"
        self._crossfade_enabled = bool(self._saved.get("crossfade", False))
        self._crossfade_duration = float(self._saved.get("crossfade_duration", 2.0))
        theme.window_alpha = int(self._saved.get("window_alpha", 100))
        if theme.window_alpha < 70:
            theme.window_alpha = 100
        if theme.window_alpha > 100:
            theme.window_alpha = 100

    def save_library(self):
        try:
            CACHE_DIR.mkdir(parents=True, exist_ok=True)
            pls_to_save = {k: v for k, v in self.playlists.items() if k not in ("search_temp", "rec_temp")}
            data = {
                "version": 7, "current": self.view_pid, "volume": self.vol.value(),
                "color_art": self.color_art, "playlists": pls_to_save,
                "q_pid": self.q_pid, "current_idx": self.current_idx,
                "current_id": self.entries[self.current_idx]["id"] if 0 <= self.current_idx < len(self.entries) else None,
                "time_pos": getattr(self, "_seek_pending", 0) if getattr(self, "_seek_pending", 0) > 0 else (self.player.time_pos or 0.0),
                "shuffle": self.shuffle, "repeat": self.repeat,
                "dynamic": theme.dynamic, "compact_mode": self.compact_mode,
                "particles": theme.particles, "splash": theme.splash,
                "notifications": theme.notifications,
                "discord": theme.discord,
                "queue": self.user_queue,
                "history": self._history(),
                "equalizer": self._saved.get("equalizer", {"bass": 0, "mid": 0, "treble": 0}),
                "accent_name": theme.accent_name,
                "accent_fixed": theme.accent_fixed.name() if theme.accent_fixed else None,
                "crossfade": self._crossfade_enabled,
                "crossfade_duration": self._crossfade_duration,
                "window_alpha": theme.window_alpha,
            }
            LIBRARY_FILE.write_text(json.dumps(data))
        except Exception:
            pass

    # ---------------------------------------------------------------- utilidades de UI
    def _pill(self, text, tip, checkable=True, name="pill"):
        b = PopButton(text)
        b.setObjectName(name)
        b.setCheckable(checkable)
        b.setToolTip(tip)
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        return b

    def _set_state(self, text):
        self.state_text = text
        if self.current_idx >= 0 and self.entries:
            s = f"{self.current_idx + 1} / {len(self.entries)}  ·  {text}"
        else:
            s = text
        if hasattr(self, "state_label"):
            self.state_label.setText(s)
        if hasattr(self, "np_state"):
            self.np_state.setText(s)

    def _push_undo(self, message, state):
        self._undo = {"message": message, "state": copy.deepcopy(state)}

    def undo_last(self):
        focus = QApplication.focusWidget()
        if isinstance(focus, QLineEdit):
            focus.undo()
            return
        undo = getattr(self, "_undo", None)
        if not undo:
            self._set_state("Nada para deshacer")
            return
        self._undo = None
        state = undo["state"]
        try:
            kind = state.get("kind")
            if kind == "playlist":
                pid = state["pid"]
                pl = self.playlists.get(pid)
                if pl is None:
                    raise KeyError("la playlist ya no existe")
                pl.clear()
                pl.update(copy.deepcopy(state["pl"]))
                self._after_playlist_change(pid)
                if pid == self.view_pid and 0 <= state.get("select", -1) < self.listw.count():
                    self.listw.setCurrentRow(state["select"])
            elif kind == "queue":
                self.user_queue = copy.deepcopy(state["queue"])
                self._render_queue(select=state.get("select", 0))
                self.save_library()
            elif kind == "history":
                self._saved["history"] = copy.deepcopy(state["history"])
                self._persist_saved()
                self._render_history()
            else:
                raise ValueError("acción desconocida")
        except Exception as ex:
            self._set_state(f"No se pudo deshacer: {clean_error(ex)}")
            return
        self._set_state(f"Deshecho: {undo['message']}")

    def _set_playing_ui(self, playing):
        for c in self.controls:
            c.set_playing(playing)
        self.mb_play.set_kind("pause" if playing else "play")
        if getattr(self, "top_play", None):
            self.top_play.set_kind("pause" if playing else "play")
        if getattr(self, "cm_play", None):
            self.cm_play.set_kind("pause" if playing else "play")

    def go_page(self, idx):
        self.nav_btns[idx].setChecked(True)
        top = getattr(self, "top_nav_btns", None)
        if top:
            for i, b in enumerate(top):
                b.setChecked(i == idx)
        self._last_levels = None
        self.stack.go(idx)
        if idx == self.PAGE_SEARCH:
            self._maybe_show_recs()
        if idx == self.PAGE_QUEUE:
            self._render_queue()
        if idx == self.PAGE_PLAYLISTS:
            self.refresh_playlist_list()
        if idx == self.PAGE_HISTORY:
            self._render_history()

    def focus_search(self):
        self.go_page(self.PAGE_LIBRARY)
        self.search.setFocus()
        self.search.selectAll()

    def update_cover(self):
        if not (0 <= self.current_idx < len(self.entries)):
            return
        vid = self.entries[self.current_idx]["id"]
        if vid not in self.big and have_thumb(vid):
            pm = make_square(QImage(str(thumb_path(vid))), COVER, 22, not self.color_art)
            if pm:
                self.big[vid] = pm
        pm = self.big.get(vid) or placeholder(COVER, 22)
        self.cover.set_pixmap(pm)
        self.cover2.set_pixmap(pm)
        self.backdrop.set_source(pm)
        small = self.small.get(vid)
        self.mini_cover.setPixmap(small.scaled(52, 52, Qt.AspectRatioMode.IgnoreAspectRatio,
                                                Qt.TransformationMode.SmoothTransformation) if small else placeholder(52, 12))
        self.cmini_cover.setPixmap(small.scaled(44, 44, Qt.AspectRatioMode.IgnoreAspectRatio,
                                                Qt.TransformationMode.SmoothTransformation) if small else placeholder(44, 10))
        self._maybe_set_accent(vid)
        fo = getattr(self, "focus_overlay", None)
        if fo is not None and fo.isVisible():
            fo.sync()

    def _maybe_set_accent(self, vid):
        if not theme.dynamic:
            return
        if vid not in self._accent_cache:
            if not have_thumb(vid):
                return
            self._accent_cache[vid] = accent_from_image(QImage(str(thumb_path(vid))), QColor(TEXT))
        self._apply_accent(self._accent_cache[vid])

    def _apply_accent(self, color):
        color = QColor(color)
        self._accent_to = color
        if not self.isVisible() or not getattr(self, "active", True):
            theme.set_accent(color)
            self._refresh_style()
            return
        self._accent_anim.stop()
        self._accent_anim.setStartValue(QColor(theme.accent))
        self._accent_anim.setEndValue(color)
        self._accent_anim.start()

    def _on_accent_tick(self, value):
        theme.set_accent(value)
        self._repaint_accent()

    def _on_accent_done(self):
        theme.set_accent(self._accent_to)
        self._refresh_style()

    def _refresh_style(self):
        app = QApplication.instance()
        if app:
            app.setStyleSheet(build_style(theme.hex))
        self._repaint_accent()

    def _repaint_accent(self):
        for w in (getattr(self, "viz", None), getattr(self, "viz2", None), getattr(self, "logo", None),
                  getattr(self, "vol_bars", None), getattr(self, "lyrics_warn", None),
                  getattr(self, "cover", None), getattr(self, "cover2", None), getattr(self, "backdrop", None)):
            if w is not None:
                w.update()
        for b in self.findChildren(PopButton):
            b.update()

    def toggle_color(self):
        self.set_color_art(not self.color_art)

    def set_color_art(self, value):
        value = bool(value)
        if value == self.color_art:
            return
        self.color_art = value
        self.small.clear()
        self.big.clear()
        self._accent_cache.clear()
        for pl in self.playlists.values():
            for e in pl["entries"]:
                if have_thumb(e["id"]):
                    self._load_thumb(e["id"])
        self.populate_library()
        self.refresh_playlist_list(keep_selection=True)
        self.update_cover()
        self.save_library()

    def set_dynamic(self, value):
        theme.dynamic = bool(value)
        if theme.dynamic and 0 <= self.current_idx < len(self.entries):
            self._maybe_set_accent(self.entries[self.current_idx]["id"])
        else:
            self._accent_anim.stop()
            theme.reset()
            self._refresh_style()
        self.save_library()

    def set_accent_preset(self, name):
        if name not in ACCENT_PRESETS:
            return
        theme.dynamic = False
        theme.accent_name = name
        theme.accent_fixed = QColor(ACCENT_PRESETS[name])
        theme.set_accent(theme.accent_fixed)
        self._refresh_style()
        self.save_library()

    def set_keep_settings(self, value):
        self.keep_settings = bool(value)
        if hasattr(self, "b_keep"):
            self.b_keep.setChecked(self.keep_settings)

    def set_pitch_correction(self, value):
        self.pitch_correction = bool(value)
        if hasattr(self, "b_pitchfix"):
            self.b_pitchfix.setChecked(self.pitch_correction)
        self._mpv_set("audio_pitch_correction", self.pitch_correction)
        self._apply_eq()

    def set_compact_mode(self, mode):
        if mode not in ("auto", "on", "off"):
            mode = "auto"
        self.compact_mode = mode
        on = True if mode == "on" else False if mode == "off" else (self.width() < 1000 or self.height() < 620)
        self.set_compact(on)
        self.save_library()

    def reset_settings(self):
        self.vol.setValue(70)
        theme.dynamic = True
        self.set_color_art(False)
        self.set_keep_settings(False)
        self.set_pitch_correction(True)
        self.set_compact_mode("auto")
        self.set_particles(True)
        self.set_splash(True)
        self.set_notifications(True)
        self.save_library()

    def clear_thumb_cache(self):
        try:
            for f in THUMB_DIR.glob("*.jpg"):
                f.unlink()
        except Exception:
            pass
        self.small.clear()
        self.big.clear()
        self._accent_cache.clear()
        self.populate_library()
        self.refresh_playlist_list(keep_selection=True)
        self.update_cover()

    def open_volume(self, src=None):
        if src is None:
            src = next((b for b in getattr(self, "_vol_btns", ()) if b.isVisible()), None)
        self.volume_overlay.open(src)

    def open_settings(self):
        root = self.centralWidget()
        if root:
            self.settings_overlay.setGeometry(root.rect())
        self.settings_overlay.sync()
        self.settings_overlay.show()
        try:
            self.settings_overlay.scroll.verticalScrollBar().setValue(0)
        except Exception:
            pass
        self.settings_overlay.raise_()
        self.settings_overlay.setFocus()

    # ---------------------------------------------------------------- biblioteca
    def _init_library(self):
        self._boot_pid = None
        if not self.playlists and self.initial_url:          # sin playlist propia: solo si se pasó un enlace
            parsed = parse_playlist_link(self.initial_url)
            pid, url = parsed if parsed else ("default", self.initial_url)
            self.playlists[pid] = {"id": pid, "title": "Mi playlist", "url": url, "entries": []}
        if self.playlists and self.view_pid not in self.playlists:
            self.view_pid = next(iter(self.playlists))

        self.populate_library()
        self.refresh_playlist_list()
        self._render_history()
        if not self.playlists:                                # primera vez: todo vacío
            self.title_label.setText("Bienvenido a VOLTONE.")
            self._set_state("Añade una playlist de YouTube o Spotify para empezar")
            return

        resume_id = getattr(self, "current_id", None)
        resume_idx = self.current_idx

        def find_resume():
            if resume_id:
                j = next((i for i, e in enumerate(self.entries) if e["id"] == resume_id), -1)
                if j >= 0:
                    return j
            if 0 <= resume_idx < len(self.entries):
                return resume_idx
            return -1

        if self.q_pid in self.playlists and (resume_idx >= 0 or resume_id):
            self.set_queue(self.q_pid)
            r = find_resume()
            if r >= 0:
                self._resuming = True
                self.play_entry(r)
        else:
            pl = self.playlists[self.view_pid]
            if pl["entries"]:
                if AUTOPLAY:
                    self.set_queue(self.view_pid)
                    self.next_track(auto=True)
            elif pl.get("url") and not pl.get("edited"):
                self._boot_pid = self.view_pid
                self._set_state("Leyendo playlist de YouTube…")
                self.title_label.setText("Cargando playlist…")
                self.start_fetch(pl["url"], pid=self.view_pid)
            else:
                self.title_label.setText(pl.get("title") or "Playlist vacía")
                self._set_state("Playlist vacía · usá «＋ Añadir» o el botón Actualizar")

    def populate_library(self):
        pl = self.playlists.get(self.view_pid)
        self.listw.clear()
        self.rows_by_id = {}
        if not pl:
            return
        entries = pl["entries"]
        self.view_meta = compute_meta(entries)
        self.lib_title.setText(pl["title"])
        self.lib_count.setText(f"{len(entries)} canciones")
        for i, e in enumerate(entries):
            artist, song = self.view_meta[i]
            it = QListWidgetItem()
            it.setData(Qt.ItemDataRole.DisplayRole, song)
            it.setData(Qt.ItemDataRole.UserRole, artist)
            it.setData(Qt.ItemDataRole.UserRole + 2, e)
            self.listw.addItem(it)
            self.rows_by_id.setdefault(e["id"], []).append(i)
        for vid in self.rows_by_id:
            self._request_thumb(vid)
            if vid in self.small:
                for row in self.rows_by_id[vid]:
                    self.listw.item(row).setData(Qt.ItemDataRole.DecorationRole, self.small[vid])
        self.delegate.playing = self.current_idx if self.q_pid == self.view_pid else -1
        self.apply_filter()
        self.pl_delegate.viewing_pid = self.view_pid
        self.listw.viewport().update()

    def apply_filter(self, _text=None):
        q = self.search.text().strip().lower()
        for i in range(self.listw.count()):
            artist, song = self.view_meta[i] if i < len(self.view_meta) else ("", "")
            self.listw.item(i).setHidden(bool(q) and q not in f"{artist} {song}".lower())

    # ---------------------------------------------------------------- búsqueda
    def do_youtube_search(self):
        q = self.search_input_yt.text().strip()
        if not q:
            return
        self.search_mode = "search"
        self.search_status.setText(f"Buscando: {q}...")
        self.b_do_search.setEnabled(False)
        self.search_list.clear()
        self._search_url = f"ytsearch25:{q}"
        self.start_fetch(self._search_url, pid="search_temp", open_after=False)

    def play_search_result(self, row):
        pid = self._displayed_search_pid()
        if pid is None or not self.playlists.get(pid):
            return
        self.set_queue(pid)
        self.play_entry(row)

    def _displayed_search_pid(self):
        if self.search_mode in ("recs", "recs_loading"):
            return "rec_temp"
        return "search_temp"

    def _current_track(self):
        if 0 <= self.current_idx < len(self.entries):
            e = self.entries[self.current_idx]
            a, s = self.meta[self.current_idx] if self.current_idx < len(self.meta) else ("", "")
            label = (f"{s} - {a}" if s and a else (s or a or e["title"]))
            return e["id"], label
        return None, None

    def _on_search_text(self, text):
        if getattr(self, "search_input_yt", None) and not text.strip():
            self._maybe_show_recs()

    def _maybe_show_recs(self):
        if getattr(self, "stack", None) is None or self.stack.cur != self.PAGE_SEARCH:
            return
        if getattr(self, "search_input_yt", None) is None or self.search_input_yt.text().strip():
            return
        vid, label = self._current_track()
        if not vid:
            self.search_status.setText("Reproduce una canción y aquí aparecerán recomendaciones similares.")
            return
        if self._rec_for.get("id") == vid and "rec_temp" in self.playlists:
            self._render_recs(label)
            return
        if self.search_mode == "recs_loading" and self._rec_for.get("id") == vid:
            return
        self.search_mode = "recs_loading"
        self._rec_for = {"id": vid, "label": label}
        self.search_status.setText(f"Cargando recomendaciones para: {label}...")
        self.start_fetch(f"https://www.youtube.com/watch?v={vid}&list=RD{vid}", pid="rec_temp", open_after=False)

    def _render_entries_in_search(self, entries, status):
        self.search_list.clear()
        meta = compute_meta(entries)
        for i, e in enumerate(entries):
            artist, song = meta[i]
            it = QListWidgetItem()
            it.setData(Qt.ItemDataRole.DisplayRole, song)
            it.setData(Qt.ItemDataRole.UserRole, artist)
            self.search_list.addItem(it)
            self._request_thumb(e["id"])
            if e["id"] in self.small:
                it.setData(Qt.ItemDataRole.DecorationRole, self.small[e["id"]])
        self.search_status.setText(status)
        self.search_delegate.playing = self.current_idx if self.q_pid in ("search_temp", "rec_temp") else -1

    def _render_recs(self, label):
        pl = self.playlists.get("rec_temp")
        if not pl:
            return
        self.search_mode = "recs"
        self._render_entries_in_search(pl["entries"], f"Recomendaciones para: {label}   ·   toca una para reproducir")

    # ---------------------------------------------------------------- fetch
    def open_playlist(self, pid):
        if not pid or pid not in self.playlists:
            return
        self.view_pid = pid
        self.search.clear()
        self.populate_library()
        pl = self.playlists[pid]
        if not pl["entries"] and pl.get("url") and not pl.get("edited"):
            self.start_fetch(pl["url"], pid=pid)
        self.go_page(self.PAGE_LIBRARY)
        self.save_library()

    def _selected_pid(self):
        it = self.pl_list.currentItem()
        return it.data(Qt.ItemDataRole.UserRole) if it else None

    def refresh_playlist_list(self, keep_selection=False):
        sel = self._selected_pid() if keep_selection else None
        self.pl_list.clear()
        self.pl_delegate.playing_pid = self.q_pid
        self.pl_delegate.viewing_pid = self.view_pid
        for pid, pl in self.playlists.items():
            if pid in ("search_temp", "rec_temp"):
                continue
            it = QListWidgetItem()
            it.setData(Qt.ItemDataRole.DisplayRole, pl["title"])
            it.setData(Qt.ItemDataRole.UserRole, pid)
            n = len(pl["entries"])
            sub = f"{n} canción" if n == 1 else f"{n} canciones" if n else (
                "playlist vacía" if pl.get("local") else "sin leer todavía")
            badge = "LOCAL" if pl.get("local") else "EDITADA" if pl.get("edited") else ""
            it.setData(Qt.ItemDataRole.UserRole + 1, sub)
            it.setData(Qt.ItemDataRole.UserRole + 2, badge)
            if pl["entries"]:
                vid = pl["entries"][0]["id"]
                self._request_thumb(vid)
                if vid in self.small:
                    it.setData(Qt.ItemDataRole.DecorationRole, self.small[vid])
            self.pl_list.addItem(it)
            if pid == sel or (sel is None and pid == self.view_pid):
                self.pl_list.setCurrentItem(it)
        self.b_pl_del.setEnabled(len([k for k in self.playlists if k not in ("search_temp", "rec_temp")]) > 1)

    # ---- arrastrar y soltar CSV / enlaces ----
    def dragEnterEvent(self, e):
        md = e.mimeData()
        if md.hasUrls() and any(u.toLocalFile().lower().endswith(".csv") for u in md.urls()):
            e.acceptProposedAction()
        elif md.hasText() and (is_spotify_link(md.text()) or parse_playlist_link(md.text())):
            e.acceptProposedAction()
        else:
            e.ignore()

    def dropEvent(self, e):
        md = e.mimeData()
        csvs = [u.toLocalFile() for u in md.urls() if u.toLocalFile().lower().endswith(".csv")] if md.hasUrls() else []
        if csvs:
            self.pl_status.setText("Leyendo CSV…")
            self.b_add.setEnabled(False)
            self.start_fetch("csv:" + csvs[0], pid=None, open_after=True)
            e.acceptProposedAction()
        elif md.hasText():
            self.link_edit.setText(md.text().strip())
            self.add_playlist_from_input()
            e.acceptProposedAction()

    def import_csv_dialog(self):
        path, _ = QFileDialog.getOpenFileName(self, "Elegí el CSV de la playlist", str(Path.home()),
                                              "Playlists CSV (*.csv);;Todos los archivos (*)")
        if path:
            self.pl_status.setText("Leyendo CSV…")
            self.b_add.setEnabled(False)
            self.start_fetch("csv:" + path, pid=None, open_after=True)

    def add_playlist_from_input(self):
        text = self.link_edit.text()
        if text.strip().lower().endswith(".csv") and Path(text.strip().strip("'\"")).is_file():
            self.pl_status.setText("Leyendo CSV…")
            self.b_add.setEnabled(False)
            self.start_fetch("csv:" + text.strip().strip("'\""), pid=None, open_after=True)
            return
        if is_spotify_link(text):
            self.pl_status.setText("Leyendo Spotify…")
            self.b_add.setEnabled(False)
            self.start_fetch(text.strip(), pid=None, open_after=True)
            return
        parsed = parse_playlist_link(text)
        if not parsed:
            self.pl_status.setText("Formato inválido. Debe ser un link de YouTube o de Spotify.")
            return
        pid, url = parsed
        self.pl_status.setText("Leyendo playlist…")
        self.b_add.setEnabled(False)
        self.start_fetch(url, pid=pid, open_after=True)

    def _can_refresh(self, pl):
        """Comprueba que la playlist se pueda releer y avisa si hay cambios locales."""
        if not pl.get("url"):
            msg = "Esta playlist es local: no se puede actualizar desde internet."
            self.pl_status.setText(msg)
            self._set_state(msg)
            return False
        if pl.get("edited") and not self._confirm_replace(pl):
            msg = "Se conservaron tus cambios locales."
            self.pl_status.setText(msg)
            self._set_state(msg)
            return False
        return True

    def refresh_selected_playlist(self):
        pid = self._selected_pid()
        pl = self.playlists.get(pid) if pid else None
        if pl and self._can_refresh(pl):
            self.pl_status.setText("Actualizando…")
            self.start_fetch(pl["url"], pid=pid, replace=True)

    def refresh_view_playlist(self):
        pl = self.playlists.get(self.view_pid) if self.view_pid else None
        if pl and self._can_refresh(pl):
            self._set_state("Actualizando playlist…")
            self.start_fetch(pl["url"], pid=self.view_pid, replace=True)

    def delete_selected_playlist(self):
        pid = self._selected_pid()
        real = [k for k in self.playlists if k not in ("search_temp", "rec_temp")]
        if not pid or len(real) <= 1:
            return
        title = self.playlists[pid]["title"]
        if not ConfirmDialog.ask(
            self, "Eliminar playlist",
            f"¿Quitar «{title}» de la lista de playlists?\n"
            "Si es local, también se perderán sus canciones guardadas.",
            "Eliminar",
        ):
            return
        del self.playlists[pid]
        if self.q_pid == pid:
            self.q_pid = None
        if self.view_pid == pid:
            self.view_pid = next((k for k in self.playlists if k not in ("search_temp", "rec_temp")),
                                 next(iter(self.playlists), None))
            self.populate_library()
        self.refresh_playlist_list()
        self.pl_status.setText(f"Se quitó “{title}”.")
        self.save_library()

    # ---------------------------------------------------------------- edición local de playlists
    @staticmethod
    def _normalize_entry(e):
        """Entrada mínima y estable para guardar en una playlist local."""
        return {
            "id": str(e.get("id") or ""),
            "title": str(e.get("title") or ""),
            "channel": str(e.get("channel") or ""),
            "duration": entry_duration(e),
        }

    def _confirm_replace(self, pl):
        return ConfirmDialog.ask(
            self, "Playlist con cambios locales",
            f"«{pl.get('title') or 'Playlist'}» tiene canciones añadidas o quitadas desde la app.\n"
            "Si la actualizás, se reemplazará por la versión de la fuente.",
            "Reemplazar",
        )

    def _touch_playlist(self, pl):
        pl["edited"] = True
        pl["rev"] = int(pl.get("rev", 0)) + 1

    def _after_playlist_change(self, pid, repopulate=True):
        """Reajusta la cola y la vista después de editar una playlist."""
        if pid == self.q_pid:
            self._remap_queue(pid)
            self.delegate.playing = self.current_idx if self.q_pid == self.view_pid else -1
        if pid == self.view_pid and repopulate:
            self.populate_library()
        self.refresh_playlist_list(keep_selection=True)
        self.save_library()

    def find_entry(self, vid):
        """Busca una canción por ID en playlists, cola e historial."""
        if not vid:
            return None
        for pl in self.playlists.values():
            for e in pl.get("entries", []):
                if e.get("id") == vid:
                    return self._normalize_entry(e)
        for e in self.user_queue:
            if e.get("id") == vid:
                return self._normalize_entry(e)
        for h in self._history():
            if h.get("id") == vid:
                return self._normalize_entry(h)
        return None

    FAV_PID = "favoritos"

    def toggle_favorite(self, entry):
        """Añade o quita una canción de «Me gusta». Devuelve True si quedó añadida, False si se quitó."""
        vid = (entry or {}).get("id")
        if not vid:
            return None
        pl = self.playlists.get(self.FAV_PID)
        if pl is None:
            pl = {"id": self.FAV_PID, "title": "Me gusta", "url": "", "local": True, "entries": [], "rev": 1}
            self.playlists[self.FAV_PID] = pl
            self.refresh_playlist_list(keep_selection=True)
        for row, e in enumerate(pl["entries"]):
            if e.get("id") == vid:
                del pl["entries"][row]
                self._touch_playlist(pl)
                self._after_playlist_change(self.FAV_PID)
                return False
        self.add_entries_to_playlist(self.FAV_PID, [entry])
        return True

    def _new_local_pid(self):
        pid = f"local_{int(time.time() * 1000)}"
        while pid in self.playlists:
            pid += "_"
        return pid

    def create_local_playlist(self, title, entries=None, open_=True):
        """Crea una playlist que solo existe en la app. Devuelve su id."""
        title = (title or "").strip() or "Nueva playlist"
        pid = self._new_local_pid()
        pl = {
            "id": pid, "title": title, "url": "", "local": True,
            "entries": [self._normalize_entry(e) for e in (entries or []) if e.get("id")],
            "rev": 1,
        }
        if pl["entries"]:
            pl["edited"] = True
        self.playlists[pid] = pl
        self.view_pid = pid
        self.populate_library()
        self.refresh_playlist_list(keep_selection=True)
        self.save_library()
        if open_:
            self.go_page(self.PAGE_LIBRARY)
        self._set_state(f"Playlist local creada: {title}")
        return pid

    def new_playlist_dialog(self):
        title, ok = TextPromptDialog.get_text(
            self, "Nueva playlist local", "Nombre de la playlist:", "Nueva playlist", "Crear")
        if ok and title.strip():
            self.create_local_playlist(title)

    def _prompt_new_playlist(self, entries=None):
        title, ok = TextPromptDialog.get_text(
            self, "Nueva playlist local", "Nombre de la playlist:", "Nueva playlist", "Crear")
        if ok and title.strip():
            pid = self.create_local_playlist(title, entries=entries)
            msg = (f"Creada «{self.playlists[pid]['title']}» con "
                   f"{len(self.playlists[pid]['entries'])} canciones.")
            self.pl_status.setText(msg)
            self._set_state(msg)

    def rename_selected_playlist(self):
        pid = self._selected_pid()
        pl = self.playlists.get(pid) if pid else None
        if not pl:
            return
        title, ok = TextPromptDialog.get_text(
            self, "Renombrar playlist", "Nuevo nombre:", pl.get("title", ""), "Renombrar")
        if ok and title.strip():
            self.rename_playlist(pid, title)

    def rename_playlist(self, pid, title):
        pl = self.playlists.get(pid)
        title = (title or "").strip()
        if not pl or not title:
            return
        pl["title"] = title
        pl["rev"] = int(pl.get("rev", 0)) + 1
        self.refresh_playlist_list(keep_selection=True)
        if pid == self.view_pid:
            self.lib_title.setText(title)
        self.save_library()
        self.pl_status.setText(f"Renombrada: {title}")

    def add_entries_to_playlist(self, pid, entries):
        """Añade canciones a una playlist evitando duplicados. Devuelve cuántas añadió."""
        pl = self.playlists.get(pid)
        if not pl:
            return 0
        have = {e.get("id") for e in pl["entries"]}
        added = 0
        for e in entries or []:
            if not isinstance(e, dict) or not e.get("id") or e["id"] in have:
                continue
            pl["entries"].append(self._normalize_entry(e))
            have.add(e["id"])
            added += 1
        if added:
            self._touch_playlist(pl)
            self._after_playlist_change(pid)
            self._set_state(f"Añadida(s) {added} canción(es) a «{pl['title']}»")
        return added

    def remove_entry_from_playlist(self, pid, row):
        pl = self.playlists.get(pid)
        if not pl or not (0 <= row < len(pl["entries"])):
            return
        entry = pl["entries"][row]
        playing = bool(getattr(self, "q_pid", None) == pid and not bool(getattr(self.player, "pause", True)))
        old_idx = self.current_idx
        was_current = (playing and 0 <= old_idx < len(self.entries)
                       and self.entries[old_idx].get("id") == entry.get("id"))
        self._push_undo(f"quitar «{entry.get('title', '')}» de la playlist",
                        {"kind": "playlist", "pid": pid, "pl": pl, "select": row})
        del pl["entries"][row]
        self._touch_playlist(pl)
        self._after_playlist_change(pid)
        if was_current:
            if self.entries:
                self.play_entry(min(old_idx, len(self.entries) - 1))
            else:
                try:
                    self.player.command("stop")
                except Exception:
                    pass
                self.current_idx = -1
                self.pos = -1
                self._set_playing_ui(False)
                self._set_state("Playlist vacía · Ctrl+Z para deshacer")
                return
        self._set_state(f"Quitada de la playlist: {entry.get('title', '')} · Ctrl+Z para deshacer")

    def move_playlist_entry(self, pid, row, delta):
        pl = self.playlists.get(pid)
        if not pl:
            return
        target = row + delta
        if not (0 <= row < len(pl["entries"]) and 0 <= target < len(pl["entries"])):
            return
        pl["entries"][row], pl["entries"][target] = pl["entries"][target], pl["entries"][row]
        self._touch_playlist(pl)
        self._after_playlist_change(pid)
        if pid == self.view_pid and 0 <= target < self.listw.count():
            self.listw.setCurrentRow(target)

    def _on_library_reordered(self):
        """Sincroniza el orden de la playlist tras arrastrar una fila en la biblioteca."""
        if getattr(self, "_reordering", False):
            return
        pl = self.playlists.get(self.view_pid)
        if not pl or self.listw.count() != len(pl["entries"]):
            return
        entries = [self.listw.item(i).data(Qt.ItemDataRole.UserRole + 2) for i in range(self.listw.count())]
        if not entries or any(not isinstance(e, dict) or not e.get("id") for e in entries):
            return
        pl["entries"] = entries
        self._touch_playlist(pl)
        self._reordering = True
        try:
            self.view_meta = compute_meta(entries)
            self.rows_by_id = {}
            for i, e in enumerate(entries):
                self.rows_by_id.setdefault(e["id"], []).append(i)
            self.apply_filter()
            if self.q_pid == self.view_pid:
                self._remap_queue(self.view_pid)
                self.delegate.playing = self.current_idx if self.q_pid == self.view_pid else -1
            self.refresh_playlist_list(keep_selection=True)
            self.save_library()
            self._set_state("Playlist reordenada")
        finally:
            self._reordering = False

    def add_track_from_link(self, text=None, pid=None):
        """Elige una canción por enlace/ID/búsqueda y la añade a una playlist."""
        target = pid or self.view_pid
        pl = self.playlists.get(target)
        if not pl:
            self.pl_status.setText("No hay una playlist abierta.")
            return
        initial = text if isinstance(text, str) else ""
        dlg = TrackPickerDialog(pl.get("title") or "Playlist", self)
        if initial.strip():
            dlg.edit.setText(initial.strip())
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        if dlg.entry:
            added = self.add_entries_to_playlist(target, [dlg.entry])
            if added:
                notify_desktop("Añadida a playlist", dlg.entry.get("title", ""),
                               thumb_path(dlg.entry["id"]), theme.notifications)
            else:
                msg = f"Ya estaba en la playlist: {dlg.entry.get('title', '')}"
                self.pl_status.setText(msg)
                self._set_state(msg)
            return
        text = (dlg.direct_text or "").strip()
        if not text:
            return
        self.pl_status.setText(f"Buscando «{text}»…")
        self._set_state(f"Buscando «{text}»…")
        threading.Thread(target=self._fetch_track_worker, args=(target, text), daemon=True).start()

    def _fetch_track_worker(self, pid, text):
        try:
            e = fetch_video(text)
            self.track_fetched.emit(pid, e or {})
        except Exception as ex:
            self.track_fetched.emit(pid, {"error": clean_error(ex)})

    def on_track_fetched(self, pid, e):
        pl = self.playlists.get(pid)
        if pl is None:
            self.pl_status.setText("La playlist ya no existe.")
            return
        if not isinstance(e, dict) or e.get("error") or not e.get("id"):
            err = (e or {}).get("error") or "no se encontró la canción"
            self.pl_status.setText(f"No se pudo añadir: {err}")
            self._set_state(f"No se pudo añadir: {err}")
            return
        self.pl_status.setText(f"Encontrada: {e.get('title', '')}")
        added = self.add_entries_to_playlist(pid, [e])
        if added:
            self.pl_status.setText(f"Añadida a «{pl['title']}»: {e.get('title', '')}")
            notify_desktop("Añadida a playlist", e.get("title", ""), thumb_path(e["id"]), theme.notifications)
        else:
            self.pl_status.setText(f"Ya estaba en la playlist: {e.get('title', '')}")

    def start_fetch(self, url, pid=None, open_after=False, replace=False):
        threading.Thread(target=self._fetch_worker, args=(url, pid, open_after, replace), daemon=True).start()

    def _fetch_worker(self, url, pid, open_after, replace=False):
        res = {"url": url, "pid": pid, "open": open_after, "replace": replace,
               "err": "", "entries": [], "title": "", "note": ""}
        if is_spotify_link(url) or is_csv_source(url):
            try:
                csv_src = is_csv_source(url)
                name, canon, entries, miss, total = (import_csv if csv_src else import_spotify)(url, progress=self.import_progress.emit)
                if csv_src:
                    pid_new = "csv_" + hashlib.md5(canon.encode()).hexdigest()[:10]
                else:
                    sid = (canon.rstrip("/").rsplit("/", 1)[-1] if " " not in canon
                           else hashlib.md5(canon.encode()).hexdigest()[:10])
                    pid_new = f"spotify_{sid}"
                res.update(pid=pid_new, url=canon, title=name, entries=entries)
                if miss:
                    res["note"] = f" · {miss} sin coincidencia en YouTube"
                if "/playlist/" in canon and total >= 100:
                    res["note"] += (" · Spotify sólo deja leer 100: para más, exporta la playlist a CSV (Exportify) "
                                    "y usa el botón «CSV…»")
            except Exception as ex:
                res["err"] = clean_error(ex)
            self.fetch_done.emit(res)
            return
        try:
            real_id, title, entries = fetch_playlist(url)
            if pid in ("search_temp", "rec_temp"):
                real_id = pid
            res.update(pid=real_id or pid or url, title=title, entries=entries)
        except Exception as ex:
            res["err"] = clean_error(ex)
        self.fetch_done.emit(res)

    def on_fetch_done(self, res):
        self.b_add.setEnabled(True)
        if res["pid"] == "rec_temp":
            self._boot_step(res["pid"])
            self.b_do_search.setEnabled(True)
            if res["err"] or not res["entries"]:
                self.search_mode = "idle"
                self.search_status.setText(f"No se pudieron cargar recomendaciones: {res['err'] or 'sin resultados'}")
                return
            seen = set()
            clean = []
            drop_id = self._rec_for.get("id")
            for e in res["entries"]:
                if e["id"] in seen or e["id"] == drop_id:
                    continue
                seen.add(e["id"])
                clean.append(e)
            if not clean:
                clean = res["entries"][:1]
            self.playlists["rec_temp"] = {"id": "rec_temp", "title": "Recomendaciones", "url": res["url"], "entries": clean[:30]}
            if getattr(self, "search_input_yt", None) and not self.search_input_yt.text().strip() \
                    and self.stack is not None and self.stack.cur == self.PAGE_SEARCH:
                self._render_recs(self._rec_for.get("label", ""))
            return

        if res["pid"] == "search_temp":
            if res["url"] != getattr(self, "_search_url", res["url"]):
                return                                   # llegó tarde: ya se pidió otra búsqueda
            self._boot_step(res["pid"])
            self.b_do_search.setEnabled(True)
            if res["err"] or not res["entries"]:
                self.search_status.setText(f"No se pudo buscar: {net.explain(res['err'])[1]}" if res["err"] else "Sin resultados")
                return
            self.playlists["search_temp"] = {"id": "search_temp", "title": "Búsqueda", "url": "", "entries": res["entries"]}
            self.search_mode = "search"
            self._render_entries_in_search(res["entries"], f"Resultados de: {self.search_input_yt.text()}")
            return

        self._boot_step(res["pid"])
        if res["err"] or not res["entries"]:
            msg = net.explain(res["err"])[1] or "La playlist está vacía"
            self.pl_status.setText(f"No se pudo leer: {msg}")
            if not self.playlists.get(self.view_pid, {}).get("entries"):
                self.title_label.setText("No se pudo leer")
                self._set_state(msg)
            return
        pid = res["pid"]
        new = pid not in self.playlists
        existing = self.playlists.get(pid)
        if existing is not None and existing.get("edited") and not res.get("replace"):
            if not self._confirm_replace(existing):
                self.pl_status.setText(f"Se conservó tu versión local de «{existing.get('title', '')}».")
                self.refresh_playlist_list(keep_selection=True)
                return
        pl = self.playlists.setdefault(pid, {"id": pid, "url": res["url"], "title": "", "entries": []})
        pl.update(title=res["title"], entries=res["entries"], url=res["url"])
        pl["edited"] = False
        pl["rev"] = int(pl.get("rev", 0)) + 1
        self.pl_status.setText(("Agregada" if new else "Actualizada") + f": {pl['title']} ({len(pl['entries'])} canciones)" + res.get("note", ""))
        if res["open"]:
            self.link_edit.clear()
            self.view_pid = pid
        if pid == self.q_pid:
            self._remap_queue(pid)
        if pid == self.view_pid:
            self.populate_library()
        self.refresh_playlist_list(keep_selection=True)
        self.save_library()
        if res["open"]:
            self.go_page(self.PAGE_LIBRARY)

    def _remap_queue(self, pid):
        cur_id = self.entries[self.current_idx]["id"] if 0 <= self.current_idx < len(self.entries) else None
        self.entries = self.playlists[pid]["entries"]
        self.meta = compute_meta(self.entries)
        self.current_idx = next((i for i, e in enumerate(self.entries) if e["id"] == cur_id), -1)
        self.build_order()

    # ---------------------------------------------------------------- cola
    def set_queue(self, pid):
        self.q_pid = pid
        self.entries = list(self.playlists[pid]["entries"])
        self.meta = compute_meta(self.entries)
        self.current_idx = -1
        self.build_order()
        self.pl_delegate.playing_pid = pid
        self.delegate.playing = -1
        if hasattr(self, "search_delegate"):
            self.search_delegate.playing = -1

    def build_order(self):
        n = len(self.entries)
        self.order = list(range(n))
        if self.shuffle:
            import random
            random.shuffle(self.order)
            if self.current_idx >= 0:
                self.order.remove(self.current_idx)
                self.order.insert(0, self.current_idx)
        self.pos = self.order.index(self.current_idx) if self.current_idx >= 0 else -1

    def _show_track(self, idx):
        artist, song = self.meta[idx]
        self.title_label.setText(song)
        self.artist_label.setText(artist)
        self.np_title.setText(song)
        self.np_artist.setText(artist)
        self.mini_title.setText(song)
        self.mini_artist.setText(artist)
        self.cmini_title.setText(song)
        self.cmini_artist.setText(artist)
        self.setWindowTitle(f"{artist} — {song}" if artist else song)
        self.update_cover()

        self.lyrics_list.clear()
        self.lyrics_list.reset_active()
        self.lyrics_data = []
        self.current_lyric_idx = -1
        if hasattr(self, "right_panel"):
            self.right_panel.setCurrentWidget(self.lyrics_list)
        try:
            self.pool.submit(self._lyrics_worker, self.entries[idx]["id"], artist, song)
        except RuntimeError:
            pass

        self._add_history(self.entries[idx])
        if self.stack.cur == self.PAGE_HISTORY:
            self._render_history()

    def on_lyrics_ready(self, vid, lines):
        if not (0 <= self.current_idx < len(self.entries)) or self.entries[self.current_idx]["id"] != vid:
            return
        self.lyrics_data = lines
        fo = getattr(self, "focus_overlay", None)
        if fo is not None and fo.isVisible():
            fo.sync()
        if not lines:
            if hasattr(self, "right_panel"):
                self.right_panel.setCurrentWidget(self.lyrics_warn)
        else:
            self.lyrics_list.clear()
            self.lyrics_list.reset_active()
            for _, text in lines:
                it = QListWidgetItem(text)
                it.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.lyrics_list.addItem(it)
            if hasattr(self, "right_panel"):
                self.right_panel.setCurrentWidget(self.lyrics_list)
            self.lyrics_list.reveal()

    def _on_lyric_click(self, item):
        row = self.lyrics_list.row(item)
        if not (0 <= row < len(self.lyrics_data)):
            return
        try:
            self.player.seek(self.lyrics_data[row][0], "absolute")
        except Exception:
            pass

    def _burst_cover(self):
        if not getattr(self, "active", True) or not theme.splash:
            return
        drop = getattr(self, "backdrop", None)
        root = self.centralWidget()
        if drop is None or root is None:
            return
        cover = self.cover2 if (hasattr(self, "stack") and self.stack.cur == self.PAGE_NOW) else getattr(self, "cover", None)
        if cover is None or not cover.isVisible():
            return
        try:
            tl = cover.mapTo(root, QPoint(0, 0))
        except Exception:
            return
        drop.setGeometry(root.rect())
        drop.burst_from(tl.x(), tl.y(), tl.x() + cover.width(), tl.y() + cover.height())

    def play_entry(self, idx):
        e = self.entries[idx]
        self.current_idx = idx
        self.pos = self.order.index(idx)
        self._resumed_vid = None
        self.loading = True
        self._pending_stream = e["id"]                   # a partir de aquí ignoramos fines/errores de lo anterior
        self._cur_t, self._cur_dur = 0.0, 0.0
        try:
            self.player.command("stop")                  # que la canción vieja no siga sonando ni termine «sola»
        except Exception:
            pass
        if not self.keep_settings:
            self.reset_adjustments()
        else:
            self.clear_loop()

        # Reanudar captura de audio si estaba auto-pausada por silencio.
        if hasattr(self, "capture") and self.capture is not None:
            self.capture.resume()
        # Asegurar que el timer de visualización esté activo.
        if not self.timer.isActive():
            self.timer.start(16)

        self._show_track(idx)

        if self.q_pid in ("search_temp", "rec_temp"):
            if hasattr(self, "search_delegate"):
                self.search_delegate.playing = idx
            self.delegate.playing = -1
        else:
            if hasattr(self, "search_delegate"):
                self.search_delegate.playing = -1
            self.delegate.playing = idx if self.q_pid == self.view_pid else -1

        if self.q_pid == self.view_pid and idx < self.listw.count():
            self.listw.setCurrentRow(idx)
            self.listw.scrollToItem(self.listw.item(idx), QAbstractItemView.PositionAtCenter)
        elif self.q_pid in ("search_temp", "rec_temp") and hasattr(self, "search_list") and idx < self.search_list.count():
            self.search_list.setCurrentRow(idx)
            self.search_list.scrollToItem(self.search_list.item(idx), QAbstractItemView.PositionAtCenter)

        self.listw.viewport().update()
        self.pl_list.viewport().update()
        if hasattr(self, "search_list"):
            self.search_list.viewport().update()

        for c in self.controls:
            c.set_time(0)
            c.set_duration(0)

        if not getattr(self, "_resuming", False):
            self._notify_track(idx)
            self._set_playing_ui(True)
            self._set_state("Cargando…")
            self.player.pause = False
            self._burst_cover()
        else:
            self.player.pause = True
            self._seek_pending = self.saved_time_pos
            self._resumed_paused = True
            self._set_playing_ui(False)
            self._set_state("En pausa (Restaurado)")
            self._resuming = False

        self._load_stream(e["id"])
        self._maybe_show_recs()
        self._render_queue()
        self.save_library()

    # ---------------------------------------------------------------- carga rápida de audio
    def _load_stream(self, vid):
        """Resuelve la URL de audio dentro del programa (rápido) y precarga las siguientes canciones."""
        self._pending_stream = vid
        self._load_vid = vid
        self._started = False
        self._tries = 0
        self._offline = None
        self._load_gen = getattr(self, "_load_gen", 0) + 1
        self._arm_watchdog()
        hit = stream.cached(vid)
        f = stream.local(vid)
        self._load_t = (time.time(), "disco" if f else "caché" if hit else "red")
        if f:                                            # audio ya descargado: arranque inmediato
            self._on_stream_ready(vid, f, "")
        elif hit:
            self._on_stream_ready(vid, hit[0], hit[1])
        else:
            stream.resolve_async(vid, lambda v, u, ua: self.stream_ready.emit(v, u, ua))

    def _on_stream_ready(self, vid, url, ua):
        if getattr(self, "_pending_stream", None) != vid:
            return                                       # ya se cambió de canción
        if not url and getattr(self, "_resolve_retry", None) != vid:
            self._resolve_retry = vid                    # un reintento antes de rendirse con el plan B
            stream.resolve_async(vid, lambda v, u, a: self.stream_ready.emit(v, u, a))
            return
        self._pending_stream = None
        self._resolve_retry = None
        try:
            if url:
                if ua:
                    self.player["user-agent"] = ua
                self.player.loadfile(url)
            else:                                        # plan B: que mpv use su propio yt-dlp
                self._tries = 1
                self.player.loadfile(f"https://www.youtube.com/watch?v={vid}")
        except Exception:
            pass
        QTimer.singleShot(500, self._prefetch_next)

    def _arm_watchdog(self, ms=22000):
        g = self._load_gen
        QTimer.singleShot(ms, lambda: self._watchdog(g))

    def _watchdog(self, g):
        """Si la canción no arrancó a tiempo: reintentar por otro camino y, si tampoco, pasar a la siguiente."""
        if g != getattr(self, "_load_gen", 0) or getattr(self, "_started", True):
            return
        self._pending_stream = None
        self._set_state("Tarda demasiado, reintentando…")
        self._check_net()

    def _notify_track(self, idx):
        e = self.entries[idx]
        vid = e["id"]
        title, artist = self.meta[idx][1], self.meta[idx][0]
        if have_thumb(vid):
            notify_desktop(title, artist, thumb_path(vid), theme.notifications)
            return

        def run():
            download_thumb(vid)
            self.notify_ready.emit(vid, title, artist)
        threading.Thread(target=run, daemon=True).start()

    def _notify_now(self, vid, title, artist):
        if getattr(self, "_load_vid", None) == vid:
            notify_desktop(title, artist, thumb_path(vid), theme.notifications)
            self.thumb_ready.emit(vid)

    def _retry_current(self):
        """La canción actual no arrancó: reintenta una vez por otro camino en vez de saltar."""
        vid = getattr(self, "_load_vid", None)
        if not vid or self._tries >= 2:
            return False
        self._tries += 1
        self._set_state("Cargando…")
        try:
            if self._tries == 1:                         # 1.º: URL fresca (la caché pudo caducar)
                stream.forget(vid)
                self._pending_stream = vid
                stream.resolve_async(vid, lambda v, u, ua: self.stream_ready.emit(v, u, ua))
            else:                                        # 2.º: yt-dlp propio de mpv
                self.player.loadfile(f"https://www.youtube.com/watch?v={vid}")
        except Exception:
            return False
        return True

    def _prefetch_next(self):
        try:
            ids = [q.get("id") for q in self.user_queue[:1]]
            if self.order and self.pos >= 0 and not (self.repeat == 2):
                for k in (1, 2):
                    q = self.pos + k
                    if q >= len(self.order) and self.repeat != 1:
                        break
                    ids.append(self.entries[self.order[q % len(self.order)]]["id"])
            for n, v in enumerate(ids[:2]):
                stream.prefetch(v, download=(n == 0))     # la siguiente se descarga entera; la otra solo se resuelve
        except Exception:
            pass

    # ---------------------------------------------------------------- cola de reproducción
    def _peek_next_title(self):
        if self.user_queue:
            return None
        if self.order and self.pos >= 0:
            p = self.pos + 1
            if p < len(self.order) or self.repeat == 1:
                i = self.order[p % len(self.order)]
                if 0 <= i < len(self.meta):
                    return self.meta[i][1]
        return None

    def _render_queue(self, select=None):
        ql = getattr(self, "queue_list", None)
        if ql is None:
            return
        ql.blockSignals(True)
        ql.clear()
        for e in self.user_queue:
            artist, song = compute_meta([e])[0]
            it = QListWidgetItem(song)
            it.setData(Qt.ItemDataRole.UserRole, artist)
            it.setData(Qt.ItemDataRole.UserRole + 1, e["id"])
            it.setData(Qt.ItemDataRole.UserRole + 2, e)
            self._request_thumb(e["id"])
            if e["id"] in self.small:
                it.setData(Qt.ItemDataRole.DecorationRole, self.small[e["id"]])
            ql.addItem(it)
        ql.blockSignals(False)
        n = len(self.user_queue)
        if n:
            ql.setCurrentRow(max(0, min(n - 1, select if select is not None else (ql.currentRow() if ql.currentRow() >= 0 else 0))))
            self.queue_sub.setText(self._queue_summary())
        else:
            nxt = self._peek_next_title()
            self.queue_sub.setText(f"Después sigue la lista con \u00ab{nxt}\u00bb" if nxt else "Nada en cola")
        ql.setVisible(n > 0)
        self.queue_empty.setVisible(n == 0)
        self._queue_buttons()
        label = f"Cola ({n})" if n else "Cola"
        for b in list(getattr(self, "nav_btns", [])[4:5]) + list(getattr(self, "top_nav_btns", [])[4:5]):
            b.setText(label)

    def _queue_summary(self):
        n = len(self.user_queue)
        known = [entry_duration(e) for e in self.user_queue]
        total = sum(known)
        missing = sum(1 for d in known if d <= 0)
        txt = f"{n} canción" if n == 1 else f"{n} canciones"
        if total > 0:
            approx = "\u2265 " if missing else ""
            txt += f" \u00b7 total {approx}{fmt_long(total)}"
            cur_d = getattr(self, "_cur_dur", 0.0)
            if cur_d > 0 and 0 <= self.current_idx < len(self.entries):
                left = max(0.0, cur_d - getattr(self, "_cur_t", 0.0))
                txt += f" \u00b7 restante {approx}{fmt_long(left + total)}"
        return txt + " \u00b7 suenan antes de seguir con la lista"

    def _queue_buttons(self):
        n = len(self.user_queue)
        r = self.queue_list.currentRow()
        for b in (self.b_q_play, self.b_q_up, self.b_q_down, self.b_q_del):
            b.setVisible(n > 0)
        self.b_q_clear.setEnabled(n > 0)
        self.b_q_play.setEnabled(0 <= r < n)
        self.b_q_del.setEnabled(0 <= r < n)
        self.b_q_up.setEnabled(r > 0)
        self.b_q_down.setEnabled(0 <= r < n - 1)

    def _queue_reordered(self):
        ql = self.queue_list
        if ql.count() != len(self.user_queue):
            return
        self.user_queue = [ql.item(i).data(Qt.ItemDataRole.UserRole + 2) for i in range(ql.count())]
        self._queue_buttons()
        self.save_library()

    def _queue_context_menu(self, pos):
        it = self.queue_list.itemAt(pos)
        if not it:
            return
        row = self.queue_list.row(it)
        self.queue_list.setCurrentRow(row)
        menu = QMenu(self)
        menu.setStyleSheet(f"QMenu {{ background: {SURFACE}; color: {TEXT}; font-size: 14px; padding: 5px; }} QMenu::item:selected {{ background: {BORDER}; }}")
        a_play = menu.addAction("Reproducir ahora")
        a_del = menu.addAction("Quitar de la cola")
        entry = it.data(Qt.ItemDataRole.UserRole + 2)
        if entry:
            menu.addSeparator()
            self._add_playlist_actions(menu, [entry])
        chosen = menu.exec_(self.queue_list.mapToGlobal(pos))
        if chosen == a_play:
            self.play_queue_row(row)
        elif chosen == a_del:
            self.remove_selected_queue()

    def queue_add(self, e, front=False):
        e = {"id": e["id"], "title": e.get("title", ""), "channel": e.get("channel", ""),
             "duration": entry_duration(e)}
        if front:
            self.user_queue.insert(0, e)
        else:
            self.user_queue.append(e)
        self._render_queue(select=0 if front else len(self.user_queue) - 1)
        self.save_library()

    def remove_selected_queue(self):
        r = self.queue_list.currentRow()
        if not (0 <= r < len(self.user_queue)):
            return
        entry = self.user_queue[r]
        self._push_undo(f"quitar «{entry.get('title', '')}» de la cola",
                        {"kind": "queue", "queue": self.user_queue, "select": r})
        del self.user_queue[r]
        self._render_queue(select=r)
        self.save_library()
        self._set_state(f"Quitada de la cola: {entry.get('title', '')} · Ctrl+Z para deshacer")

    def _delete_key(self):
        if self.stack.cur == self.PAGE_LIBRARY:
            r = self.listw.currentRow()
            if r >= 0:
                self.remove_entry_from_playlist(self.view_pid, r)
        elif self.stack.cur == self.PAGE_QUEUE:
            self.remove_selected_queue()
        elif self.stack.cur == self.PAGE_HISTORY:
            self.remove_selected_history()

    def move_queue(self, delta):
        if self.stack.cur != self.PAGE_QUEUE:
            return
        r = self.queue_list.currentRow()
        t = r + delta
        if not (0 <= r < len(self.user_queue) and 0 <= t < len(self.user_queue)):
            return
        self.user_queue[r], self.user_queue[t] = self.user_queue[t], self.user_queue[r]
        self._render_queue(select=t)
        self.save_library()

    def clear_queue(self):
        if not self.user_queue:
            return
        if not ConfirmDialog.ask(
            self, "Vaciar cola",
            f"Se quitarán {len(self.user_queue)} canciones de la cola de reproducción.",
            "Vaciar",
        ):
            return
        self._push_undo("vaciar la cola", {"kind": "queue", "queue": self.user_queue, "select": 0})
        self.user_queue.clear()
        self._render_queue()
        self.save_library()
        self._set_state("Cola vaciada · Ctrl+Z para deshacer")

    def play_queue_row(self, row):
        if not (0 <= row < len(self.user_queue)):
            return
        self._play_queued(self.user_queue.pop(row))

    def _play_queued(self, e):
        self.errors = 0
        if not self.entries:
            self.entries = [e]
            self.meta = compute_meta(self.entries)
            self.current_idx = -1
            self.build_order()
            self.play_entry(0)
        else:
            self.entries.append(e)
            self.meta = compute_meta(self.entries)
            new = len(self.entries) - 1
            self.order.insert(self.pos + 1, new)
            self.play_entry(new)
        self._render_queue()

    def play_from_list(self, row):
        pl = self.playlists.get(self.view_pid)
        if not pl or not (0 <= row < len(pl["entries"])):
            return
        if self.q_pid != self.view_pid:
            self.set_queue(self.view_pid)
        self.errors = 0
        self.play_entry(row)

    def next_track(self, auto=False, skip=False):
        if self.user_queue and not (auto and self.repeat == 2 and not skip and self.current_idx >= 0):
            return self._play_queued(self.user_queue.pop(0))

        if not self.order:
            return
        if auto and self.repeat == 2 and not skip and self.current_idx >= 0:
            return self.play_entry(self.current_idx)

        p = self.pos + 1
        if p >= len(self.order):
            if auto and self.repeat == 0:
                self.player.command("stop")
                self._set_playing_ui(False)
                self._set_state("Fin de la lista")
                return
            if self.shuffle:
                import random
                random.shuffle(self.order)
            p = 0
        self.play_entry(self.order[p])

    def prev_track(self):
        if not self.order:
            return
        t = self.player.time_pos or 0
        if t > 3 and self.current_idx >= 0:
            return self.player.seek(0, "absolute")
        p = self.pos - 1 if self.pos > 0 else len(self.order) - 1
        self.play_entry(self.order[p])

    def toggle_pause(self):
        if self.current_idx < 0:
            if not self.entries and self.view_pid:
                self.set_queue(self.view_pid)
            self.next_track(auto=True)
            return
        self.player.pause = not self.player.pause
        paused = bool(self.player.pause)
        self._set_playing_ui(not paused)
        self._set_state("En pausa" if paused else "Reproduciendo")

    def toggle_shuffle(self):
        self.shuffle = not self.shuffle
        self.b_shuf.setChecked(self.shuffle)
        self.build_order()

    def cycle_repeat(self):
        self.repeat = (self.repeat + 1) % 3
        self.b_rep.setText(["Repetir", "Repetir todo", "Repetir 1"][self.repeat])
        self.b_rep.setChecked(self.repeat != 0)

    def toggle_mute(self):
        self.player.mute = not self.player.mute
        self.b_mute.setChecked(bool(self.player.mute))

    def _volume_changed(self, v):
        self.player.volume = v
        self.vol_label.setText(f"{v}%")
        for b in getattr(self, "_vol_btns", ()):
            b.set_value(v)
        vo = getattr(self, "volume_overlay", None)
        if vo is not None and vo.isVisible():
            vo.update()

    def _toggle_layer(self, name):
        """Prueba de rendimiento: oculta/muestra una capa para ver cuánto CPU cuesta."""
        w = getattr(self, name, None)
        if w is None:
            return
        w.setVisible(not w.isVisible())
        self.pl_status.setText("%s: %s" % (name, "visible" if w.isVisible() else "oculta"))
        self._place_flames()

    def toggle_diag(self):
        hub = getattr(self, "_fx_hub", None)
        if hub is not None:
            on = hub.toggle_diag()
            self.pl_status.setText("Diagnóstico " + ("activado" if on else "desactivado") + " (F12)")
        else:
            self.pl_status.setText("Modo clásico (sin GPU/QML): " + __import__("fx")._STATE.get("why", ""))

    def toggle_focus(self):
        fo = self.focus_overlay
        if fo.isVisible() and not fo._closing:
            fo.dismiss()
        elif not fo.isVisible():
            if not (0 <= self.current_idx < len(self.entries)):
                return
            fo.open()

    def _escape(self):
        vo = getattr(self, "volume_overlay", None)
        if vo is not None and vo.isVisible():
            vo.dismiss()
            return
        fo = getattr(self, "focus_overlay", None)
        if fo is not None and fo.isVisible() and not getattr(self, "settings_overlay", None).isVisible():
            fo.dismiss()
            return
        if getattr(self, "settings_overlay", None) and self.settings_overlay.isVisible():
            self.settings_overlay.hide()

    # ---------------------------------------------------------------- ajustes de audio
    def apply_pitch(self):
        n = self.semitones
        if n == 0:
            af = ""
        else:
            r = 2 ** (n / 12)
            if self.has_rubberband:
                af = (f"lavfi=[rubberband=pitch={r:.6f}:formant=preserved"
                      f":pitchq=quality:channels=together:transients=crisp]")
            else:
                try:
                    sr = int(self.player.audio_params.get("samplerate", 48000))
                except Exception:
                    sr = 48000
                af = f"lavfi=[asetrate={sr * r:.2f},aresample={sr}:resampler=soxr,atempo={1 / r:.6f}]"
        self._mpv_set("af", af)

    def set_semitones(self, n):
        n = max(-12, min(12, int(n)))
        if n == self.semitones:
            return
        self.semitones = n
        self.apply_pitch()
        self.update_tone_ui()

    def update_tone_ui(self):
        self.tone_label.setText(f"{self.semitones:+d}" if self.semitones else "0")

    def set_speed(self, s):
        s = round(max(0.5, min(2.0, float(s))) * 20) / 20
        self.speed = s
        self._mpv_set("speed", s)
        self.update_speed_ui()

    def update_speed_ui(self):
        self.speed_label.setText(f"{self.speed:.2f}×")
        v = int(round(self.speed * 100))
        if self.speed_slider.value() != v:
            self.speed_slider.blockSignals(True)
            self.speed_slider.setValue(v)
            self.speed_slider.blockSignals(False)

    def toggle_pitch_correction(self):
        self.pitch_correction = self.b_pitchfix.isChecked()
        self._mpv_set("audio_pitch_correction", self.pitch_correction)
        self._apply_eq()

    def mark_a(self):
        t = self.player.time_pos
        if t is not None:
            self.loop_a = float(t)
            self.loop_b = None if self.loop_b and self.loop_b <= self.loop_a else self.loop_b
            self._apply_loop()

    def mark_b(self):
        t = self.player.time_pos
        if t is not None:
            if self.loop_a is None:
                self.loop_a = 0.0
            if float(t) > self.loop_a:
                self.loop_b = float(t)
                self._apply_loop()

    def clear_loop(self):
        self.loop_a = self.loop_b = None
        self._apply_loop()

    def _apply_loop(self):
        try:
            self.player.ab_loop_a = self.loop_a if self.loop_a is not None else "no"
            self.player.ab_loop_b = self.loop_b if self.loop_b is not None else "no"
        except Exception as ex:
            self.np_note.setText(f"mpv: bucle no disponible: {clean_error(ex)}")
        self.update_loop_ui()

    def update_loop_ui(self):
        a, b = self.loop_a, self.loop_b
        for c in getattr(self, "controls", []):
            c.set_loop(a, b)
        if a is None:
            self.loop_label.setText("—")
            self.loop_sub.setText("marcá un tramo para repetirlo")
        elif b is None:
            self.loop_label.setText(f"A {fmt_time(a)}")
            self.loop_sub.setText("ahora marcá el final (B)")
        else:
            self.loop_label.setText(f"{fmt_time(a)} → {fmt_time(b)}")
            self.loop_sub.setText("repitiendo este tramo")

    def reset_adjustments(self):
        if self.semitones:
            self.semitones = 0
            self.apply_pitch()
        if self.speed != 1.0:
            self.speed = 1.0
            self._mpv_set("speed", 1.0)
        self.update_tone_ui()
        self.update_speed_ui()
        self.clear_loop()

    # ---------------------------------------------------------------- eventos de tiempo
    def _mark_started(self):
        self._started = True
        t = getattr(self, "_load_t", None)
        if t:
            self._load_t = None
            print(f"[stream] {self._load_vid} sonando a los {time.time() - t[0]:.1f}s (desde {t[1]})", flush=True)

    def on_time(self, t):
        self._mark_started()
        if getattr(self, "_seek_pending", 0) > 0:
            self.player.seek(self._seek_pending, "absolute")
            self._seek_pending = 0
            return

        if self.loading:
            self.loading = False
            self.errors = 0
            self._set_state("En pausa (Restaurado)" if getattr(self, "_resumed_paused", False) else "Reproduciendo")
            self._resumed_paused = False
            if self.semitones and not self.has_rubberband:
                self.apply_pitch()
        self._cur_t = t
        if not self.active:
            return
        self._apply_time(t)

    def _apply_time(self, t):
        for c in self.controls:
            c.set_time(t)
        fo = getattr(self, "focus_overlay", None)
        if fo is not None and fo.isVisible():
            fo.set_pos(t)
        dur = getattr(self, "_cur_dur", 0) or 0
        if dur > 0 and self.delegate.playing >= 0:
            fr = t / dur
            if round(fr * 300) != round(self.delegate.progress * 300):
                self.delegate.progress = fr
                try:
                    self.listw.viewport().update(self.listw.visualRect(self.listw.model().index(self.delegate.playing, 0)))
                except Exception:
                    pass
        if self.lyrics_data and self.lyrics_list.isVisible():
            self.lyrics_list.set_pos(t, self.lyrics_data)
        if self.user_queue and self.stack.cur == self.PAGE_QUEUE and int(t) != getattr(self, "_q_sec", -1):
            self._q_sec = int(t)
            self.queue_sub.setText(self._queue_summary())

        if self.lyrics_data and self.stack.cur == self.PAGE_NOW:
            idx = -1
            for i, (lt, line) in enumerate(self.lyrics_data):
                if t >= lt:
                    idx = i
            if idx >= 0 and idx != self.current_lyric_idx:
                self.current_lyric_idx = idx
                self.lyrics_list.set_active(idx)

    def on_duration(self, d):
        if d > 0:
            self._mark_started()
        for c in self.controls:
            c.set_duration(d)
        self._cur_dur = d
        fo = getattr(self, "focus_overlay", None)
        if fo is not None and fo.isVisible():
            fo.dur = float(d or 0)
        if d > 0 and 0 <= self.current_idx < len(self.entries) and entry_duration(self.entries[self.current_idx]) <= 0:
            self.entries[self.current_idx]["duration"] = d
        if self.user_queue:
            self.queue_sub.setText(self._queue_summary())

    def on_track_ended(self, kind):
        if kind == "eof":
            if getattr(self, "_pending_stream", None) or not getattr(self, "_started", True):
                return                                   # fin de la canción anterior; la nueva aún está cargando
            cur, dur = getattr(self, "_cur_t", 0) or 0, getattr(self, "_cur_dur", 0) or 0
            if dur and cur < dur - 15:                   # terminó antes de tiempo: ¿se cortó internet?
                self._check_net()
                self._eof_early = self._load_gen
                return
            self.next_track(auto=True)
        elif kind == "error":
            if getattr(self, "_pending_stream", None):      # error de la canción anterior; la nueva aún carga
                return
            self._check_net()

    # ---------------------------------------------------------------- fallos y conexión
    def _check_net(self):
        """Antes de reintentar o saltar, averiguar (sin frenar la ventana) si hay internet."""
        gen = getattr(self, "_load_gen", 0)
        threading.Thread(target=lambda: self.net_checked.emit(gen, net.online()), daemon=True).start()

    def _on_net_checked(self, gen, ok):
        if gen != getattr(self, "_load_gen", 0):
            return                                       # ya se cambió de canción
        early_end, self._eof_early = getattr(self, "_eof_early", None) == gen, None
        if not ok:
            self._go_offline()
        elif early_end:
            self.next_track(auto=True)
        else:
            self._handle_failure()

    def _handle_failure(self):
        """Hay internet pero la canción falló."""
        vid = getattr(self, "_load_vid", None)
        kind, why = net.explain(stream.errors.get(vid, ""))
        cut = getattr(self, "_cur_t", 0) or 0
        if getattr(self, "_started", False) and cut > 5 and getattr(self, "_resumed_vid", None) != vid:
            self._resumed_vid = vid                      # se cortó a la mitad: se retoma donde estaba, una vez
            stream.forget(vid)
            self._reload(vid, cut)
            return
        if kind not in ("unavailable", "age") and not getattr(self, "_started", True) and self._retry_current():
            self._arm_watchdog(18000)
            return
        self.errors += 1
        if self.errors >= 5:
            self._set_state("Varios errores seguidos. " + (why if kind != "other" else "Fijate si hay una versión nueva de VOLTONE"))
            return
        self._set_state("No se pudo reproducir" + (f": {why}" if kind in ("unavailable", "age", "limit") else "") + ". Paso a la siguiente…")
        gen = self._load_gen
        QTimer.singleShot(800, lambda: gen == self._load_gen and self.next_track(auto=True, skip=True))

    def _reload(self, vid, position):
        self.loading = True
        self._seek_pending = position
        self._load_stream(vid)

    def _go_offline(self):
        """Se queda en la misma canción y sigue sola cuando vuelve internet."""
        self._offline = (self._load_gen, self._load_vid, getattr(self, "_cur_t", 0) or 0)
        self._pending_stream = None
        self._set_state("Sin conexión. Sigo cuando vuelva internet")
        if getattr(self, "_net_timer", None) is None:
            self._net_timer = QTimer(self)
            self._net_timer.timeout.connect(self._poll_net)
        self._net_timer.start(5000)

    def _poll_net(self):
        off = getattr(self, "_offline", None)
        if not off or off[0] != self._load_gen:           # se eligió otra canción
            self._offline = None
            self._net_timer.stop()
            return
        threading.Thread(target=lambda: net.online() and self.net_back.emit(), daemon=True).start()

    def _on_net_back(self):
        off, self._offline = getattr(self, "_offline", None), None
        if getattr(self, "_net_timer", None) is not None:
            self._net_timer.stop()
        if not off or off[0] != self._load_gen:
            return
        self.errors = 0
        self._set_state("Conexión recuperada")
        self._reload(off[1], off[2])

    def start_watcher(self):
        try:
            wid = int(self.winId())
        except Exception:
            wid = None
        from config import DesktopWatcher
        self.watcher = DesktopWatcher(self.windowTitle(), wid)
        self.watcher.changed.connect(self.on_desktop_changed)
        QTimer.singleShot(1500, lambda: self._on_app_state(QGuiApplication.applicationState()))

    def on_desktop_changed(self, visible):
        self._ws_visible = bool(visible)
        self._refresh_power()

    def _on_app_state(self, state):
        self._app_active = (state == Qt.ApplicationActive)
        self._refresh_power()

    def changeEvent(self, e):
        super().changeEvent(e)
        if e.type() == QEvent.WindowStateChange:
            self._refresh_power()

    def _power_wanted(self):
        if self.isMinimized() or not self._ws_visible:
            return False
        return self._app_active or not PAUSE_UNFOCUSED

    def _refresh_power(self):
        if self._power_wanted():
            self._sleep_timer.stop()
            self.set_active(True)
        elif self.active and not self._sleep_timer.isActive():
            self._sleep_timer.start(0 if (self.isMinimized() or not self._ws_visible) else 400)

    def _maybe_sleep(self):
        if not self._power_wanted():
            self.set_active(False)

    def set_active(self, on):
        on = bool(on)
        if on == self.active:
            return
        self.active = on
        drop = getattr(self, "backdrop", None)
        if on:
            self._last_tick = time.monotonic()
            self._last_levels = None
            self.timer.start()
            if drop is not None:
                drop.wake()
            if getattr(self, "_cur_t", None) is not None and not self.loading:
                self._apply_time(self._cur_t)
        else:
            self.timer.stop()
            if self._accent_to != theme.accent:
                self._accent_anim.stop()
                theme.set_accent(self._accent_to)
                self._refresh_style()
            if drop is not None:
                drop.sleep()
        if getattr(self, "capture", None):
            self.capture.pause(not on)

    def set_particles(self, value):
        theme.particles = bool(value)
        if not theme.particles and getattr(self, "backdrop", None):
            self.backdrop.clear_particles()
        self.save_library()

    def set_splash(self, value):
        theme.splash = bool(value)
        self.save_library()

    def set_discord(self, value):
        theme.discord = bool(value)
        self.presence.enabled = theme.discord
        self.save_library()

    def _presence_tick(self):
        try:
            self.presence.enabled = bool(theme.discord)
            i = self.current_idx
            if not (0 <= i < len(self.entries)):
                self.presence.tick(None, "", "", 0, 0, False)
                self.smtc.update(None, "", "", "", 0, 0, False, time.time())
                return
            try:
                artist, title = self.meta[i]
            except Exception:
                artist, title = self.entries[i].get("channel", ""), self.entries[i].get("title", "")
            playing = not bool(getattr(self.player, "pause", True)) and not self.loading
            pos = float(getattr(self, "_cur_t", 0) or 0)
            dur = float(getattr(self, "_cur_dur", 0) or 0)
            self.presence.tick(self.entries[i]["id"], title, artist, pos, dur, playing)
            self.smtc.update(self.entries[i]["id"], title, artist, str(thumb_path(self.entries[i]["id"])), pos, dur, playing, time.time())
        except Exception:
            pass

    def set_notifications(self, value):
        theme.notifications = bool(value)
        self.save_library()

    def _start_boot(self):
        waits = self._boot_waits
        if 0 <= self.current_idx < len(self.entries):
            vid, label = self._current_track()
            if vid:
                self.search_mode = "recs_loading"
                self._rec_for = {"id": vid, "label": label}
                self.start_fetch(f"https://www.youtube.com/watch?v={vid}&list=RD{vid}", pid="rec_temp", open_after=False)
                waits.add("rec_temp")
                self.welcome.set_status(f"Buscando recomendaciones para {label}…")
                return
        bp = getattr(self, "_boot_pid", None)
        if bp:
            waits.add(bp)
            self.welcome.set_status("Cargando tu biblioteca…")
        elif not waits:
            self.welcome.set_status("Preparando tu música…")

    def _boot_step(self, pid):
        if self._boot_done or not self._boot_waits or pid not in self._boot_waits:
            return
        self._boot_waits.discard(pid)
        if not self._boot_waits:
            w = getattr(self, "welcome", None)
            if w:
                w.set_status("¡Todo listo!")
        self._try_boot_close()

    def _try_boot_close(self):
        if self._boot_done or self._boot_waits:
            return
        if time.monotonic() - self._boot_started < 0.8:
            return
        self._finish_boot()

    def _finish_boot(self):
        if self._boot_done:
            return
        self._boot_done = True
        try:
            self._ready_timer.stop()
        except Exception:
            pass
        self._boot_waits.clear()
        w = getattr(self, "welcome", None)
        if w is None or not w.isVisible():
            if w:
                w.hide()
            return
        if hasattr(w, "pop_out"):
            w.pop_out()
        eff = QGraphicsOpacityEffect(w)
        w.setGraphicsEffect(eff)
        an = QPropertyAnimation(eff, b"opacity", w)
        an.setDuration(460)
        an.setStartValue(1.0)
        an.setEndValue(0.0)
        an.setEasingCurve(QEasingCurve.Type.OutCubic)
        an.finished.connect(w.hide)
        an.start()
        self._welcome_fade = an

    def closeEvent(self, event):
        self.save_library()
        if getattr(self, "watcher", None):
            self.watcher.stop()
        if getattr(self, "backdrop", None):
            self.backdrop.sleep()
        self.capture.stop()
        self.presence.stop()
        self.smtc.close()
        self.pool.shutdown(wait=False, cancel_futures=True)
        try:
            self.player.terminate()
        except Exception:
            pass
        super().closeEvent(event)

    # ---------------------------------------------------------------- thumbnails
    def _load_thumb(self, vid):
        img = QImage(str(thumb_path(vid)))
        if img.isNull():
            return False
        self.small[vid] = make_square(img, 88, 18, not self.color_art)
        self.big.pop(vid, None)
        return True

    def _request_thumb(self, vid):
        if vid in self.small:
            return
        if have_thumb(vid):
            self._load_thumb(vid)
        else:
            try:
                self.pool.submit(self._thumb_worker, vid)
            except RuntimeError:
                pass

    def _thumb_worker(self, vid):
        if download_thumb(vid):
            self.thumb_ready.emit(vid)

    def on_thumb(self, vid):
        if not self._load_thumb(vid):
            return
        for row in self.rows_by_id.get(vid, []):
            it = self.listw.item(row)
            if it:
                it.setData(Qt.ItemDataRole.DecorationRole, self.small[vid])
        shown = self._displayed_search_pid()
        pl = self.playlists.get(shown) if self.search_mode in ("recs", "recs_loading", "search") else None
        if pl:
            for i, e in enumerate(pl["entries"]):
                if e["id"] == vid:
                    it = self.search_list.item(i)
                    if it:
                        it.setData(Qt.ItemDataRole.DecorationRole, self.small[vid])
        ql = getattr(self, "queue_list", None)
        if ql is not None:
            for i in range(ql.count()):
                it = ql.item(i)
                if it.data(Qt.ItemDataRole.UserRole + 1) == vid:
                    it.setData(Qt.ItemDataRole.DecorationRole, self.small[vid])
            ql.viewport().update()
        self.listw.viewport().update()
        self.search_list.viewport().update()
        self.refresh_playlist_list(keep_selection=True)
        if 0 <= self.current_idx < len(self.entries) and self.entries[self.current_idx]["id"] == vid:
            self.update_cover()

    # ---------------------------------------------------------------- visualización
    def _tick_viz(self):
        import numpy as np
        now = time.monotonic()
        dt = now - self._last_tick if self._last_tick else 1.0 / 60.0
        self._last_tick = now
        dt = min(0.1, max(0.001, dt))
        lv = self.capture.levels
        last = self._last_levels
        changed = last is None or bool(np.abs(lv - last).max() > 0.008)
        self._last_levels = lv.copy()
        drop = getattr(self, "backdrop", None)
        mid = float(np.mean(lv[len(lv) // 8:max(2, len(lv) // 3)])) if len(lv) else 0.0
        treb = float(np.mean(lv[max(2 * len(lv) // 3, len(lv) // 3):])) if len(lv) else 0.0
        bounce = min(1.0, treb * 1.8 + mid * 0.9) ** 0.75
        loud = float(np.mean(lv)) if len(lv) else 0.0
        self._peak = max(self._peak * 0.999, loud)
        if loud > self._hype + 0.001:
            self._hype = self._hype * 0.88 + loud * 0.12
            self._quiet = 0.0
        elif loud < max(0.03, 0.25 * self._peak):
            self._quiet += dt
            if self._quiet > 1.0:
                self._hype = max(0.0, self._hype - dt * 0.4)
        else:
            self._quiet = 0.0
            self._hype = self._hype * 0.995 + loud * 0.005
        active_particles = bool(drop and drop.has_activity)
        theme.kick = float(getattr(self.capture.beat, "kick", 0.0))
        active_dyn = bounce > 0.01 or self._hype > 0.01 or theme.kick > 0.02
        energetic = changed or active_particles or active_dyn
        if drop is not None:
            drop.set_fast(energetic)
        # Hay canción cargada o reproduciendo: mantener timer activo aunque no haya audio aún.
        has_track = 0 <= self.current_idx < len(self.entries)
        is_playing = has_track and not bool(getattr(self.player, "pause", True))
        if not energetic and not has_track:
            # Detener completamente el timer en reposo absoluto: 0 % de CPU.
            if self.timer.isActive():
                self.timer.stop()
            return
        # Reiniciar timer si estaba detenido.
        if not self.timer.isActive():
            self.timer.start(16)
        interval = ((33 if getattr(self, "headless", False) else 16) if energetic else 66)
        if self.timer.interval() != interval:
            self.timer.setInterval(interval)
        if not energetic:
            return
        lv = lv.copy()
        fo_ = getattr(self, "focus_overlay", None)
        if fo_ is not None and hasattr(fo_, "hub") and fo_.isVisible():
            # pantalla completa abierta: la capa de llamas sigue por encima y necesita el audio
            fo_.set_frame(lv, theme.kick)
            if drop is not None:
                drop.set_levels(lv)
                drop.set_hype(self._hype)
                drop.set_kick(theme.kick)
            return
        for v in (self.viz, self.viz2):
            if v.isVisible():
                v.set_levels(lv)
        if self.logo.isVisible():
            self.logo.set_levels(lv)
        if getattr(self, "cover", None) and self.cover.isVisible():
            self.cover.set_beat(bounce)
            self.cover.set_kick(theme.kick)
        if getattr(self, "lyrics_list", None) and self.lyrics_list.isVisible():
            self.lyrics_list.set_kick(theme.kick)
        fo = getattr(self, "focus_overlay", None)
        if fo is not None and fo.isVisible():
            fo.set_frame(lv, theme.kick)
        if drop is not None and drop.isVisible():
            drop.set_levels(lv)
            drop.set_hype(self._hype)
            drop.set_kick(theme.kick)
        for b in getattr(self, "_transport_plays", ()):
            if b.isVisible():
                b.update()

        now_page = getattr(self, "stack", None) is not None and self.stack.cur == self.PAGE_NOW
        if now_page and getattr(self, "cover2", None) and self.cover2.isVisible():
            pulse = max(0.0, min(1.0, bounce * 0.6 + loud * 2.0))
            self._pulse_v = self._pulse_v * 0.86 + pulse * 0.14
            self.cover2.set_pulse(self._pulse_v)
            self.cover2.set_kick(theme.kick)
            if theme.particles:
                soft_t = max(0.0, min(1.0, bounce * 0.6 + loud * 3.6))
                self._soft_frac += soft_t * 2.4
                ns = int(self._soft_frac)
                self._soft_frac -= ns
                if ns and drop is not None and drop.isVisible():
                    try:
                        root = self.centralWidget()
                        tl = self.cover2.mapTo(root, QPoint(0, 0))
                        br = self.cover2.mapTo(root, QPoint(self.cover2.width(), self.cover2.height()))
                        ox, oy = drop.pos().x(), drop.pos().y()
                        drop.add_soft(tl.x() - ox, tl.y() - oy, br.x() - ox, br.y() - oy, ns, bounce)
                    except Exception:
                        pass
        elif not now_page:
            self._pulse_v = 0.0
        for b in getattr(self, "_vol_btns", ()):
            if b.isVisible():
                b.set_levels(lv)
        vo = getattr(self, "volume_overlay", None)
        if vo is not None and vo.isVisible():
            vo.update()
        if getattr(self, "lyrics_warn", None) and self.lyrics_warn.isVisible():
            self.lyrics_warn.set_levels(lv)
            self.lyrics_warn.set_beat(bounce)
