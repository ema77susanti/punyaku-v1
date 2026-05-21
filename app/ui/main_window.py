"""Frameless main window — sidebar + stacked pages + notification overlay."""
from __future__ import annotations

from PySide6.QtCore import QPoint, QSize, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QMainWindow, QStackedWidget, QVBoxLayout, QWidget,
)

from app.config.settings import get_settings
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
        page_dashboard = DashboardPage()
        page_live = LiveManagerPage()
        page_channels = ChannelsPage()
        page_playlists = PlaylistsPage()
        page_scheduler = SchedulerPage()
        page_ffmpeg = FFmpegPage()
        page_encoder = EncoderPage()
        page_logs = LogsPage()
        page_analytics = AnalyticsPage()
        page_settings = SettingsPage()
        page_api = APIManagerPage()
        page_backup = BackupPage()
        page_license = LicensePage()
        page_remote = RemotePage()
        page_themes = ThemesPage()

        page_settings.settings_saved = self._apply_settings_changes
        page_themes.on_theme_changed = self._apply_theme

        ordered = [
            ("dashboard", page_dashboard),
            ("live_manager", page_live),
            ("channels", page_channels),
            ("playlists", page_playlists),
            ("scheduler", page_scheduler),
            ("ffmpeg", page_ffmpeg),
            ("encoder", page_encoder),
            ("logs", page_logs),
            ("analytics", page_analytics),
            ("settings", page_settings),
            ("api", page_api),
            ("backup", page_backup),
            ("license", page_license),
            ("remote", page_remote),
            ("themes", page_themes),
        ]
        for key, page in ordered:
            self.stack.addWidget(page)
            self._pages[key] = page
            self._page_keys.append(key)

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
