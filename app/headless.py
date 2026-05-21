"""Headless engine loop — runs services without the Qt UI."""
from __future__ import annotations

import signal
import threading
import time

from app.core.ffmpeg_detector import detect_status
from app.core.logger import get_logger
from app.services.analytics_service import get_analytics
from app.services.backup_service import get_backup_service
from app.services.ffmpeg_manager import ensure_ffmpeg_path_env
from app.services.network_monitor import get_monitor
from app.services.remote_server import get_remote_server
from app.services.scheduler_service import get_scheduler
from app.services.stream_engine import get_engine, start_channel
from app.services.watchdog_service import get_watchdog
from app.database.repositories import list_channels

log = get_logger("headless")


def run_headless(safe_mode: bool, enable_remote: bool) -> int:
    ensure_ffmpeg_path_env()
    status = detect_status()
    get_engine().set_available_encoders(status.encoders)
    get_monitor().start()
    get_analytics().start()
    if not safe_mode:
        get_watchdog().start()
        get_scheduler().start()
        get_backup_service().start_auto_backup()
    if enable_remote:
        get_remote_server().start()

    # Auto-start every enabled channel so headless mode begins broadcasting immediately.
    for ch in list_channels(include_disabled=False):
        log.info("Headless auto-start: %s", ch.name)
        start_channel(ch.id)

    stop = threading.Event()

    def _signal_handler(signum, _frame):  # noqa: ANN001
        log.info("Received signal %s, shutting down…", signum)
        stop.set()

    signal.signal(signal.SIGINT, _signal_handler)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, _signal_handler)

    while not stop.is_set():
        time.sleep(1.0)

    get_engine().stop_all()
    return 0
