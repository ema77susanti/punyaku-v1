"""Analytics page — long-window charts + per-channel session history."""
from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QAbstractItemView, QHBoxLayout, QHeaderView, QLabel, QTableWidget,
    QTableWidgetItem, QVBoxLayout, QWidget,
)

from app.database.repositories import (
    aggregate_streaming_hours, list_channels, recent_analytics,
)
from app.ui.components.cards import Card, StatCard
from app.ui.components.charts import RealtimeChart
from app.ui.components.page import Page


class AnalyticsPage(Page):
    title = "Analytics"
    description = "Streaming history, performance trends, and per-channel reliability."

    def build_ui(self, layout: QVBoxLayout) -> None:
        stat_row = QHBoxLayout()
        self.card_hours = StatCard("Streaming Hours")
        self.card_avg_cpu = StatCard("Average CPU")
        self.card_avg_net = StatCard("Average Upload kbps")
        self.card_channels = StatCard("Channels Configured")
        for c in (self.card_hours, self.card_avg_cpu, self.card_avg_net, self.card_channels):
            stat_row.addWidget(c)
        layout.addLayout(stat_row)

        chart_row = QHBoxLayout()
        self.chart_cpu = RealtimeChart(title="CPU history", unit="%", accent="#a050ff", capacity=300)
        self.chart_net = RealtimeChart(title="Upload kbps", unit=" kbps", accent="#27d68b",
                                       capacity=300, min_value=0, max_value=None)
        chart_row.addWidget(self.chart_cpu, 1)
        chart_row.addWidget(self.chart_net, 1)
        layout.addLayout(chart_row, 1)

        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Channel", "Platform", "Status", "Resolution", "Bitrate"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        layout.addWidget(self.table, 1)

        self._timer = QTimer(self); self._timer.timeout.connect(self.refresh); self._timer.start(3000)
        self.refresh()

    def refresh(self) -> None:
        rows = recent_analytics(limit=300)[::-1]
        self.chart_cpu.reset(); self.chart_net.reset()
        for r in rows:
            self.chart_cpu.push(r.cpu_percent)
            self.chart_net.push(r.network_up_kbps)

        hours = aggregate_streaming_hours()
        self.card_hours.set_value(f"{hours:.1f}", "lifetime")
        if rows:
            avg_cpu = sum(r.cpu_percent for r in rows) / len(rows)
            avg_up = sum(r.network_up_kbps for r in rows) / len(rows)
        else:
            avg_cpu = 0.0; avg_up = 0.0
        self.card_avg_cpu.set_value(f"{avg_cpu:.1f}%")
        self.card_avg_net.set_value(f"{avg_up:.0f}")

        chs = list_channels()
        self.card_channels.set_value(str(len(chs)))
        self.table.setRowCount(len(chs))
        for row, ch in enumerate(chs):
            self.table.setItem(row, 0, QTableWidgetItem(ch.name))
            self.table.setItem(row, 1, QTableWidgetItem(ch.platform.value))
            self.table.setItem(row, 2, QTableWidgetItem(ch.status.value))
            self.table.setItem(row, 3, QTableWidgetItem(f"{ch.width or '—'}×{ch.height or '—'}@{ch.fps or '—'}"))
            self.table.setItem(row, 4, QTableWidgetItem(f"{ch.video_bitrate_kbps or 0} kbps"))
