"""Controles multimedia de Windows (SMTC): la canción aparece en el panel de volumen / teclas multimedia,
en la pantalla de bloqueo y en el flyout de Windows 11, con botones anterior / pausa / siguiente.
Solo Windows y solo si están instalados los paquetes winrt-*; si no, no hace nada."""
import asyncio
import os
import sys
import threading
from datetime import timedelta

from PySide6.QtCore import QObject, Signal

try:
    if sys.platform != "win32":
        raise ImportError
    from winrt.windows.foundation import Uri
    from winrt.windows.media import (MediaPlaybackStatus, MediaPlaybackType, SystemMediaTransportControlsButton as Btn,
                                     SystemMediaTransportControlsTimelineProperties)
    from winrt.windows.media.playback import MediaPlayer
    from winrt.windows.storage.streams import DataWriter, InMemoryRandomAccessStream, RandomAccessStreamReference
    OK = True
except Exception:
    OK = False


class Smtc(QObject):
    play = Signal()
    pause = Signal()
    next = Signal()
    prev = Signal()

    def __init__(self):
        super().__init__()
        self._mp = None
        self._s = None
        self._vid = None
        self._playing = None
        self._start = 0.0
        self._thumb_set = False
        if OK:
            try:
                self._mp = MediaPlayer()
                self._mp.command_manager.is_enabled = False     # solo usamos el SMTC, no reproducimos con este objeto
                s = self._s = self._mp.system_media_transport_controls
                s.is_enabled = True
                s.is_play_enabled = s.is_pause_enabled = s.is_next_enabled = s.is_previous_enabled = True
                s.add_button_pressed(self._pressed)
            except Exception:
                self._mp = self._s = None

    def _pressed(self, sender, args):                            # hilo de Windows -> señales de Qt
        b = args.button
        if b == Btn.PLAY:
            self.play.emit()
        elif b == Btn.PAUSE:
            self.pause.emit()
        elif b == Btn.NEXT:
            self.next.emit()
        elif b == Btn.PREVIOUS:
            self.prev.emit()

    def _thumb_async(self, vid, path):
        """Carga la miniatura desde memoria (más fiable que una URI de archivo) y la aplica sin bloquear la interfaz."""
        self._thumb_set = True

        async def build():
            with open(path, "rb") as f:
                data = f.read()
            ms = InMemoryRandomAccessStream()
            w = DataWriter(ms)
            w.write_bytes(data)
            await w.store_async()
            w.detach_stream()
            ms.seek(0)
            return RandomAccessStreamReference.create_from_stream(ms)

        def run():
            try:
                ref = asyncio.run(build())
                if self._vid == vid and self._s is not None:
                    du = self._s.display_updater
                    du.thumbnail = ref
                    du.update()
            except Exception as e:
                try:
                    print("[smtc] miniatura:", repr(e)[:160], flush=True)
                    if self._vid == vid and self._s is not None:        # plan B: URI de archivo
                        du = self._s.display_updater
                        du.thumbnail = RandomAccessStreamReference.create_from_uri(Uri("file:///" + path.replace("\\", "/")))
                        du.update()
                except Exception as e2:
                    print("[smtc] miniatura (plan B):", repr(e2)[:160], flush=True)
        threading.Thread(target=run, daemon=True).start()

    def update(self, vid, title, artist, thumb, pos, dur, playing, now):
        s = self._s
        if s is None:
            return
        try:
            if not vid:
                if self._vid is not None:
                    s.playback_status = MediaPlaybackStatus.STOPPED
                    s.display_updater.clear_all()
                    s.display_updater.update()
                    self._vid = self._playing = None
                return
            if vid != self._vid:
                du = s.display_updater
                du.type = MediaPlaybackType.MUSIC
                du.music_properties.title = title or ""
                du.music_properties.artist = artist or ""
                self._thumb_set = False
                du.update()
                self._vid = vid
                if thumb and os.path.exists(thumb):
                    self._thumb_async(vid, thumb)
                self._playing = None
                self._start = 0.0
            elif not self._thumb_set and thumb and os.path.exists(thumb):      # la miniatura llegó tarde
                self._thumb_async(vid, thumb)
            start = now - pos
            if playing != self._playing or (playing and abs(start - self._start) > 3.0):
                s.playback_status = MediaPlaybackStatus.PLAYING if playing else MediaPlaybackStatus.PAUSED
                if dur and dur > 0:
                    tl = SystemMediaTransportControlsTimelineProperties()
                    tl.start_time = timedelta(0)
                    tl.min_seek_time = timedelta(0)
                    tl.end_time = timedelta(seconds=dur)
                    tl.max_seek_time = timedelta(seconds=dur)
                    tl.position = timedelta(seconds=max(0.0, min(pos, dur)))
                    s.update_timeline_properties(tl)
                self._playing, self._start = playing, start
        except Exception:
            pass

    def close(self):
        try:
            if self._s is not None:
                self._s.is_enabled = False
            if self._mp is not None:
                self._mp.close()
        except Exception:
            pass
