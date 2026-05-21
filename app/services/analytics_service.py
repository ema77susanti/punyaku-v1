"""Background analytics collector — pushes a snapshot every second."""
from __future__ import annotations

import threading
import time
from typing import Optional

import psutil

from app.core.logger import get_logger
from app.core.system_info import detect_gpus
from app.database.repositories import push_analytics
from app.services.network_monitor import get_monitor
from app.services.stream_engine import get_engine

log = get_logger("analytics")


def _read_gpu_percent() -> float:
    try:
        import subprocess
        out = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=utilization.gpu", "--format=csv,noheader,nounits"],
            text=True, stderr=subprocess.DEVNULL, timeout=2,
        )
        values = [int(line) for line in out.strip().splitlines() if line.strip().isdigit()]
        if values:
            return sum(values) / len(values)
    except Exception:  # noqa: BLE001
        pass
    return 0.0


class AnalyticsService:
    def __init__(self, interval_seconds: float = 1.5) -> None:
        self._interval = interval_seconds
        self._thread: Optional[threading.Thread] = None
        self._stop = threading.Event()
        self._gpus_cached = detect_gpus()
        self._listeners: list = []

    def subscribe(self, cb) -> None:
        self._listeners.append(cb)

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="analytics", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=3)

    def _run(self) -> None:
        psutil.cpu_percent(interval=None)  # prime first reading
        while not self._stop.is_set():
            cpu = psutil.cpu_percent(interval=None)
            ram = psutil.virtual_memory().percent
            gpu = _read_gpu_percent()
            net = get_monitor().latest()
            active = len(get_engine().active_channel_ids())
            try:
                push_analytics(cpu, ram, gpu, net.upload_kbps, net.download_kbps, active)
            except Exception as exc:  # noqa: BLE001
                log.debug("push_analytics failed: %s", exc)
            payload = {
                "cpu": cpu, "ram": ram, "gpu": gpu,
                "net_up": net.upload_kbps, "net_down": net.download_kbps,
                "active": active, "ts": time.time(),
            }
            for cb in list(self._listeners):
                try:
                    cb(payload)
                except Exception:  # noqa: BLE001
                    continue
            self._stop.wait(self._interval)


_SVC: Optional[AnalyticsService] = None


def get_analytics() -> AnalyticsService:
    global _SVC
    if _SVC is None:
        _SVC = AnalyticsService()
    return _SVC
