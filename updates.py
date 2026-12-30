"""Aviso de versiones nuevas (GitHub Releases) y actualización de la app empaquetada para Windows."""
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import urllib.request
import webbrowser
import zipfile
from pathlib import Path

from PySide6.QtCore import QObject, Signal

from config import CACHE_DIR, FROZEN, IS_WIN, VERSION

API = "https://api.github.com/repos/Volknes/voltone/releases/latest"
PAGE = "https://github.com/Volknes/voltone/releases/latest"
ASSET = "VOLTONE-windows-x86_64.zip"

# Espera a que la app se cierre, copia los archivos nuevos encima (no borra nada) y la vuelve a abrir.
# Las rutas van por variables de entorno para que las tildes no den problemas.
_BAT = r"""@echo off
set /a n=0
:wait
%SystemRoot%\System32\tasklist.exe /FI "PID eq %VT_PID%" /NH 2>nul | %SystemRoot%\System32\find.exe "%VT_PID%" >nul || goto copy
set /a n+=1
if %n% GEQ 30 %SystemRoot%\System32\taskkill.exe /F /PID %VT_PID% >nul 2>&1
%SystemRoot%\System32\ping.exe -n 2 127.0.0.1 >nul
goto wait
:copy
%SystemRoot%\System32\robocopy.exe "%VT_SRC%" "%VT_DST%" /E /R:5 /W:1 > "%VT_LOG%"
start "" "%VT_EXE%"
"""


def _num(version):
    n = [int(x) for x in re.findall(r"\d+", str(version))[:3]]
    return tuple(n + [0] * (3 - len(n)))


def _writable(folder):
    try:
        with tempfile.TemporaryFile(dir=folder):
            return True
    except Exception:
        return False


def _open(url, timeout):
    return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "VOLTONE/" + VERSION}), timeout=timeout)


class Updater(QObject):
    found = Signal(dict)
    progress = Signal(int)
    failed = Signal(str)
    ready = Signal()          # descargada: hay que cerrar la app para que se instale

    def __init__(self):
        super().__init__()
        self._asset = None
        self._busy = False

    def check(self):
        threading.Thread(target=self._check, daemon=True).start()

    def _check(self):
        try:
            with _open(API, 10) as r:
                data = json.load(r)
            tag = data.get("tag_name") or ""
            if _num(tag) <= _num(VERSION):
                return
            self._asset = next((a for a in data.get("assets") or [] if a.get("name") == ASSET), None)
            # solo el .exe de Windows se reemplaza solo; desde el código fuente se abre la página
            can = bool(IS_WIN and FROZEN and self._asset and _writable(Path(sys.executable).parent))
            self.found.emit({"version": tag.lstrip("vV"), "current": VERSION, "canInstall": can})
        except Exception as e:                 # sin internet o sin respuesta: no molestar
            print("[update] no se pudo comprobar:", e, flush=True)

    def open_page(self):
        webbrowser.open(PAGE)

    def install(self):
        if self._busy:
            return
        self._busy = True
        threading.Thread(target=self._install, daemon=True).start()

    def _install(self):
        try:
            a = self._asset
            tmp = Path(tempfile.mkdtemp(prefix="voltone-update-"))
            zpath, total, done, last, sha = tmp / ASSET, int(a.get("size") or 0), 0, -1, hashlib.sha256()
            with _open(a["browser_download_url"], 30) as r, open(zpath, "wb") as out:
                while True:
                    chunk = r.read(1 << 18)
                    if not chunk:
                        break
                    out.write(chunk)
                    sha.update(chunk)
                    done += len(chunk)
                    pct = int(done * 100 / total) if total else 0
                    if pct != last:
                        last = pct
                        self.progress.emit(min(100, pct))
            digest = str(a.get("digest") or "")
            if (total and done != total) or (digest.startswith("sha256:") and digest[7:] != sha.hexdigest()):
                raise RuntimeError("la descarga llegó incompleta o dañada")
            with zipfile.ZipFile(zpath) as z:
                z.extractall(tmp / "new")
            src = tmp / "new" / "VOLTONE"
            if not (src / "VOLTONE.exe").is_file():
                raise RuntimeError("el archivo descargado no trae VOLTONE.exe")
            bat = tmp / "update.bat"
            bat.write_text(_BAT, encoding="ascii", newline="\r\n")
            CACHE_DIR.mkdir(parents=True, exist_ok=True)
            env = dict(os.environ, VT_PID=str(os.getpid()), VT_SRC=str(src), VT_DST=str(Path(sys.executable).parent),
                       VT_EXE=sys.executable, VT_LOG=str(CACHE_DIR / "update.log"), PYINSTALLER_RESET_ENVIRONMENT="1")
            subprocess.Popen(["cmd", "/c", str(bat)], env=env, cwd=str(tmp), close_fds=True,
                             creationflags=subprocess.CREATE_NO_WINDOW)
            self.ready.emit()
        except Exception as e:
            self._busy = False
            self.failed.emit(str(e)[:200])
