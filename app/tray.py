"""System tray — quick controls + native notifications."""
from __future__ import annotations

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QAction, QGuiApplication, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from app import __app_name__
from app.config.settings import get_settings
from app.core.logger import get_logger
from app.database.repositories import list_channels
from app.services.notification_service import Notification, get_notifications
from app.services.stream_engine import get_engine, start_channel, stop_channel

log = get_logger("tray")


def _make_icon() -> QIcon:
    pix = QPixmap(64, 64)
    pix.fill(0)  # transparent
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setPen(0)
    grad_color = "#a050ff"
    painter.setBrush(painter.brush())
    painter.fillRect(pix.rect(), 0)
    from PySide6.QtGui import QColor, QLinearGradient
    grad = QLinearGradient(0, 0, 64, 64)
    grad.setColorAt(0, QColor("#a050ff"))
    grad.setColorAt(1, QColor("#22d3ff"))
    painter.setBrush(grad)
    painter.drawEllipse(8, 8, 48, 48)
    painter.setBrush(QColor("#0a0a18"))
    painter.drawEllipse(22, 22, 20, 20)
    painter.end()
    return QIcon(pix)


class Tray(QObject):
    show_main = Signal()
    quit_app = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._icon = QSystemTrayIcon(_make_icon(), parent)
        self._icon.setToolTip(__app_name__)
        self._menu = QMenu()

        show = QAction("Show Window", self._menu); show.triggered.connect(self.show_main.emit)
        self._menu.addAction(show)
        self._menu.addSeparator()

        self._start_all = QAction("Start All Enabled Channels", self._menu)
        self._start_all.triggered.connect(self._on_start_all)
        self._stop_all = QAction("Stop All Channels", self._menu)
        self._stop_all.triggered.connect(self._on_stop_all)
        self._menu.addAction(self._start_all)
        self._menu.addAction(self._stop_all)

        self._channels_menu = QMenu("Channels", self._menu)
        self._menu.addMenu(self._channels_menu)
        self._refresh_channels_menu()

        self._menu.addSeparator()
        quit_action = QAction("Quit", self._menu)
        quit_action.triggered.connect(self.quit_app.emit)
        self._menu.addAction(quit_action)

        self._icon.setContextMenu(self._menu)
        self._icon.activated.connect(self._on_activated)

        get_notifications().subscribe(self._on_notification)

    def start(self) -> None:
        if QSystemTrayIcon.isSystemTrayAvailable():
            self._icon.show()
        else:
            log.info("System tray not available — skipping tray UI.")

    def stop(self) -> None:
        self._icon.hide()

    def _refresh_channels_menu(self) -> None:
        self._channels_menu.clear()
        for ch in list_channels(include_disabled=False):
            sub = QMenu(ch.name, self._channels_menu)
            start = QAction("Start", sub); start.triggered.connect(lambda _=False, cid=ch.id: start_channel(cid))
            stop = QAction("Stop", sub); stop.triggered.connect(lambda _=False, cid=ch.id: stop_channel(cid))
            sub.addAction(start); sub.addAction(stop)
            self._channels_menu.addMenu(sub)
        if self._channels_menu.isEmpty():
            self._channels_menu.addAction(QAction("(no channels configured)", self._channels_menu)).setEnabled(False)

    def _on_activated(self, reason) -> None:
        if reason == QSystemTrayIcon.DoubleClick:
            self.show_main.emit()

    def _on_start_all(self) -> None:
        for ch in list_channels(include_disabled=False):
            if not get_engine().is_running(ch.id):
                start_channel(ch.id)

    def _on_stop_all(self) -> None:
        get_engine().stop_all()

    def _on_notification(self, n: Notification) -> None:
        if not QSystemTrayIcon.supportsMessages():
            return
        if not get_settings().data.notifications_enabled:
            return
        icon = QSystemTrayIcon.Information
        if n.severity == "warning":
            icon = QSystemTrayIcon.Warning
        elif n.severity == "error":
            icon = QSystemTrayIcon.Critical
        self._icon.showMessage(n.title, n.body, icon, 4000)
