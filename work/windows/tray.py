"""Icono de bandeja del sistema: avisos nativos (Windows) y controles rápidos de reproducción."""
import os

from PySide6.QtCore import QObject
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from yt import set_notify_hook


class Tray(QObject):
    def __init__(self, ctl, show_window):
        super().__init__()
        self.ctl = ctl
        self.show_window = show_window
        self.ok = QSystemTrayIcon.isSystemTrayAvailable()
        if not self.ok:
            return
        app = QApplication.instance()
        self.icon = app.windowIcon()
        self.tray = QSystemTrayIcon(self.icon, self)
        self.tray.setToolTip("VOLTONE.")
        menu = QMenu()
        menu.addAction("Mostrar VOLTONE.", self.show_window)
        menu.addSeparator()
        menu.addAction("Reproducir / Pausa", ctl.toggle_pause)
        menu.addAction("Anterior", ctl.prev_track)
        menu.addAction("Siguiente", lambda: ctl.next_track())
        menu.addSeparator()
        menu.addAction("Salir", self.quit)
        self._menu = menu
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self._activated)
        self.tray.show()
        set_notify_hook(self.notify)

    def _activated(self, reason):
        if reason in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick):
            self.show_window()

    def notify(self, title, body, thumb=None):
        icon = QIcon(str(thumb)) if thumb and os.path.exists(str(thumb)) else self.icon
        self.tray.showMessage(title, body, icon, 4000)

    def quit(self):
        try:
            self.ctl.close()
        finally:
            QApplication.quit()
