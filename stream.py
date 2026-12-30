"""Resuelve la URL de audio de YouTube dentro del propio programa (sin lanzar yt-dlp.exe en cada canción).

Un único YoutubeDL persistente (conserva cachés de reproductor), una caché de URLs ya resueltas y precarga de
la siguiente canción: así cambiar de pista es casi instantáneo."""
import json
import os
import queue
import shutil
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import yt_dlp

from config import CACHE_DIR

_TTL = 4 * 3600          # las URLs de googlevideo caducan en ~6 h
_lock = threading.Lock()
_cache = {}              # vid -> (url, user_agent, t)
_inflight = {}           # vid -> Event
_urgent = ThreadPoolExecutor(max_workers=4, thread_name_prefix="stream-now")   # la canción que se acaba de elegir
_bg = ThreadPoolExecutor(max_workers=1, thread_name_prefix="stream-bg")         # resolver las siguientes
_dl = ThreadPoolExecutor(max_workers=1, thread_name_prefix="stream-dl")         # descargar la siguiente
# YoutubeDL ya creados: cada uno lo usa un solo hilo a la vez y después queda «caliente» para el próximo
_pool = {True: queue.LifoQueue(), False: queue.LifoQueue()}
errors = {}                               # vid -> último error al resolver
_wanted = 0                               # número del último pedido urgente
_fast_fails, _fast_off_until = 0, 0.0
_nofast = set()                           # canciones donde el cliente rápido falló


def _log(*a):
    try:
        print("[stream]", *a, flush=True)
    except Exception:
        pass
_FILE = CACHE_DIR / "urls.json"          # caché de URLs en disco (sobrevive al cerrar la app)
_AUDIO = CACHE_DIR / "audio"             # audio de la siguiente canción, ya descargado
_MAX_FILES = 12
_last_save = 0.0


def _load_disk():
    try:
        data = json.loads(_FILE.read_text("utf-8"))
        now = time.time()
        for k, v in data.items():
            if now - v[2] < _TTL:
                _cache[k] = (v[0], v[1], v[2])
    except Exception:
        pass


def _save_disk(force=False):
    global _last_save
    if not force and time.time() - _last_save < 5:
        return
    _last_save = time.time()
    try:
        _FILE.parent.mkdir(parents=True, exist_ok=True)
        with _lock:
            data = {k: list(v) for k, v in _cache.items() if time.time() - v[2] < _TTL}
        tmp = _FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(data), "utf-8")
        os.replace(tmp, _FILE)
    except Exception:
        pass


_load_disk()


def _opts(fast=False):
    rt = {}
    for name in ("deno", "node", "bun"):
        if shutil.which(name):
            rt[name] = {}
    o = {
        "format": "bestaudio/best", "quiet": True, "no_warnings": True, "skip_download": True,
        "noplaylist": True, "socket_timeout": 15, "retries": 2,
    }
    if rt:
        o["js_runtimes"] = rt
    if fast:                                   # cliente que no necesita resolver JavaScript: mucho más rápido
        o["extractor_args"] = {"youtube": {"player_client": ["android_vr"]}}
        o["socket_timeout"] = 10
        o["retries"] = 1
    return o


def _extract(vid_url, fast):
    try:
        y = _pool[fast].get_nowait()
    except queue.Empty:
        y = yt_dlp.YoutubeDL(_opts(fast))
    try:
        return y.extract_info(vid_url, download=False)
    finally:
        _pool[fast].put(y)


def cached(vid):
    with _lock:
        hit = _cache.get(vid)
    if hit and time.time() - hit[2] < _TTL:
        return hit[0], hit[1]
    return None


