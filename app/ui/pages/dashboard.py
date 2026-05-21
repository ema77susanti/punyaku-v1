"""Dashboard page — system snapshot + realtime charts + active streams."""
from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QFrame, QGridLayout, QHBoxLayout, QLabel, QListWidget, QListWidgetItem,
    QPushButton, QVBoxLayout, QWidget,
)

from app.core.system_info import snapshot
from app.database.models import ChannelStatus
from app.database.repositories import aggregate_streaming_hours, list_channels
from app.services.analytics_service import get_analytics
from app.services.network_monitor import get_monitor
from app.services.stream_engine import get_engine
from app.ui.components.cards import Card, StatCard
from app.ui.components.charts import RealtimeChart
from app.ui.components.page import Page
from app.ui.components.status_indicator import StatusDot


class DashboardPage(Page):
    title = "Dashboard"
    description = "System health, realtime resource usage, and active broadcasts."

    def build_ui(self, layout: QVBoxLayout) -> None:
        stat_row = QGridLayout()
        stat_row.setSpacing(14)

        self.card_channels = StatCard("Active Channels")
        self.card_uptime   = StatCard("Total Streaming Hours")
        self.card_net      = StatCard("Upload Bandwidth")
        self.card_cpu      = StatCard("CPU Load")
        self.card_ram      = StatCard("RAM Usage")
        self.card_gpu      = StatCard("GPU Load")

        for i, c in enumerate((self.card_channels, self.card_uptime, self.card_net,
                               self.card_cpu, self.card_ram, self.card_gpu)):
            stat_row.addWidget(c, 0, i)
        layout.addLayout(stat_row)

        charts_row = QHBoxLayout()
        charts_row.setSpacing(14)

        self.chart_cpu = RealtimeChart(title="CPU %", unit="%", accent="#a050ff")
        self.chart_ram = RealtimeChart(title="RAM %", unit="%", accent="#22d3ff")
        self.chart_net = RealtimeChart(title="Upload kbps", unit=" kbps",
                                       min_value=0, max_value=None, accent="#27d68b")

        for c in (self.chart_cpu, self.chart_ram, self.chart_net):
            charts_row.addWidget(c, 1)
        layout.addLayout(charts_row, 1)

        # Active streams + system info row
        bottom = QHBoxLayout()
        bottom.setSpacing(14)

        self.active_panel = self._build_active_panel()
        self.system_panel = self._build_system_panel()
        bottom.addWidget(self.active_panel, 1)
        bottom.addWidget(self.system_panel, 1)
        layout.addLayout(bottom)

        # Wiring
        get_analytics().subscribe(self._on_metrics)
        get_engine().subscribe_status(lambda *_: self._refresh_active_list())
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._refresh_summary)
        self._timer.start(2500)
        self._refresh_summary()
        self._refresh_active_list()

    def _build_active_panel(self) -> Card:
        card = Card()
        v = QVBoxLayout(card)
        v.setContentsMargins(18, 16, 18, 16)
        v.setSpacing(10)
        h = QHBoxLayout()
        title = QLabel("ACTIVE BROADCASTS")
        title.setStyleSheet("color:#9090c0; font-size:11px; letter-spacing:.16em; font-weight:700;")
        h.addWidget(title)
        h.addStretch(1)
        v.addLayout(h)
        self.active_list = QListWidget()
        self.active_list.setAlternatingRowColors(True)
        v.addWidget(self.active_list, 1)
        return card

    def _build_system_panel(self) -> Card:
        card = Card()
        v = QVBoxLayout(card)
        v.setContentsMargins(18, 16, 18, 16)
        v.setSpacing(6)
        title = QLabel("SYSTEM")
        title.setStyleSheet("color:#9090c0; font-size:11px; letter-spacing:.16em; font-weight:700;")
        v.addWidget(title)

        snap = snapshot()
        rows = [
            ("OS", f"{snap.os} {snap.os_version}"),
            ("Host", snap.hostname),
            ("CPU", f"{snap.cpu_name} ({snap.cpu_cores_physical}c / {snap.cpu_cores_logical}t)"),
            ("RAM", f"{snap.total_ram_mb / 1024:.1f} GB"),
            ("Python", snap.python_version),
        ]
        for label, value in rows:
            row = QHBoxLayout()
            l1 = QLabel(label); l1.setStyleSheet("color:#9090c0;"); l1.setFixedWidth(80)
            l2 = QLabel(value); l2.setWordWrap(True)
            row.addWidget(l1); row.addWidget(l2, 1)
            v.addLayout(row)

        gpu_title = QLabel("GPUs")
        gpu_title.setStyleSheet("color:#9090c0; padding-top:6px;")
        v.addWidget(gpu_title)
        if not snap.gpus:
            none = QLabel("No GPU detected — software encoding will be used.")
            none.setStyleSheet("color:#7070a0;")
            v.addWidget(none)
        else:
            for g in snap.gpus:
                line = QLabel(f"• {g.vendor} {g.name} {'(' + str(g.memory_mb) + ' MB)' if g.memory_mb else ''}")
                v.addWidget(line)
        v.addStretch(1)
        return card

    def _refresh_summary(self) -> None:
        engine = get_engine()
        active = engine.active_channel_ids()
        self.card_channels.set_value(str(len(active)), f"of {len(list_channels())} configured")

        hours = aggregate_streaming_hours()
        self.card_uptime.set_value(f"{hours:.1f}", "lifetime broadcasting")

        net = get_monitor().latest()
        self.card_net.set_value(f"{net.upload_kbps:.0f} kbps",
                                f"down {net.download_kbps:.0f} kbps · {'online' if net.online else 'offline'}")

    def _refresh_active_list(self) -> None:
        self.active_list.clear()
        engine = get_engine()
        any_active = False
        for ch in list_channels():
            if ch.status == ChannelStatus.OFFLINE and not engine.is_running(ch.id):
                continue
            any_active = True
            item = QListWidgetItem()
            widget = QWidget()
            h = QHBoxLayout(widget); h.setContentsMargins(8, 6, 8, 6); h.setSpacing(10)
            dot = StatusDot(ch.status)
            h.addWidget(dot)
            l = QLabel(f"<b>{ch.name}</b>  <span style='color:#9090c0;'>{ch.platform.value}</span>")
            h.addWidget(l, 1)
            metrics = engine.metrics_for(ch.id)
            mlabel = QLabel("—")
            if metrics:
                mlabel.setText(f"{metrics.fps:.0f} fps · {metrics.bitrate_kbps:.0f} kbps · drop {metrics.dropped_frames}")
            mlabel.setStyleSheet("color:#9090c0;")
            h.addWidget(mlabel)
            item.setSizeHint(widget.sizeHint())
            self.active_list.addItem(item)
            self.active_list.setItemWidget(item, widget)
        if not any_active:
            self.active_list.addItem("No active streams. Start one from Live Manager.")

    def _on_metrics(self, payload: dict) -> None:
        cpu = payload.get("cpu", 0.0)
        ram = payload.get("ram", 0.0)
        gpu = payload.get("gpu", 0.0)
        net_up = payload.get("net_up", 0.0)
        self.chart_cpu.push(cpu)
        self.chart_ram.push(ram)
        self.chart_net.push(net_up)
        self.card_cpu.set_value(f"{cpu:.1f}%")
        self.card_ram.set_value(f"{ram:.1f}%")
        self.card_gpu.set_value(f"{gpu:.1f}%")
