"""Guardar una canción como MP3. Convierte con el propio libmpv (no hace falta ffmpeg) y le pone la etiqueta ID3."""
import os
import shutil
import tempfile
import threading
import urllib.request
from pathlib import Path

import mpv
from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QObject, Qt, Signal
from PySide6.QtGui import QImage

import net
import stream
from yt import download_thumb, have_thumb, thumb_path


def safe_name(text):
    """Nombre de archivo válido en Windows y Linux."""
    name = "".join("_" if c in '<>:"/\\|?*' or ord(c) < 32 else c for c in text).strip(" .")
    return name[:150] or "cancion"


def _cover(vid):
    """Carátula cuadrada en JPEG (o b'')."""
    try:
        img = QImage()
        try:                               # la miniatura grande, si el video la tiene
            with urllib.request.urlopen(f"https://i.ytimg.com/vi/{vid}/maxresdefault.jpg", timeout=8) as r:
                img.loadFromData(r.read())
        except Exception:
            pass
        if img.isNull():
            if not have_thumb(vid):
                download_thumb(vid)
            img = QImage(str(thumb_path(vid)))
        if img.isNull():
            return b""
        s = min(img.width(), img.height())
        img = img.copy((img.width() - s) // 2, (img.height() - s) // 2, s, s)
        if s > 600:
            img = img.scaled(600, 600, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        data = QByteArray()
        buf = QBuffer(data)
        buf.open(QIODevice.OpenModeFlag.WriteOnly)
        img.save(buf, "JPG", 90)
        return bytes(data)
    except Exception:
        return b""


def id3_tag(title, artist, cover=b""):
    """Etiqueta ID3v2.3 con título, artista y portada: la leen Windows, el celular y cualquier reproductor."""
    def frame(name, body):
        return name.encode("ascii") + len(body).to_bytes(4, "big") + b"\0\0" + body

    frames = b""
    for name, value in (("TIT2", title), ("TPE1", artist)):
        if value:
            frames += frame(name, b"\x01" + value.encode("utf-16"))
    if cover:
        frames += frame("APIC", b"\x00image/jpeg\x00\x03\x00" + cover)
    n = len(frames)
    size = bytes(((n >> 21) & 127, (n >> 14) & 127, (n >> 7) & 127, n & 127))
    return b"ID3\x03\x00\x00" + size + frames


def convert(source, target):
    """Cualquier audio -> MP3 192 kb/s."""
    player = mpv.MPV(o=str(target), of="mp3", oac="libmp3lame", oacopts="b=192k", vid="no",
                     ytdl=False, config=False, load_scripts=False)
    try:
        player.loadfile(str(source))
        player.wait_for_playback(timeout=900)
    finally:
        player.terminate()                 # al cerrar termina de escribir el archivo
    if not Path(target).is_file() or Path(target).stat().st_size < 10_000:
        raise RuntimeError("no se pudo convertir a MP3")


def _fetch_audio(vid, folder):
    """El audio original dentro de `folder`."""
    have = stream.local(vid)
    if have:
        return shutil.copy(have, folder)
    for attempt in (0, 1):
        url, ua = stream.resolve(vid)
        path = stream.download_to(vid, url, ua, folder)
        if path:
            return path
        stream.forget(vid)                 # la dirección pudo caducar: se pide una nueva
    raise RuntimeError("no se pudo descargar el audio")


def save(vid, title, artist, target, progress=lambda text: None):
    """Bloquea hasta dejar el MP3 en `target`. Si algo falla, no toca ese archivo."""
    with tempfile.TemporaryDirectory(prefix="voltone-mp3-", ignore_cleanup_errors=True) as tmp:
        progress("Descargando…")
        source = _fetch_audio(vid, tmp)
        progress("Convirtiendo…")
        raw = Path(tmp) / "audio.mp3"
        convert(source, raw)
        data = raw.read_bytes()
        if data[:3] == b"ID3":             # se quita la etiqueta que puso el conversor
            n = (data[6] << 21) | (data[7] << 14) | (data[8] << 7) | data[9]
            data = data[10 + n:]
        final = Path(tmp) / "final.mp3"
        final.write_bytes(id3_tag(title, artist, _cover(vid)) + data)
        shutil.move(str(final), str(target))


class Mp3Saver(QObject):
    """Una descarga a la vez, en segundo plano."""
    progress = Signal(str)
    done = Signal(str)        # mensaje para mostrar

    def __init__(self):
        super().__init__()
        self.busy = False

    def start(self, vid, title, artist, target):
        if self.busy:
            return
        self.busy = True

        def run():
            try:
                save(vid, title, artist, target, self.progress.emit)
                message = "MP3 guardado: " + os.path.basename(str(target))
            except Exception as e:
                print("[mp3]", vid, e, flush=True)
                message = "No se pudo guardar el MP3: " + net.explain(e)[1][:100]
            self.busy = False
            self.done.emit(message)

        threading.Thread(target=run, daemon=True).start()
