"""QApplication factory + service bootstrap."""
from __future__ import annotations

import sys

from PySide6.QtCore import QSettings, Qt
from PySide6.QtGui import QFont, QGuiApplication
from PySide6.QtWidgets import QApplication

from app import __app_name__, __version__
from app.config.settings import get_settings
from app.core.ffmpeg_detector import detect_status
from app.core.logger import get_logger
from app.services.analytics_service import get_analytics
from app.services.backup_service import get_backup_service
from app.services.ffmpeg_manager import ensure_ffmpeg_path_env
from app.services.network_monitor import get_monitor
from app.services.notification_service import get_notifications
from app.services.remote_server import get_remote_server
from app.services.scheduler_service import get_scheduler
from app.services.stream_engine import get_engine
from app.services.watchdog_service import get_watchdog
from app.ui.dialogs.ffmpeg_install import FFmpegInstallDialog
from app.ui.main_window import MainWindow
from app.ui.theme import apply_theme

log = get_logger("app")


def _start_services(safe_mode: bool, enable_remote: bool) -> None:
    settings = get_settings().data
    log.info("Detecting FFmpeg encoders…")
    status = detect_status()
    log.info("FFmpeg installed=%s encoders=%s", status.installed, status.encoders)
    get_engine().set_available_encoders(status.encoders)
    if settings.network_monitor_enabled:
        log.info("Starting network monitor…")
        get_monitor().start()
    log.info("Starting analytics service…")
    get_analytics().start()
    if settings.watchdog_enabled and not safe_mode:
        log.info("Starting watchdog…")
        get_watchdog().start()
    if not safe_mode:
        log.info("Starting scheduler…")
        get_scheduler().start()
        log.info("Starting auto-backup loop…")
        get_backup_service().start_auto_backup()
    if enable_remote and settings.remote_enabled:
        log.info("Starting remote dashboard…")
        get_remote_server().start()
    log.info("All services started.")


def _stop_services() -> None:
    log.info("Shutting down services…")
    try:
        get_engine().stop_all()
    except Exception:  # noqa: BLE001
        pass
    for svc in (
        get_watchdog(),
        get_scheduler(),
        get_monitor(),
        get_analytics(),
        get_remote_server(),
        get_backup_service(),
    ):
        try:
            stop = getattr(svc, "stop", None) or getattr(svc, "stop_auto_backup", None)
            if callable(stop):
                stop()
        except Exception as exc:  # noqa: BLE001
            log.debug("Service stop error: %s", exc)


def run_gui(safe_mode: bool = False, enable_remote: bool = True) -> int:
    QApplication.setApplicationName(__app_name__)
    QApplication.setApplicationVersion(__version__)
    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)

    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)

    base_font = QFont("Segoe UI" if sys.platform == "win32" else "Inter", 10)
    app.setFont(base_font)

    log.info("Ensuring FFmpeg PATH environment…")
    ensure_ffmpeg_path_env()
    log.info("Applying theme…")
    apply_theme(app, get_settings().data.theme)

    # First-run: prompt to install FFmpeg if missing.
    log.info("Probing FFmpeg installation…")
    status = detect_status()
    if not status.installed:
        log.info("FFmpeg missing — opening install dialog…")
        get_notifications().notify("FFmpeg required",
                                   "Install FFmpeg to enable streaming.", "warning")
        dlg = FFmpegInstallDialog()
        dlg.exec()

    _start_services(safe_mode=safe_mode, enable_remote=enable_remote)

    log.info("Constructing main window…")
    window = MainWindow()
    log.info("Showing main window…")
    _center_on_screen(window)
    window.show()
    window.raise_()
    window.activateWindow()
    log.info("Main window visible at %sx%s pos=%s",
             window.width(), window.height(), (window.x(), window.y()))

    log.info("Starting system tray…")
    from app.tray import Tray
    tray = Tray()

    def _restore() -> None:
        window.showNormal()
        _center_on_screen(window)
        window.raise_()
        window.activateWindow()

    tray.show_main.connect(_restore)
    tray.quit_app.connect(app.quit)
    tray.start()

    get_notifications().notify("ASMR Broadcaster", f"v{__version__} ready.", "success")
    log.info("Entering Qt event loop. If you cannot see the window, look in the system tray.")
    rc = app.exec()
    _stop_services()
    return rc


def _center_on_screen(window) -> None:
    """Position *window* centered on the primary screen, clamped to a sane size."""
    try:
        screen = QGuiApplication.primaryScreen()
        if screen is None:
            return
        area = screen.availableGeometry()
        w = min(window.width() or 1320, area.width() - 80)
        h = min(window.height() or 820, area.height() - 80)
        window.resize(w, h)
        x = area.x() + (area.width() - w) // 2
        y = area.y() + (area.height() - h) // 2
        window.move(x, y)
    except Exception as exc:  # noqa: BLE001
        log.debug("Failed to center window: %s", exc)
