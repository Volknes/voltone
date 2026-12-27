#!/usr/bin/env python3
"""Punto de entrada de VOLTONE. reproductor."""
import locale
import os
import sys

locale.setlocale(locale.LC_NUMERIC, "C")

# Ejecutable sin consola (Windows): stdout/stderr no existen; los mandamos a un archivo de registro
# para poder ver los errores (carpeta de datos de VOLTONE, archivo voltone.log).
if getattr(sys, "frozen", False) and (sys.stdout is None or sys.stderr is None):
    try:
        _base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~/.cache")
        _dir = os.path.join(_base, "VOLTONE")
        os.makedirs(_dir, exist_ok=True)
        _log = open(os.path.join(_dir, "voltone.log"), "w", encoding="utf-8", buffering=1)
        sys.stdout = sys.stdout or _log
        sys.stderr = sys.stderr or _log
    except Exception:
        pass

from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QFont

from config import theme   # (debe ir antes que `player`: prepara el PATH y las DLL de mpv)
import fx
from player import Player
from tray import Tray
from widgets import build_style, make_app_icon


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    url = args[0] if args else None
    classic = "--classic" in sys.argv or os.environ.get("VOLTONE_UI", "").lower() == "classic"
    fx.prepare_app()
    app = QApplication(sys.argv)
    app.setApplicationName("VOLTONE")
    app.setDesktopFileName("reproductor")
    app.setWindowIcon(make_app_icon())
    font = QFont()
    font.setFamilies(["Inter", "Segoe UI", "Noto Sans", "DejaVu Sans"])
    app.setFont(font)
    app.setStyleSheet(build_style(theme.hex))
    win = Player(url)

    qml = None
    if not classic:
        try:
            import qmlui
            qml = qmlui.run_ui(win)        # interfaz Qt Quick; el Player queda oculto como controlador
        except Exception as exc:
            print("[voltone] no se pudo iniciar la interfaz QML, uso la clásica:", exc)
            qml = None
    if qml is not None:
        win._qml_app = qml

        def show_window():
            qml.view.showNormal()
            qml.view.raise_()
            qml.view.requestActivate()
    else:
        win.show()

        def show_window():
            win.showNormal()
            win.raise_()
            win.activateWindow()

    win.tray = Tray(win, show_window)
    win.start_watcher()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
