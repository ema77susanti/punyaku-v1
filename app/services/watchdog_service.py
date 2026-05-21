"""Process watchdog — keeps the streaming engine alive 24/7."""
from __future__ import annotations

import datetime as _dt
import threading
import time
from typing import Callable, Optional

from app.config.settings import get_settings
from app.core.logger import get_logger
from app.database.models import ChannelStatus
from app.database.repositories import list_channels
from app.services.stream_engine import get_engine, start_channel

log = get_logger("watchdog")


class WatchdogService:
    """Periodic healthcheck that recovers crashed streams.

    The engine itself already auto-reconnects when FFmpeg exits with an error,
    but a separate watchdog catches edge cases (engine deadlocks, OS-level
    process kills) and restarts streams that *should* be live but aren't.
    """

    def __init__(self) -> None:
        self._thread: Optional[threading.Thread] = None
        self._stop = threading.Event()
        self._listeners: list[Callable[[str], None]] = []
        self._last_tick: Optional[_dt.datetime] = None

    def subscribe(self, cb: Callable[[str], None]) -> None:
        self._listeners.append(cb)

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="watchdog", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=3)

    @property
    def last_tick(self) -> Optional[_dt.datetime]:
        return self._last_tick

    def _emit(self, msg: str) -> None:
        for cb in list(self._listeners):
            try:
                cb(msg)
            except Exception:  # noqa: BLE001
                continue

    def _run(self) -> None:
        log.info("Watchdog started.")
        while not self._stop.is_set():
            s = get_settings().data
            try:
                self._tick(s.watchdog_interval_seconds)
            except Exception as exc:  # noqa: BLE001
                log.exception("Watchdog tick failed: %s", exc)
            self._stop.wait(max(1, s.watchdog_interval_seconds))

    def _tick(self, _interval: int) -> None:
        self._last_tick = _dt.datetime.now(_dt.timezone.utc)
        engine = get_engine()
        for ch in list_channels():
            if not ch.enabled or not ch.auto_restart_on_failure:
                continue
            if ch.status not in (ChannelStatus.LIVE, ChannelStatus.STARTING, ChannelStatus.RECONNECTING):
                continue
            if engine.is_running(ch.id):
                continue
            log.warning("Watchdog: channel %s marked live but engine idle — restarting.", ch.name)
            self._emit(f"Channel {ch.name} restarting (watchdog).")
            start_channel(ch.id)


_SERVICE: Optional[WatchdogService] = None


def get_watchdog() -> WatchdogService:
    global _SERVICE
    if _SERVICE is None:
        _SERVICE = WatchdogService()
    return _SERVICE
