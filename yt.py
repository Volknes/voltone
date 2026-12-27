"""Integración con yt-dlp, letras y carátulas para VOLTONE."""
import json
import os
import re
import subprocess
import sys
import threading
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import yt_dlp

from config import THUMB_DIR, clean_error


# ---------------------------------------------------------------- yt-dlp
def fetch_playlist(url):
    """Extrae metadatos de playlist/búsqueda de YouTube sin descargar."""
    is_search = url.startswith("ytsearch")
    opts = {
        "extract_flat": "in_playlist" if not is_search else True,
        "quiet": True,
        "no_warnings": True,
        "skip_download": True,
    }
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=False)
    if not info or not info.get("entries"):
        raise ValueError("No se encontraron resultados.")
    out = []
    for e in info.get("entries") or []:
        if not e or not e.get("id"):
            continue
        title = e.get("title") or e["id"]
        if title in ("[Private video]", "[Deleted video]"):
            continue
        out.append({
            "id": e["id"],
            "title": title,
            "channel": e.get("channel") or e.get("uploader") or "",
            "duration": e.get("duration") or 0,
        })
    return info.get("id") or "", info.get("title") or ("Resultados de búsqueda" if is_search else "Playlist"), out


def fetch_video(url_or_query):
    """Metadatos de una canción concreta a partir de un enlace, un ID o una búsqueda.

    Acepta `https://youtube.com/watch?v=ID`, `youtu.be/ID`, un ID suelto o texto
    libre (en ese caso busca el primer resultado). Devuelve una entrada
    {id,title,channel,duration} lista para guardar en una playlist local.
    """
    text = (url_or_query or "").strip()
    if not text:
        raise ValueError("Escribí un enlace o el nombre de una canción.")
    if re.fullmatch(r"[A-Za-z0-9_-]{11}", text):
        text = f"https://www.youtube.com/watch?v={text}"
    elif not re.match(r"https?://", text):
        text = f"ytsearch1:{text}"
    opts = {"extract_flat": True, "quiet": True, "no_warnings": True, "skip_download": True}
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(text, download=False)
    if not info:
        raise ValueError("No se encontró la canción.")
    if info.get("entries"):
        entries = [e for e in info["entries"] if e and e.get("id")]
        if not entries:
            raise ValueError("No se encontró la canción.")
        info = entries[0]
    if not info.get("id"):
        raise ValueError("No se encontró la canción.")
    title = info.get("title") or info["id"]
    if title in ("[Private video]", "[Deleted video]"):
        raise ValueError("Ese vídeo no está disponible.")
    return {
        "id": info["id"],
        "title": title,
        "channel": info.get("channel") or info.get("uploader") or "",
        "duration": info.get("duration") or 0,
    }


# ---------------------------------------------------------------- letras
def fetch_lyrics_lrclib(artist, track):
    """Obtiene letras sincronizadas de lrclib.net."""
    try:
        url = (f"https://lrclib.net/api/get?artist_name={urllib.parse.quote(artist)}"
               f"&track_name={urllib.parse.quote(track)}")
        req = urllib.request.Request(url, headers={"User-Agent": "VOLTONE/1.0"})
        with urllib.request.urlopen(req, timeout=5) as r:
            data = json.loads(r.read())
            synced = data.get("syncedLyrics")
            if not synced:
                return []
            lines = []
            for line in synced.splitlines():
                m = re.match(r'\[(\d+):(\d+(?:\.\d+)?)\]\s*(.*)', line)
                if m:
                    lines.append((int(m.group(1)) * 60 + float(m.group(2)), m.group(3).strip()))
            return lines
    except Exception:
        return []


# ---------------------------------------------------------------- carátulas
def thumb_path(vid):
    return THUMB_DIR / f"{vid}.jpg"


def have_thumb(vid):
    p = thumb_path(vid)
    return p.exists() and p.stat().st_size > 0


def download_thumb(vid):
    if have_thumb(vid):
        return True
    try:
        THUMB_DIR.mkdir(parents=True, exist_ok=True)
        req = urllib.request.Request(
            f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg", headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=10) as r:
            thumb_path(vid).write_bytes(r.read())
        return True
    except Exception:
        return False


# ---------------------------------------------------------------- notificaciones
_NOTIFY_HOOK = None


def set_notify_hook(fn):
    """La bandeja del sistema (Qt) registra aquí su función: es lo que usa Windows (avisos nativos)."""
    global _NOTIFY_HOOK
    _NOTIFY_HOOK = fn


def notify_desktop(title, body, thumb_path=None, notifications=True):
    if not notifications:
        return
    import shutil
    if _NOTIFY_HOOK is not None and not (sys.platform.startswith("linux") and shutil.which("notify-send")):
        try:
            _NOTIFY_HOOK(title, body, thumb_path)
        except Exception:
            pass
        return
    if not shutil.which("notify-send"):
        return
    cmd = ["notify-send", "-a", "VOLTONE.", title, body]
    if thumb_path and os.path.exists(thumb_path):
        cmd.extend(["-i", str(thumb_path)])

    def _run():
        try:
            with subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as p:
                try:
                    p.wait(timeout=4)
                except subprocess.TimeoutExpired:
                    p.kill()
        except Exception:
            pass

    threading.Thread(target=_run, daemon=True).start()
