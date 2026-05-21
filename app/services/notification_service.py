"""Cross-platform notification service.

* Always emits in-app floating notifications (Qt) via subscriber callbacks.
* Best-effort native OS notifications when available (``plyer`` is not a hard
  dependency; we fall back to PySide6's ``QSystemTrayIcon.showMessage`` from
  the tray module instead).
"""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from typing import Callable, Optional

from app.config.settings import get_settings
from app.core.logger import get_logger

log = get_logger("notifications")


@dataclass
class Notification:
    title: str
    body: str
    severity: str = "info"  # info | success | warning | error
    timestamp: float = 0.0


class NotificationService:
    def __init__(self) -> None:
        self._listeners: list[Callable[[Notification], None]] = []
        self._history: list[Notification] = []
        self._lock = threading.Lock()

    def subscribe(self, cb: Callable[[Notification], None]) -> None:
        self._listeners.append(cb)

    def unsubscribe(self, cb: Callable[[Notification], None]) -> None:
        try:
            self._listeners.remove(cb)
        except ValueError:
            pass

    def history(self) -> list[Notification]:
        with self._lock:
            return list(self._history)

    def notify(self, title: str, body: str, severity: str = "info") -> Notification:
        n = Notification(title=title, body=body, severity=severity, timestamp=time.time())
        if not get_settings().data.notifications_enabled:
            return n
        with self._lock:
            self._history.append(n)
            if len(self._history) > 200:
                self._history = self._history[-200:]
        log.info("[notify:%s] %s — %s", severity, title, body)
        for cb in list(self._listeners):
            try:
                cb(n)
            except Exception:  # noqa: BLE001
                continue
        return n


_SVC: Optional[NotificationService] = None


def get_notifications() -> NotificationService:
    global _SVC
    if _SVC is None:
        _SVC = NotificationService()
    return _SVC
