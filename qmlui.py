"""Interfaz 100 % Qt Quick de VOLTONE (sin widgets en pantalla).

El `Player` clásico se crea oculto y hace de controlador (reproducción, listas, red, ajustes); esta ventana
QML solo es la vista. Se activa con `VOLTONE_UI=qml ./run.sh` (o `python3 main.py --qml`).
"""
import os
import time
from pathlib import Path

import numpy as np
from PySide6.QtCore import QObject, QStandardPaths, QTimer, QUrl, Qt, Signal, Slot
from PySide6.QtGui import QWindow, QColor, QGuiApplication, QImage, QPixmap
from PySide6.QtQuick import QQuickImageProvider, QQuickView
from PySide6.QtWidgets import QFileDialog

from config import CACHE_DIR, compute_meta, theme
from fx import FxHub, _P, QML_DIR
from updates import Updater
from mp3 import Mp3Saver, safe_name
from yt import have_thumb, thumb_path


def _dur(sec):
    try:
        s = int(sec or 0)
    except Exception:
        s = 0
    return "" if s <= 0 else "%d:%02d" % (s // 60, s % 60)


class ThumbProvider(QQuickImageProvider):
    def __init__(self):
        super().__init__(QQuickImageProvider.ImageType.Image)

    def requestImage(self, id_, size, requested):
        vid = str(id_).split("?")[0]
        img = QImage()
        try:
            if have_thumb(vid):
                img.load(str(thumb_path(vid)))
                if not img.isNull():
                    img = img.scaled(280, 280, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                     Qt.TransformationMode.SmoothTransformation)
                    w, h = img.width(), img.height()
                    s = min(w, h)
                    img = img.copy((w - s) // 2, (h - s) // 2, s, s)
                    from PySide6.QtGui import QPainter, QPainterPath
                    out = QImage(s, s, QImage.Format.Format_ARGB32_Premultiplied)
                    out.fill(Qt.GlobalColor.transparent)
                    q = QPainter(out)
                    q.setRenderHint(QPainter.RenderHint.Antialiasing, True)
                    path = QPainterPath()
                    path.addRoundedRect(0, 0, s, s, s * 0.16, s * 0.16)
                    q.setClipPath(path)
                    q.drawImage(0, 0, img)
                    q.end()
                    img = out
        except Exception:
            img = QImage()
        if img.isNull():
            img = QImage(2, 2, QImage.Format.Format_ARGB32)
            img.fill(QColor(28, 28, 32))
        return img


class UiBridge(QObject):
    """Datos y acciones de la interfaz (contexto `ui` en QML)."""
    nowTitleChanged = Signal()
    nowArtistChanged = Signal()
    volumeChanged = Signal()
    shuffleChanged = Signal()
    repeatChanged = Signal()
    libraryChanged = Signal()
    viewTitleChanged = Signal()
    playlistsChanged = Signal()
    queueChanged = Signal()
    resultsChanged = Signal()
    statusChanged = Signal()
    searchStatusChanged = Signal()
    playingRowChanged = Signal()
    playingPidChanged = Signal()
    viewPidChanged = Signal()
    thumbRevChanged = Signal()
    hasTrackChanged = Signal()
    optsChanged = Signal()
    firstRunChanged = Signal()
    favMapChanged = Signal()
    nowIdChanged = Signal()
    toastShow = Signal(str)
    historyChanged = Signal()
    accentNamesChanged = Signal()
    updateChanged = Signal()
    offlineChanged = Signal()
    mp3StateChanged = Signal()

    nowTitle = _P("nowTitle", str, nowTitleChanged)
    nowArtist = _P("nowArtist", str, nowArtistChanged)
    nowId = _P("nowId", str, nowIdChanged)
    favMap = _P("favMap", "QVariantMap", favMapChanged)
    volume = _P("volume", int, volumeChanged)
    shuffle = _P("shuffle", bool, shuffleChanged)
    repeat = _P("repeat", int, repeatChanged)
    library = _P("library", "QVariantList", libraryChanged)
    viewTitle = _P("viewTitle", str, viewTitleChanged)
    playlists = _P("playlists", "QVariantList", playlistsChanged)
    queue = _P("queue", "QVariantList", queueChanged)
    results = _P("results", "QVariantList", resultsChanged)
    status = _P("status", str, statusChanged)
    searchStatus = _P("searchStatus", str, searchStatusChanged)
    playingRow = _P("playingRow", int, playingRowChanged)
    playingPid = _P("playingPid", str, playingPidChanged)
    viewPid = _P("viewPid", str, viewPidChanged)
    thumbRev = _P("thumbRev", int, thumbRevChanged)
    hasTrack = _P("hasTrack", bool, hasTrackChanged)
    opts = _P("opts", "QVariantMap", optsChanged)
    firstRun = _P("firstRun", bool, firstRunChanged)
    history = _P("history", "QVariantList", historyChanged)
    accentNames = _P("accentNames", "QVariantList", accentNamesChanged)
    update = _P("update", "QVariantMap", updateChanged)
    offline = _P("offline", bool, offlineChanged)
    mp3State = _P("mp3State", str, mp3StateChanged)

    def __init__(self, app):
        super().__init__()
        self.app = app
        self._v = {
            "nowTitle": "", "nowArtist": "", "nowId": "", "favMap": {}, "volume": 70, "shuffle": False, "repeat": 0,
            "library": [], "viewTitle": "", "playlists": [], "queue": [], "results": [],
            "status": "", "searchStatus": "", "playingRow": -1, "playingPid": "", "viewPid": "",
            "thumbRev": 0, "hasTrack": False, "opts": {}, "firstRun": False, "history": [], "accentNames": [],
            "update": {}, "mp3State": "", "offline": False,
        }
        self.filter = ""

    def _set(self, name, val):
        if self._v[name] == val:
            return
        self._v[name] = val
        getattr(self, name + "Changed").emit()

    # ---- acciones
    @Slot(str, int)
    def playFrom(self, pid, row):
        self.app.play_from(pid, row)

    @Slot(str)
    def openPlaylist(self, pid):
        self.app.ctl.open_playlist(pid)
        self.app.refresh_models(force=True)

    @Slot(str)
    def setFilter(self, text):
        self.filter = text.strip().lower()
        self.app.refresh_models(force=True)

    @Slot()
    def togglePause(self):
        self.app.ctl.toggle_pause()

    @Slot()
    def nextTrack(self):
        self.app.ctl.next_track()

    @Slot()
    def prevTrack(self):
        self.app.ctl.prev_track()

    @Slot(float)
    def seek(self, sec):
        self.app.seek(sec)

    @Slot(int)
    def seekLine(self, i):
        self.app.seek_line(i)

    @Slot(int)
    def setVolume(self, v):
        v = max(0, min(100, int(v)))
        self.app.ctl._volume_changed(v)
        self.app.ctl.volume_value = v
        self._set("volume", v)

    @Slot()
    def toggleShuffle(self):
        self.app.ctl.toggle_shuffle()

    @Slot()
    def cycleRepeat(self):
        self.app.ctl.cycle_repeat()

    @Slot(str)
    def addPlaylist(self, text):
        c = self.app.ctl
        c.link_edit.setText(text)
        c.add_playlist_from_input()

    @Slot()
    def pickCsv(self):
        self.app.ctl.import_csv_dialog()

    @Slot("QVariantList")
    def dropUrls(self, urls):
        c = self.app.ctl
        for u in urls:
            path = QUrl(str(u)).toLocalFile() if str(u).startswith("file:") else str(u)
            if path.lower().endswith(".csv"):
                c.pl_status.setText("Leyendo CSV…")
                c.b_add.setEnabled(False)
                c.start_fetch("csv:" + path, pid=None, open_after=True)
                self._set("status", "Leyendo CSV…")
                return
        if urls:
            self.addPlaylist(str(urls[0]))

    @Slot(str)
    def search(self, q):
        c = self.app.ctl
        c.search_input_yt.setText(q)
        c.do_youtube_search()

    @Slot(str, int)
    def enqueue(self, pid, row):
        pl = self.app.ctl.playlists.get(pid)
        if pl and 0 <= row < len(pl["entries"]):
            self.app.ctl.queue_add(pl["entries"][row])
            self.toastShow.emit("Añadida a la cola")
            self.app.refresh_models(force=True)

    @Slot(int)
    def removeLibraryRow(self, row):
        c = self.app.ctl
        c.remove_entry_from_playlist(c.view_pid, int(row))
        self.app.refresh_models(force=True)

    @Slot(int, int)
    def moveLibraryRow(self, row, delta):
        c = self.app.ctl
        c.move_playlist_entry(c.view_pid, int(row), int(delta))
        self.app.refresh_models(force=True)

    @Slot(str)
    def addTrackLink(self, text):
        c = self.app.ctl
        c.add_track_from_link(text, c.view_pid)
        self.app.refresh_models(force=True)

    @Slot(str, str)
    def addToPlaylist(self, target_pid, vid):
        c = self.app.ctl
        e = c.find_entry(vid)
        if e and c.add_entries_to_playlist(target_pid, [e]):
            self.app.refresh_models(force=True)

    @Slot()
    def newPlaylist(self):
        c = self.app.ctl
        n = sum(1 for p in c.playlists.values() if p.get("local")) + 1
        c.create_local_playlist(f"Playlist local {n}", open_=False)
        self.app.refresh_models(force=True)

    @Slot(str, str)
    def renamePlaylist(self, pid, title):
        if pid and (title or "").strip():
            self.app.ctl.rename_playlist(pid, title)
            self.app.refresh_models(force=True)

    @Slot(int)
    def playQueue(self, row):
        c = self.app.ctl
        if 0 <= row < len(c.user_queue):
            e = c.user_queue.pop(row)
            c._play_queued(e)
            self.app.refresh_models(force=True)

    @Slot(int)
    def removeQueue(self, row):
        c = self.app.ctl
        if 0 <= row < len(c.user_queue):
            c.user_queue.pop(row)
            c.save_library()
            self.app.refresh_models(force=True)

    @Slot(str)
    def removeHistoryId(self, vid):
        c = self.app.ctl
        c._push_undo("quitar una canción del historial", {"kind": "history", "history": c._history()})
        c._saved["history"] = [h for h in c._history() if h.get("id") != vid]
        c._persist_saved()
        try:
            c._render_history()
        except Exception:
            pass
        self.app.refresh_models(force=True)

    @Slot()
    def clearQueue(self):
        self.app.ctl.user_queue.clear()
        self.app.ctl.save_library()
        self.app.refresh_models(force=True)

    @Slot()
    def toggleFavNow(self):
        c = self.app.ctl
        i = c.current_idx
        if 0 <= i < len(c.entries):
            self._fav(c.entries[i])

    @Slot(str)
    def toggleFav(self, vid):
        e = self.app.ctl.find_entry(vid)
        if e:
            self._fav(e)

    def _fav(self, entry):
        added = self.app.ctl.toggle_favorite(entry)
        if added is not None:
            self.toastShow.emit(("♥  Añadida a «Me gusta»" if added else "Quitada de «Me gusta»"))
        self.app.refresh_models(force=True)

    @Slot(str, result="QVariantList")
    def searchAll(self, q):
        toks = [t for t in q.lower().split() if t]
        out = []
        if not toks:
            return out
        for pid, pl in self.app.ctl.playlists.items():
            if pid in ("search_temp", "rec_temp"):
                continue
            for i, e in enumerate(pl.get("entries", [])):
                hay = f"{e.get('title', '')} {e.get('channel', '')}".lower()
                if all(t in hay for t in toks):
                    out.append({"pid": pid, "i": i, "title": e.get("title", ""), "artist": e.get("channel", "")})
                    if len(out) >= 14:
                        return out
        return out

    @Slot(str)
    def toast(self, text):
        self.toastShow.emit(text)

    @Slot(str)
    def hoverResolve(self, vid):
        import stream
        stream.prefetch(vid)

    @Slot(str)
    def needThumb(self, vid):
        self.app.need_thumb(vid)

    @Slot()
    def openClassic(self):
        c = self.app.ctl
        c.show()
        c.raise_()
        c.activateWindow()

    @Slot(str, bool)
    def setOpt(self, name, on):
        c = self.app.ctl
        fn = {"particles": c.set_particles, "splash": c.set_splash, "dynamic": c.set_dynamic,
              "colorArt": c.set_color_art, "notifications": c.set_notifications,
              "keepSettings": c.set_keep_settings, "discord": c.set_discord}.get(name)
        if fn:
            fn(bool(on))
        self.app.refresh_opts()

    @Slot(str)
    def setAccent(self, name):
        self.app.ctl.set_accent_preset(name)
        self.app.refresh_opts()

    @Slot(int)
    def setAlpha(self, v):
        c = self.app.ctl
        v = max(70, min(100, int(v)))
        try:
            c.set_window_opacity(v)
        except Exception:
            pass
        theme.window_alpha = v
        self.app.fx._set("winOpacity", v / 100.0)
        self.app.refresh_opts()

    @Slot(int)
    def setSleep(self, minutes):
        self.app.ctl.set_sleep_timer(int(minutes))

    @Slot(str)
    def setEq(self, name):
        self.app.ctl.set_eq_preset(name)

    @Slot(int)
    def setSemitones(self, n):
        self.app.ctl.set_semitones(int(n))
        self.app.refresh_opts()

    @Slot(float)
    def setSpeed(self, v):
        self.app.ctl.set_speed(float(v))
        self.app.refresh_opts()

    @Slot()
    def markA(self):
        self.app.ctl.mark_a(); self.app.refresh_opts()

    @Slot()
    def markB(self):
        self.app.ctl.mark_b(); self.app.refresh_opts()

    @Slot()
    def clearLoop(self):
        self.app.ctl.clear_loop(); self.app.refresh_opts()

    @Slot()
    def togglePitchFix(self):
        c = self.app.ctl
        c.b_pitchfix.setChecked(not c.pitch_correction)
        c.toggle_pitch_correction()
        self.app.refresh_opts()

    @Slot()
    def toggleMute(self):
        c = self.app.ctl
        c.toggle_mute()
        self.app.refresh_opts()

    @Slot()
    def refreshView(self):
        self.app.ctl.refresh_view_playlist()

    def _select_pl(self, pid):
        from PySide6.QtCore import Qt as _Qt
        c = self.app.ctl
        for i in range(c.pl_list.count()):
            if c.pl_list.item(i).data(_Qt.ItemDataRole.UserRole) == pid:
                c.pl_list.setCurrentRow(i)
                return True
        return False

    @Slot(str)
    def refreshPlaylist(self, pid):
        if self._select_pl(pid):
            self.app.ctl.refresh_selected_playlist()

    @Slot(str)
    def deletePlaylist(self, pid):
        if self._select_pl(pid):
            self.app.ctl.delete_selected_playlist()
            self.app.refresh_models(force=True)

    @Slot(int, int)
    def moveQueue(self, row, delta):
        c = self.app.ctl
        j = row + delta
        if 0 <= row < len(c.user_queue) and 0 <= j < len(c.user_queue):
            c.user_queue[row], c.user_queue[j] = c.user_queue[j], c.user_queue[row]
            c.save_library()
            self.app.refresh_models(force=True)

    @Slot()
    def resetSettings(self):
        self.app.ctl.reset_settings()
        self.app.refresh_opts()

    @Slot(int)
    def playHistory(self, row):
        h = self.app.ctl._history()
        if 0 <= row < len(h):
            e = h[row]
            self.app.ctl.errors = 0
            self.app.ctl._play_queued({"id": e["id"], "title": e.get("title", ""), "channel": e.get("channel", ""),
                                       "duration": e.get("duration", 0)})

    @Slot()
    def clearHistory(self):
        self.app.ctl._saved["history"] = []
        self.app.ctl._persist_saved()
        self.app.refresh_models(force=True)

    @Slot()
    def updateAccept(self):
        self.app.update_accept()

    @Slot()
    def updateDismiss(self):
        self.app.ui._set("update", {})

    @Slot()
    def saveMp3(self):
        self.app.save_mp3()

    @Slot()
    def toggleDiag(self):
        self.app.hub.toggle_diag()

    @Slot()
    def quit(self):
        self.app.ctl.close()
        QGuiApplication.quit()


class QmlApp(QObject):
    def __init__(self, ctl):
        super().__init__()
        self.ctl = ctl
        self.hub = FxHub(ctl)
        self.hub.layers_visible = lambda: True       # el fundido de portada siempre se anima
        self.fx = self.hub.bridge
        self.ui = UiBridge(self)
        self._times = []
        self._lines_id = None
        self._track = None
        self._sig = {}
        self._last_lv_t = 0.0
        self._slow = 0.0
        self._last_pos = -1.0
        self.view = QQuickView()
        eng = self.view.engine()
        eng.addImageProvider("cover", self.hub._provider_cls(self.hub.store))
        eng.addImageProvider("thumb", ThumbProvider())
        ctx = self.view.rootContext()
        ctx.setContextProperty("fx", self.fx)
        ctx.setContextProperty("ui", self.ui)
        self.ui._v["firstRun"] = not ctl.playlists
        self.view.setResizeMode(QQuickView.ResizeMode.SizeRootObjectToView)
        self.view.setColor(QColor(0, 0, 0))
        self.view.setTitle("VOLTONE.")
        self.view.setMinimumSize(self.view.size().expandedTo(self.view.minimumSize()))
        self.view.setSource(QUrl.fromLocalFile(str(QML_DIR / "App.qml")))
        self.ok = self.view.status() != QQuickView.Status.Error
        if not self.ok:
            for e in self.view.errors():
                print("[qml]", e.toString())
        self.view.resize(1300, 750)
        self.view.setMinimumSize(self.view.size().__class__(820, 520))
        icon = QGuiApplication.windowIcon()
        if not icon.isNull():
            self.view.setIcon(icon)
        # señales del controlador
        ctl.thumb_ready.connect(lambda _v: self.ui._set("thumbRev", self.ui._v["thumbRev"] + 1))
        self.fx.sigTogglePause.connect(ctl.toggle_pause)
        self.fx.sigNext.connect(lambda: ctl.next_track())
        self.fx.sigPrev.connect(ctl.prev_track)
        self.fx.sigSeek.connect(self.seek)
        self.fx.sigSeekLine.connect(self.seek_line)
        self.view.closing.connect(lambda _e: ctl.close())
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll)
        self.timer.start(33)
        self.refresh_models(force=True)
        self.refresh_opts()
        self.mp3 = Mp3Saver()
        self.mp3.progress.connect(lambda text: self.ui._set("mp3State", text))
        self.mp3.done.connect(self._mp3_done)
        # aviso de versión nueva: unos segundos después de abrir, para no frenar el arranque
        self.updater = Updater()
        self.updater.found.connect(lambda info: self._update_set(state="ask", **info))
        self.updater.progress.connect(lambda n: self._update_set(state="downloading", progress=n))
        self.updater.failed.connect(lambda msg: self._update_set(state="error", error=msg))
        self.updater.ready.connect(self.ui.quit)
        QTimer.singleShot(4000, self.updater.check)

    def save_mp3(self):
        """Pregunta dónde guardar la canción actual y la convierte en segundo plano."""
        vid, title, artist = self.ui._v["nowId"], self.ui._v["nowTitle"], self.ui._v["nowArtist"]
        if not vid or self.mp3.busy:
            return
        memo = CACHE_DIR / "mp3_folder.txt"
        try:
            folder = Path(memo.read_text("utf-8"))
        except Exception:
            folder = Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.MusicLocation) or Path.home())
        if not folder.is_dir():
            folder = Path.home()
        name = safe_name(f"{artist} - {title}" if artist else title) + ".mp3"
        target, _ = QFileDialog.getSaveFileName(None, "Guardar como MP3", str(folder / name), "Audio MP3 (*.mp3)")
        if not target or self.mp3.busy:
            return
        if not target.lower().endswith(".mp3"):
            target += ".mp3"
        try:
            CACHE_DIR.mkdir(parents=True, exist_ok=True)
            memo.write_text(str(Path(target).parent), "utf-8")
        except Exception:
            pass
        self.ui._set("mp3State", "Descargando…")
        self.mp3.start(vid, title, artist, target)

    def _mp3_done(self, message):
        self.ui._set("mp3State", "")
        self.ui.toastShow.emit(message)

    def _update_set(self, **kw):
        self.ui._set("update", dict(self.ui._v["update"], **kw))

    def update_accept(self):
        if self.ui._v["update"].get("canInstall"):
            self._update_set(state="downloading", progress=0)
            self.updater.install()
        else:
            self.updater.open_page()
            self.ui._set("update", {})

    def show(self):
        self.view.show()

    # ---- acciones
    def play_from(self, pid, row):
        c = self.ctl
        pl = c.playlists.get(pid)
        if not pl or not (0 <= row < len(pl["entries"])):
            return
        if c.q_pid != pid:
            c.set_queue(pid)
        c.errors = 0
        c.play_entry(row)

    def seek(self, sec):
        try:
            self.ctl.player.seek(float(sec), "absolute")
        except Exception:
            pass

    def seek_line(self, i):
        if 0 <= i < len(self._times):
            self.seek(self._times[i])

    def need_thumb(self, vid):
        try:
            if vid and not have_thumb(vid):
                self.ctl._request_thumb(vid)
        except Exception:
            pass

    # ---- modelos
    def _rows(self, entries, flt=""):
        meta = compute_meta(entries)
        out = []
        for i, (e, m) in enumerate(zip(entries, meta)):
            artist, title = m
            if flt and flt not in (artist + " " + title).lower():
                continue
            out.append({"i": i, "id": e.get("id", ""), "title": title, "artist": artist,
                        "dur": _dur(e.get("duration"))})
        return out

    def refresh_opts(self):
        c = self.ctl
        try:
            from config import ACCENT_PRESETS
            names = list(ACCENT_PRESETS.keys())
            self.ui._set("accentNames", [{"name": n, "color": QColor(ACCENT_PRESETS[n]).name()} for n in names])
        except Exception:
            pass
        self.ui._set("opts", {
            "particles": bool(theme.particles), "splash": bool(theme.splash), "dynamic": bool(theme.dynamic),
            "colorArt": bool(c.color_art), "notifications": bool(theme.notifications), "discord": bool(theme.discord),
            "keepSettings": bool(getattr(c, "keep_settings", False)), "accent": str(theme.accent_name),
            "alpha": int(theme.window_alpha), "semitones": int(getattr(c, "semitones", 0)),
            "speed": float(getattr(c, "speed", 1.0)),
            "pitchFix": bool(getattr(c, "pitch_correction", True)),
            "loopA": -1.0 if getattr(c, "loop_a", None) is None else float(c.loop_a),
            "loopB": -1.0 if getattr(c, "loop_b", None) is None else float(c.loop_b),
            "muted": bool(getattr(c.player, "mute", False)),
        })

    def refresh_models(self, force=False):
        c, u = self.ctl, self.ui
        vp = c.view_pid or ""
        view = c.playlists.get(vp) if vp else None
        sig = (vp, len(view["entries"]) if view else -1, int(view.get("rev", 0)) if view else -1, u.filter)
        if force or sig != self._sig.get("lib"):
            self._sig["lib"] = sig
            u._set("viewPid", vp)
            u._set("viewTitle", view["title"] if view else "")
            u._set("library", self._rows(view["entries"], u.filter) if view else [])
        fp = c.playlists.get(c.FAV_PID)
        fsig = (len(fp["entries"]), int(fp.get("rev", 0))) if fp else (0, 0)
        if force or fsig != self._sig.get("fav"):
            self._sig["fav"] = fsig
            u._set("favMap", {e["id"]: True for e in fp["entries"] if e.get("id")} if fp else {})
        pls = [(pid, p["title"], len(p["entries"]), bool(p.get("local")), bool(p.get("edited")),
                (p["entries"][0]["id"] if p["entries"] else ""))
               for pid, p in c.playlists.items() if pid not in ("search_temp", "rec_temp")]
        if force or pls != self._sig.get("pls"):
            self._sig["pls"] = pls
            u._set("playlists", [{"pid": a, "title": b, "count": n, "local": l, "edited": e, "thumb": t}
                                 for a, b, n, l, e, t in pls])
            for a, b, n, l, e, t in pls:
                if t:
                    self.need_thumb(t)
        res = c.playlists.get("search_temp")
        # mientras se busca no se muestran los resultados anteriores
        if c.search_mode == "search" and not c.b_do_search.isEnabled():
            res = None
        rsig = tuple(e["id"] for e in res["entries"]) if res else ()     # no basta con la cantidad
        if force or rsig != self._sig.get("res"):
            self._sig["res"] = rsig
            u._set("results", self._rows(res["entries"]) if res else [])
        hist = c._history()
        hsig = [h.get("id") for h in hist]
        if force or hsig != self._sig.get("h"):
            self._sig["h"] = hsig
            self.ui._set("history", self._rows(hist))
        qsig = [e.get("id") for e in c.user_queue]
        if force or qsig != self._sig.get("q"):
            self._sig["q"] = qsig
            u._set("queue", self._rows(c.user_queue))

    # ---- sincronización
    def _sync_track(self):
        c, b = self.ctl, self.fx
        idx = c.current_idx
        ok = 0 <= idx < len(c.entries)
        key = (c.entries[idx]["id"], c.q_pid) if ok else None
        if key == self._track:
            return
        self._track = key
        self.ui._set("hasTrack", ok)
        if not ok:
            return
        try:
            artist, title = c.meta[idx]
        except Exception:
            artist, title = c.entries[idx].get("channel", ""), c.entries[idx].get("title", "")
        self.ui._set("nowTitle", title)
        self.ui._set("nowArtist", artist)
        self.ui._set("nowId", c.entries[idx]["id"])
        b._set("fsTitle", title)
        b._set("fsArtist", artist)
        b._set("lineIdx", -1)
        b._set("lineFrac", 0.0)
        b._set("lines", [])
        self._times = []
        self._lines_id = None
        vid = c.entries[idx]["id"]
        try:
            from widgets import make_square, placeholder
            pm = c.big.get(vid)
            if pm is None and have_thumb(vid):
                pm = make_square(QImage(str(thumb_path(vid))), 640, 22, not c.color_art)
                if pm:
                    c.big[vid] = pm
            pm = pm or placeholder(640, 22)
            self.hub.set_cover(pm)
            b._set("fsCover", b._v["cover"])
        except Exception as exc:
            print("[qmlui] portada:", exc)
        self.ui._set("playingPid", c.q_pid or "")

    def _sync_lyrics(self):
        data = getattr(self.ctl, "lyrics_data", None)
        if id(data) == self._lines_id:
            return
        self._lines_id = id(data)
        data = list(data or [])
        self._times = [float(t) for t, _ in data]
        self.fx._set("lines", [(txt.strip() or "♪") for _, txt in data])
        self.fx._set("lineIdx", -1)

    def _sync_pos(self):
        c, b = self.ctl, self.fx
        t = float(getattr(c, "_cur_t", 0) or 0)
        if abs(t - self._last_pos) >= 0.04:
            self._last_pos = t
            b._set("pos", t)
        b._set("dur", float(getattr(c, "_cur_dur", 0) or 0))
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

    def poll(self):
        c, b, u = self.ctl, self.fx, self.ui
        vis = self.view.isVisible() and self.view.visibility() not in (QWindow.Visibility.Minimized, QWindow.Visibility.Hidden)
        now = time.monotonic()
        playing = bool(c.current_idx >= 0 and not getattr(c.player, "pause", True))
        # ahorro: oculta/minimizada = sin FFT ni repintado; en pausa = sondeo lento y sin captura de audio
        want_audio = vis and playing
        if want_audio != getattr(self, "_audio_on", None):
            self._audio_on = want_audio
            try:
                c.capture.pause(not want_audio)
            except Exception:
                pass
        step = 33 if want_audio else (80 if vis else 500)
        if step != getattr(self, "_step", 0):
            self._step = step
            self.timer.setInterval(step)
            if vis and getattr(self, "_was_hidden", False):
                self.refresh_models(force=True)
        if (not vis) != getattr(c, "_ui_hidden", False):
            c._ui_hidden = not vis
            c._refresh_power()
        self._was_hidden = not vis
        if not vis:
            b._set("awake", False)
            b._set("playing", playing)
            return
        b._set("playing", playing)
        b._set("awake", True)
        # audio / ritmo
        try:
            lv = c.capture.levels
            kick = float(getattr(c.capture.beat, "kick", 0.0))
        except Exception:
            lv, kick = None, 0.0
        if playing and lv is not None and len(lv):
            lv = np.asarray(lv, dtype=float)
            self.hub.on_levels(lv)
            self.hub._hype_t = max(0.0, min(1.0, float(getattr(c, "_hype", 0.0))))
            prev = b._v["kick"]
            kick = max(0.0, min(1.0, kick))
            if kick != prev:
                b._set("kick", kick)
                self.hub.touch()
                if kick > 0.45 >= prev:
                    b.kickHit.emit(kick)
            if now - self._last_lv_t >= 0.030:
                self._last_lv_t = now
                n, ln = 48, len(lv)
                cur = b._v["levels"]
                b._set("levels", [round(max(float(lv[min(ln - 1, i * ln // n)]),
                                            cur[i] * 0.78 + float(lv[min(ln - 1, i * ln // n)]) * 0.22), 3) for i in range(n)])
        elif b._v["kick"] > 0:
            b._set("kick", 0.0)
        b._set("fast", playing)
        b._set("particlesOn", bool(theme.particles))
        self._sync_track()
        self._sync_lyrics()
        self._sync_pos()
        # cosas lentas
        if now - self._slow > 0.25:
            self._slow = now
            u._set("shuffle", bool(c.shuffle))
            u._set("repeat", int(c.repeat))
            vol = getattr(c.player, "volume", None)
            if isinstance(vol, (int, float)):
                u._set("volume", int(vol))
            u._set("playingRow", c.current_idx if c.q_pid == c.view_pid else (c.current_idx if c.q_pid else -1))
            u._set("playingPid", c.q_pid or "")
            st = c.pl_status.text() if hasattr(c, "pl_status") else ""
            u._set("status", st)
            if st and st != getattr(self, "_last_pl", ""):
                u.toastShow.emit(st)
            self._last_pl = st
            sx = str(getattr(c, "state_text", "") or "")
            if sx != getattr(self, "_last_sx", "") and sx.startswith(("No se pudo", "Tarda", "Varios errores", "Conexión")):
                u.toastShow.emit(sx)
            self._last_sx = sx
            u._set("offline", bool(getattr(c, "_offline", None)))
            u._set("searchStatus", c.search_status.text() if hasattr(c, "search_status") else "")
            self.refresh_models()
            self.refresh_opts()


def run_ui(ctl):
    """Muestra la interfaz QML con `ctl` (Player oculto) como controlador."""
    # el controlador no se muestra; que no se duerma por estar oculto
    ctl.headless = True
    ctl._ui_hidden = False
    ctl._power_wanted = lambda: not ctl._ui_hidden
    ctl.set_active(True)
    app = QmlApp(ctl)
    if not app.ok:
        return None
    app.show()
    return app
