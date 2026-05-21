"""Structured rotating logger used across the application."""
from __future__ import annotations

import logging
import logging.handlers
import sys
from typing import Optional

from app.config.paths import APP_DIRS

_CONFIGURED = False


class _ColorFormatter(logging.Formatter):
    """ANSI-coloured console formatter that gracefully degrades on Windows
    without a colour-capable terminal."""

    _COLORS = {
        logging.DEBUG: "\x1b[37m",
        logging.INFO: "\x1b[36m",
        logging.WARNING: "\x1b[33m",
        logging.ERROR: "\x1b[31m",
        logging.CRITICAL: "\x1b[41;97m",
    }
    _RESET = "\x1b[0m"

    def __init__(self, use_color: bool) -> None:
        super().__init__("%(asctime)s | %(levelname)-8s | %(name)-22s | %(message)s",
                         datefmt="%H:%M:%S")
        self._use_color = use_color

    def format(self, record: logging.LogRecord) -> str:  # noqa: A003
        msg = super().format(record)
        if not self._use_color:
            return msg
        return f"{self._COLORS.get(record.levelno, '')}{msg}{self._RESET}"


def configure_logging(debug: bool = False) -> None:
    """Initialise root logger handlers exactly once."""
    global _CONFIGURED
    if _CONFIGURED:
        return

    APP_DIRS.logs.mkdir(parents=True, exist_ok=True)

    root = logging.getLogger()
    root.setLevel(logging.DEBUG if debug else logging.INFO)

    # Remove default handlers.
    for h in list(root.handlers):
        root.removeHandler(h)

    use_color = sys.stdout.isatty()
    console = logging.StreamHandler(stream=sys.stdout)
    console.setFormatter(_ColorFormatter(use_color=use_color))
    console.setLevel(logging.DEBUG if debug else logging.INFO)
    root.addHandler(console)

    file_handler = logging.handlers.RotatingFileHandler(
        APP_DIRS.logs / "app.log",
        maxBytes=5 * 1024 * 1024,
        backupCount=10,
        encoding="utf-8",
    )
    file_handler.setFormatter(logging.Formatter(
        "%(asctime)s | %(levelname)-8s | %(name)-22s | %(message)s"
    ))
    file_handler.setLevel(logging.DEBUG)
    root.addHandler(file_handler)

    # Silence very noisy third-party loggers.
    for noisy in ("apscheduler", "watchdog.observers", "PIL"):
        logging.getLogger(noisy).setLevel(logging.WARNING)

    _CONFIGURED = True


def get_logger(name: Optional[str] = None) -> logging.Logger:
    if not _CONFIGURED:
        configure_logging()
    return logging.getLogger(name or "app")


class TailLogHandler(logging.Handler):
    """In-memory ring buffer used by the Logs Viewer page."""

    def __init__(self, capacity: int = 2000) -> None:
        super().__init__()
        self._buf: list[str] = []
        self._capacity = capacity
        self._listeners: list = []
        self.setFormatter(logging.Formatter(
            "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
            datefmt="%H:%M:%S",
        ))

    def emit(self, record: logging.LogRecord) -> None:
        try:
            msg = self.format(record)
        except Exception:  # noqa: BLE001
            return
        self._buf.append(msg)
        if len(self._buf) > self._capacity:
            self._buf = self._buf[-self._capacity:]
        for cb in list(self._listeners):
            try:
                cb(msg, record.levelname)
            except Exception:  # noqa: BLE001
                continue

    def snapshot(self) -> list[str]:
        return list(self._buf)

    def subscribe(self, cb) -> None:
        self._listeners.append(cb)

    def unsubscribe(self, cb) -> None:
        try:
            self._listeners.remove(cb)
        except ValueError:
            pass


_TAIL_HANDLER: TailLogHandler | None = None


def get_tail_handler() -> TailLogHandler:
    global _TAIL_HANDLER
    if _TAIL_HANDLER is None:
        _TAIL_HANDLER = TailLogHandler()
        logging.getLogger().addHandler(_TAIL_HANDLER)
    return _TAIL_HANDLER
