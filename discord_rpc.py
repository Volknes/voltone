"""Discord Rich Presence: muestra «Escuchando VOLTONE» con la canción actual.
Todo en un hilo propio; si Discord no está abierto o falta la librería, no hace nada y no molesta."""
import threading
import time

from config import DISCORD_APP_ID

try:
    from pypresence import Presence as _RPC
    try:
        from pypresence import ActivityType
    except Exception:
        ActivityType = None
except Exception:                      # librería no instalada
    _RPC = None
    ActivityType = None

_MIN_GAP = 4.0                         # Discord admite pocas actualizaciones por segundo
_RETRY = 15.0


class Presence(threading.Thread):
    def __init__(self):
        super().__init__(daemon=True, name="discord-rpc")
        self._ev = threading.Event()
        self._lock = threading.Lock()
        self._want = None              # None = limpiar; dict = actividad
        self._dirty = False
        self._run = True
        self._rpc = None
        self._key = None               # estado ya enviado
        self._start = 0.0
        self.enabled = True
        if _RPC and DISCORD_APP_ID:
            self.start()

    # ---- API (hilo de la interfaz)
    def tick(self, vid, title, artist, pos, dur, playing):
        """Llamar cada ~1 s. Decide si hay que reenviar (cambio de canción, pausa o salto en la barra)."""
        if not _RPC or not DISCORD_APP_ID:
            return
        if not self.enabled or not vid:
            self._set(None, None)
            return
        now = time.time()
        start = now - pos
        key = (vid, bool(playing))
        if key == self._key and (not playing or abs(start - self._start) < 3.0):
            return
        self._key, self._start = key, start
        act = {"details": (title or "VOLTONE")[:120], "state": ((artist or "") if playing else "En pausa")[:120] or "VOLTONE",
               "large_image": f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg", "large_text": title[:120] if title else "VOLTONE"}
        if playing and dur and dur > 0:
            act["start"] = int(start)
            act["end"] = int(start + dur)
        self._set(key, act)

    def _set(self, key, act):
        with self._lock:
            if act is None:
                if self._want is None and not self._dirty and self._key is None:
                    return
                self._key = None
            self._want = act
            self._dirty = True
        self._ev.set()

    def stop(self):
        self._run = False
        self._want, self._dirty = None, True
        self._ev.set()

    # ---- hilo
    def _connect(self):
        try:
            self._rpc = _RPC(DISCORD_APP_ID)
            self._rpc.connect()
            return True
        except Exception:
            self._rpc = None
            return False

    def _close(self):
        try:
            if self._rpc:
                self._rpc.clear()
                self._rpc.close()
        except Exception:
            pass
        self._rpc = None

    def run(self):
        last = 0.0
        while self._run:
            self._ev.wait(_RETRY)
            self._ev.clear()
            if not self._run:
                break
            with self._lock:
                act, dirty = self._want, self._dirty
                self._dirty = False
            if not dirty:
                continue
            if act is None:
                if self._rpc:
                    try:
                        self._rpc.clear()
                    except Exception:
                        self._rpc = None
                continue
            if self._rpc is None and not self._connect():
                with self._lock:                 # Discord cerrado: reintentar más tarde
                    if self._want is act:
                        self._dirty = True
                continue
            wait = _MIN_GAP - (time.time() - last)
            if wait > 0:
                time.sleep(wait)
                with self._lock:                 # usar lo más reciente tras la espera
                    act = self._want
                    self._dirty = False
                if act is None:
                    continue
            try:
                kw = dict(act)
                if ActivityType is not None:
                    kw["activity_type"] = ActivityType.LISTENING
                try:
                    self._rpc.update(**kw)
                except TypeError:
                    kw.pop("activity_type", None)
                    self._rpc.update(**kw)
                last = time.time()
            except Exception:
                self._rpc = None                 # se reconecta en el siguiente cambio
                with self._lock:
                    self._dirty = True
        self._close()
