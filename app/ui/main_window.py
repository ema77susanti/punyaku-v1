"""Frameless main window — sidebar + stacked pages + notification overlay."""
from __future__ import annotations

from PySide6.QtCore import QPoint, QSize, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QMainWindow, QStackedWidget, QVBoxLayout, QWidget,
)

from app.config.settings import get_settings
from app.core.logger import get_logger
from app.services.notification_service import get_notifications
from app.ui.components.notification_overlay import NotificationOverlay
from app.ui.components.sidebar import Sidebar
from app.ui.components.titlebar import TitleBar
from app.ui.pages.analytics import AnalyticsPage
from app.ui.pages.api_manager import APIManagerPage
from app.ui.pages.backup import BackupPage
from app.ui.pages.channels import ChannelsPage
from app.ui.pages.dashboard import DashboardPage
from app.ui.pages.encoder import EncoderPage
from app.ui.pages.ffmpeg_page import FFmpegPage
from app.ui.pages.license_page import LicensePage
from app.ui.pages.live_manager import LiveManagerPage
from app.ui.pages.logs import LogsPage
from app.ui.pages.playlists import PlaylistsPage
from app.ui.pages.remote import RemotePage
from app.ui.pages.scheduler import SchedulerPage
from app.ui.pages.settings_page import SettingsPage
from app.ui.pages.themes import ThemesPage
from app.ui.theme import apply_theme

log = get_logger("main_window")


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("ASMR Broadcaster — 24/7 Engine")
        self.setWindowFlag(Qt.FramelessWindowHint, True)
        self.setAttribute(Qt.WA_TranslucentBackground, False)
        self.resize(1320, 820)
        self.setMinimumSize(QSize(1100, 720))

        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self.titlebar = TitleBar("ASMR Broadcaster — 24/7 Broadcasting Engine")
        self.titlebar.minimize_clicked.connect(self.showMinimized)
        self.titlebar.maximize_clicked.connect(self._toggle_maximised)
        self.titlebar.close_clicked.connect(self._handle_close)
        root.addWidget(self.titlebar)

        body = QFrame()
        body_layout = QHBoxLayout(body)
        body_layout.setContentsMargins(0, 0, 0, 0)
        body_layout.setSpacing(0)
        root.addWidget(body, 1)

        self.sidebar = Sidebar()
        self.sidebar.navigated.connect(self._navigate)
        body_layout.addWidget(self.sidebar)

        self.stack = QStackedWidget()
        body_layout.addWidget(self.stack, 1)

        self._page_keys: list[str] = []
        self._pages: dict[str, QWidget] = {}

        self._register_pages()
        self.sidebar.select("dashboard")
        self._navigate("dashboard")

        self.overlay = NotificationOverlay(self)
        get_notifications().subscribe(self.overlay.add)

    def _register_pages(self) -> None:
        # Construct each page individually so a single failure doesn't prevent
        # the rest of the UI from loading. We log per page to make hangs or
        # exceptions immediately diagnosable from the console output.
        factories: list[tuple[str, type]] = [
            ("dashboard",    DashboardPage),
            ("live_manager", LiveManagerPage),
            ("channels",     ChannelsPage),
            ("playlists",    PlaylistsPage),
            ("scheduler",    SchedulerPage),
            ("ffmpeg",       FFmpegPage),
            ("encoder",      EncoderPage),
            ("logs",         LogsPage),
            ("analytics",    AnalyticsPage),
            ("settings",     SettingsPage),
            ("api",          APIManagerPage),
            ("backup",       BackupPage),
            ("license",      LicensePage),
            ("remote",       RemotePage),
            ("themes",       ThemesPage),
        ]
        for key, ctor in factories:
            log.info("Building page: %s…", key)
            try:
                page = ctor()
            except Exception as exc:  # noqa: BLE001
                log.exception("Failed to build page %s: %s", key, exc)
                page = self._make_error_page(key, exc)
            self.stack.addWidget(page)
            self._pages[key] = page
            self._page_keys.append(key)

        settings_page = self._pages.get("settings")
        if settings_page is not None and hasattr(settings_page, "settings_saved"):
            settings_page.settings_saved = self._apply_settings_changes
        themes_page = self._pages.get("themes")
        if themes_page is not None and hasattr(themes_page, "on_theme_changed"):
            themes_page.on_theme_changed = self._apply_theme
        log.info("All %d pages registered.", len(self._pages))

    def _make_error_page(self, key: str, exc: Exception) -> QWidget:
        from PySide6.QtWidgets import QLabel
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(40, 40, 40, 40)
        title = QLabel(f"Failed to build '{key}' page")
        title.setStyleSheet("color:#ff6688; font-size:18px; font-weight:600;")
        detail = QLabel(str(exc))
        detail.setStyleSheet("color:#bbb;")
        detail.setWordWrap(True)
        v.addWidget(title)
        v.addWidget(detail)
        v.addStretch(1)
        return w

    def _navigate(self, key: str) -> None:
        if key not in self._pages:
            return
        for k, page in self._pages.items():
            if k != key and hasattr(page, "on_hide"):
                page.on_hide()
        widget = self._pages[key]
        self.stack.setCurrentWidget(widget)
        if hasattr(widget, "on_show"):
            widget.on_show()
        self.titlebar.set_title(f"ASMR Broadcaster — {getattr(widget, 'title', '')}")

    def _toggle_maximised(self) -> None:
        if self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()

    def _handle_close(self) -> None:
        if get_settings().data.minimize_to_tray_on_close:
            self.hide()
        else:
            self.close()

    def _apply_settings_changes(self, new_settings) -> None:
        app = QGuiApplication.instance()
        if app is not None:
            apply_theme(app, new_settings.theme)

    def _apply_theme(self, theme_key: str) -> None:
        app = QGuiApplication.instance()
        if app is not None:
            apply_theme(app, theme_key)
