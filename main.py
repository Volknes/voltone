#!/usr/bin/env python3
"""Punto de entrada de VOLTONE. reproductor."""
import locale
import os
import sys

locale.setlocale(locale.LC_NUMERIC, "C")

from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QFont

from config import theme
import fx
from player import Player
from widgets import build_style, make_app_icon


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    url = args[0] if args else None
    fx.prepare_app()
    app = QApplication(sys.argv)
    app.setApplicationName("reproductor")
    app.setDesktopFileName("reproductor")
    app.setWindowIcon(make_app_icon())
    font = QFont()
    font.setFamilies(["Inter", "Noto Sans", "DejaVu Sans"])
    app.setFont(font)
    app.setStyleSheet(build_style(theme.hex))
    win = Player(url)
    if "--qml" in sys.argv or os.environ.get("VOLTONE_UI", "").lower() == "qml":
        import qmlui
        win._qml_app = qmlui.run_ui(win)       # el Player queda oculto como controlador
        win.start_watcher()
        sys.exit(app.exec())
    win.show()
    win.start_watcher()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
