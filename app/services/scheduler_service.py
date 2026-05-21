"""Cron-driven scheduler service using APScheduler.

Loads :class:`Schedule` rows from the DB on startup and registers them with a
``BackgroundScheduler``. The scheduler runs in its own thread and triggers
:func:`stream_engine.start_channel` / :func:`stop_channel` at the requested
times.
"""
from __future__ import annotations

import threading
from typing import Optional

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

from app.core.logger import get_logger
from app.database.models import ScheduleAction
from app.database.repositories import list_schedules
from app.services.stream_engine import start_channel, stop_channel, get_engine

log = get_logger("scheduler")


class SchedulerService:
    def __init__(self) -> None:
        self._scheduler = BackgroundScheduler(timezone="UTC")
        self._lock = threading.Lock()
        self._started = False

    def start(self) -> None:
        with self._lock:
            if self._started:
                return
            self._scheduler.start()
            self._started = True
            self.reload()

    def stop(self) -> None:
        with self._lock:
            if not self._started:
                return
            self._scheduler.shutdown(wait=False)
            self._started = False

    def reload(self) -> int:
        """Drop all jobs and re-register them from the database. Returns count."""
        with self._lock:
            for job in self._scheduler.get_jobs():
                self._scheduler.remove_job(job.id)
            schedules = list_schedules()
            n = 0
            for sc in schedules:
                if not sc.enabled:
                    continue
                try:
                    trigger = CronTrigger(
                        minute=sc.minute,
                        hour=sc.hour,
                        day_of_week=sc.day_of_week or "*",
                        timezone=sc.timezone or "UTC",
                    )
                except ValueError as exc:
                    log.warning("Invalid schedule %s: %s", sc.id, exc)
                    continue
                self._scheduler.add_job(
                    func=self._dispatch,
                    args=[sc.channel_id, sc.action],
                    trigger=trigger,
                    id=f"schedule-{sc.id}",
                    replace_existing=True,
                )
                n += 1
            log.info("Loaded %d schedule(s).", n)
            return n

    def next_runs(self) -> list[tuple[str, str]]:
        """Return ``(job_id, next_run_time_iso)`` pairs for the UI."""
        result: list[tuple[str, str]] = []
        for job in self._scheduler.get_jobs():
            nrt = job.next_run_time.isoformat() if job.next_run_time else ""
            result.append((job.id, nrt))
        return result

    def _dispatch(self, channel_id: int, action: ScheduleAction) -> None:
        log.info("Schedule fires: channel=%s action=%s", channel_id, action)
        if action == ScheduleAction.START:
            start_channel(channel_id)
        elif action == ScheduleAction.STOP:
            stop_channel(channel_id)
        elif action == ScheduleAction.RESTART:
            get_engine().restart(channel_id)


_SERVICE: Optional[SchedulerService] = None


def get_scheduler() -> SchedulerService:
    global _SERVICE
    if _SERVICE is None:
        _SERVICE = SchedulerService()
    return _SERVICE
