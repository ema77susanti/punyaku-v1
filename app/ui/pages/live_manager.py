"""Live Manager — start/stop/restart channels, see realtime metrics."""
from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QAbstractItemView, QHBoxLayout, QHeaderView, QLabel, QPushButton,
    QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from app.database.models import ChannelStatus
from app.database.repositories import list_channels
from app.services.notification_service import get_notifications
from app.services.stream_engine import get_engine, start_channel, stop_channel
from app.ui.components.page import Page


_HEADERS = ["Channel", "Platform", "Status", "FPS", "Bitrate", "Drop", "Uptime", "Actions"]


class LiveManagerPage(Page):
    title = "Live Manager"
    description = "Start, stop, restart, and monitor every broadcast in real time."

    def build_ui(self, layout: QVBoxLayout) -> None:
        actions = QHBoxLayout()
        self.start_all_btn = QPushButton("▶  Start All Enabled")
        self.start_all_btn.setObjectName("primary")
        self.start_all_btn.clicked.connect(self._start_all)
        self.stop_all_btn = QPushButton("■  Stop All")
        self.stop_all_btn.setObjectName("danger")
        self.stop_all_btn.clicked.connect(self._stop_all)
        self.refresh_btn = QPushButton("⟳  Refresh")
        self.refresh_btn.clicked.connect(self.refresh)
        actions.addWidget(self.start_all_btn)
        actions.addWidget(self.stop_all_btn)
        actions.addStretch(1)
        actions.addWidget(self.refresh_btn)
        layout.addLayout(actions)

        self.table = QTableWidget(0, len(_HEADERS))
        self.table.setHorizontalHeaderLabels(_HEADERS)
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        hdr = self.table.horizontalHeader()
        hdr.setSectionResizeMode(QHeaderView.Stretch)
        hdr.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        hdr.setSectionResizeMode(len(_HEADERS) - 1, QHeaderView.ResizeToContents)
        layout.addWidget(self.table, 1)

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(1500)
        self.refresh()
        get_engine().subscribe_status(self._on_status_event)

    def refresh(self) -> None:
        channels = list_channels()
        self.table.setRowCount(len(channels))
        for row, ch in enumerate(channels):
            self.table.setItem(row, 0, QTableWidgetItem(ch.name))
            self.table.setItem(row, 1, QTableWidgetItem(ch.platform.value))
            self.table.setItem(row, 2, QTableWidgetItem(ch.status.value))
            for col in (3, 4, 5, 6):
                self.table.setItem(row, col, QTableWidgetItem("—"))
            self._set_actions(row, ch.id)
        self._tick()

    def _set_actions(self, row: int, channel_id: int) -> None:
        holder = QWidget()
        h = QHBoxLayout(holder); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(6)
        start_btn = QPushButton("Start")
        start_btn.setObjectName("primary")
        start_btn.clicked.connect(lambda: self._start(channel_id))
        stop_btn = QPushButton("Stop")
        stop_btn.setObjectName("danger")
        stop_btn.clicked.connect(lambda: stop_channel(channel_id))
        restart_btn = QPushButton("Restart")
        restart_btn.clicked.connect(lambda: get_engine().restart(channel_id))
        for b in (start_btn, stop_btn, restart_btn):
            h.addWidget(b)
        self.table.setCellWidget(row, len(_HEADERS) - 1, holder)

    def _tick(self) -> None:
        engine = get_engine()
        channels = list_channels()
        for row, ch in enumerate(channels):
            metrics = engine.metrics_for(ch.id)
            status_text = ch.status.value
            self.table.setItem(row, 2, QTableWidgetItem(status_text))
            if metrics:
                self.table.setItem(row, 3, QTableWidgetItem(f"{metrics.fps:.0f}"))
                self.table.setItem(row, 4, QTableWidgetItem(f"{metrics.bitrate_kbps:.0f} kbps"))
                self.table.setItem(row, 5, QTableWidgetItem(str(metrics.dropped_frames)))
                if metrics.started_at:
                    import datetime as _dt
                    elapsed = _dt.datetime.now(_dt.timezone.utc) - metrics.started_at
                    self.table.setItem(row, 6, QTableWidgetItem(_format_td(elapsed)))

    def _start(self, channel_id: int) -> None:
        start_channel(channel_id)

    def _start_all(self) -> None:
        for ch in list_channels(include_disabled=False):
            if not get_engine().is_running(ch.id):
                start_channel(ch.id)
        get_notifications().notify("Live Manager", "Start signal sent to all enabled channels.", "info")

    def _stop_all(self) -> None:
        get_engine().stop_all()
        get_notifications().notify("Live Manager", "Stop signal sent to all channels.", "warning")

    def _on_status_event(self, channel_id: int, status: ChannelStatus, message: str) -> None:
        if status == ChannelStatus.ERROR:
            get_notifications().notify("Stream error",
                                       f"Channel {channel_id}: {message}", "error")
        elif status == ChannelStatus.LIVE:
            get_notifications().notify("Stream online", message or "Streaming.", "success")
        elif status == ChannelStatus.RECONNECTING:
            get_notifications().notify("Reconnecting", message, "warning")


def _format_td(td) -> str:
    total = int(td.total_seconds())
    h, rem = divmod(total, 3600)
    m, s = divmod(rem, 60)
    return f"{h:02d}:{m:02d}:{s:02d}"