def resolve(vid):
    """Devuelve (url, user_agent) o lanza excepción. Bloquea; llamar desde un hilo."""
    hit = cached(vid)
    if hit:
        return hit
    with _lock:
        ev = _inflight.get(vid)
        mine = ev is None
        if mine:
            ev = _inflight[vid] = threading.Event()
    if not mine:                                   # otro hilo ya lo está resolviendo
        ev.wait(60)
        hit = cached(vid)
        if hit:
            return hit
        raise RuntimeError("no se pudo resolver")
    global _fast_fails, _fast_off_until
    try:
        t0 = time.time()
        url = ua = None
        err = None
        skip_fast = vid in _nofast or time.time() < _fast_off_until
        for fast in ([False] if skip_fast else [True, False]):
            try:
                info = _extract(f"https://www.youtube.com/watch?v={vid}", fast)
                url = info.get("url")
                if not url:
                    raise RuntimeError("sin URL de audio")
                ua = (info.get("http_headers") or {}).get("User-Agent", "")
                _log(f"{vid} resuelto en {time.time() - t0:.1f}s ({'rápido' if fast else 'normal'})")
                if fast:
                    _fast_fails = 0
                elif not skip_fast:                       # el rápido falló y el normal no
                    _fast_fails += 1
                    if _fast_fails >= 3:                  # está roto: no perder ese tiempo en cada canción
                        _fast_fails, _fast_off_until = 0, time.time() + 1800
                        _log("modo rápido desactivado por 30 min")
                break
            except Exception as e:
                err = e
                _log(f"{vid} falló ({'rápido' if fast else 'normal'}) tras {time.time() - t0:.1f}s: {str(e)[:120]}")
                url = None
        if not url:
            errors[vid] = str(err or "sin URL de audio")
            raise err or RuntimeError("sin URL de audio")
        errors.pop(vid, None)
        with _lock:
            _cache[vid] = (url, ua, time.time())
        _save_disk()
        return url, ua
    finally:
        with _lock:
            _inflight.pop(vid, None)
        ev.set()


def local(vid):
    """Ruta del audio ya descargado (o None)."""
    try:
        for f in _AUDIO.glob(vid + ".*"):
            if f.suffix != ".part" and f.stat().st_size > 50_000:
                return str(f)
    except Exception:
        pass
    return None


def forget(vid):
    _nofast.add(vid)                                   # si falló al reproducir, la próxima vez cliente normal
    with _lock:
        _cache.pop(vid, None)
    try:
        for f in _AUDIO.glob(vid + ".*"):
            f.unlink()
    except Exception:
        pass


def _download(vid, url, ua):
    """Deja el audio en la caché de audio."""
    if local(vid):
        return
    try:
        _AUDIO.mkdir(parents=True, exist_ok=True)
        old = sorted(_AUDIO.glob("*.*"), key=lambda f: f.stat().st_mtime)
        for f in old[:max(0, len(old) - _MAX_FILES + 1)]:
            f.unlink()
    except Exception:
        pass
    download_to(vid, url, ua, _AUDIO)


def download_to(vid, url, ua, folder):
    """Baja el audio por trozos (como hace yt-dlp). Devuelve la ruta del archivo, o None si falló."""
    part = None
    try:
        folder = Path(folder)
        ext = "webm"
        for e in ("mime=audio%2Fmp4", "mime=audio/mp4"):
            if e in url:
                ext = "m4a"
        part = folder / f"{vid}.{ext}.part"
        pos, chunk, total = 0, 4 << 20, None
        with open(part, "wb") as out:
            while total is None or pos < total:
                req = urllib.request.Request(url, headers={"User-Agent": ua or "Mozilla/5.0", "Range": f"bytes={pos}-{pos + chunk - 1}"})
                with urllib.request.urlopen(req, timeout=20) as r:
                    cr = r.headers.get("Content-Range", "")
                    if "/" in cr:
                        total = int(cr.rsplit("/", 1)[1])
                    data = r.read()
                if not data:
                    break
                out.write(data)
                pos += len(data)
                if total is None:
                    break
        if total is not None and pos >= total:
            os.replace(part, folder / f"{vid}.{ext}")
            return str(folder / f"{vid}.{ext}")
        part.unlink()
    except Exception as e:
        _log(f"{vid} no se pudo descargar: {str(e)[:120]}")
        try:
            part.unlink()
        except Exception:
            pass
    return None


def prefetch(vid, download=False):
    if not vid:
        return
    if cached(vid) and (not download or local(vid)):
        return

    def run():
        try:
            url, ua = resolve(vid)
            if download:
                _dl.submit(_download, vid, url, ua)       # no frena la resolución de las otras
        except Exception:
            pass
    _bg.submit(run)


def warmup():
    """Al arrancar: inicia yt-dlp y el intérprete de JS para que la primera canción real no pague ese coste."""
    def run():
        try:
            _extract("https://www.youtube.com/watch?v=jNQXAC9IVRw", True)
        except Exception:
            pass
    for _ in range(2):                                    # en hilos aparte: no hace esperar a la primera canción
        threading.Thread(target=run, daemon=True).start()


def resolve_async(vid, callback):
    """callback(vid, url, ua) en un hilo de trabajo; url == '' si falla."""
    global _wanted
    _wanted += 1
    n = _wanted

    def run():
        if n != _wanted:
            return                                        # ya se eligió otra canción: no gastar tiempo en esta
        try:
            url, ua = resolve(vid)
        except Exception:
            url, ua = "", ""
        callback(vid, url, ua)
    _urgent.submit(run)
