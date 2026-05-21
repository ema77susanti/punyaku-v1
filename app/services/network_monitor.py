"""Internet connectivity + bandwidth monitor.

Emits notifications when connectivity drops and exposes a snapshot of the
last network throughput numbers for the dashboard.
"""
from __future__ import annotations

import socket
import threading
import time
from dataclasses import dataclass
from typing import Callable, Optional

import psutil

from app.core.logger import get_logger

log = get_logger("network.monitor")


@dataclass
class NetworkSnapshot:
    online: bool
    upload_kbps: float
    download_kbps: float
    last_check: float
    consecutive_failures: int = 0


_PROBE_HOSTS = [("1.1.1.1", 53), ("8.8.8.8", 53), ("9.9.9.9", 53)]


class NetworkMonitor:
    def __init__(self, interval_seconds: float = 5.0) -> None:
        self._interval = interval_seconds
        self._thread: Optional[threading.Thread] = None
        self._stop = threading.Event()
        self._listeners: list[Callable[[NetworkSnapshot], None]] = []
        self._last = NetworkSnapshot(online=True, upload_kbps=0.0, download_kbps=0.0, last_check=time.time())
        self._lock = threading.Lock()

    def subscribe(self, cb: Callable[[NetworkSnapshot], None]) -> None:
        self._listeners.append(cb)

    def unsubscribe(self, cb: Callable[[NetworkSnapshot], None]) -> None:
        try:
            self._listeners.remove(cb)
        except ValueError:
            pass

    def latest(self) -> NetworkSnapshot:
        with self._lock:
            return self._last

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="network-monitor", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=3)

    def _run(self) -> None:
        prev = psutil.net_io_counters()
        prev_t = time.time()
        consecutive = 0
        while not self._stop.is_set():
            now = time.time()
            cur = psutil.net_io_counters()
            elapsed = max(now - prev_t, 0.001)
            up_kbps = (cur.bytes_sent - prev.bytes_sent) * 8 / 1000.0 / elapsed
            down_kbps = (cur.bytes_recv - prev.bytes_recv) * 8 / 1000.0 / elapsed
            prev = cur
            prev_t = now
            online = self._probe()
            consecutive = 0 if online else (consecutive + 1)
            snap = NetworkSnapshot(
                online=online,
                upload_kbps=max(0.0, up_kbps),
                download_kbps=max(0.0, down_kbps),
                last_check=now,
                consecutive_failures=consecutive,
            )
            with self._lock:
                prev_state = self._last.online
                self._last = snap
            for cb in list(self._listeners):
                try:
                    cb(snap)
                except Exception:  # noqa: BLE001
                    continue
            if prev_state and not online:
                log.warning("Internet connectivity lost.")
            elif not prev_state and online:
                log.info("Internet connectivity restored.")
            self._stop.wait(self._interval)

    def _probe(self) -> bool:
        for host, port in _PROBE_HOSTS:
            try:
                with socket.create_connection((host, port), timeout=2.0):
                    return True
            except OSError:
                continue
        return False


_MONITOR: Optional[NetworkMonitor] = None


def get_monitor() -> NetworkMonitor:
    global _MONITOR
    if _MONITOR is None:
        _MONITOR = NetworkMonitor()
    return _MONITOR
