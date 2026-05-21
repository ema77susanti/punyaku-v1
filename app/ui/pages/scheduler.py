"""Scheduler page — manage cron-style start/stop rules."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QFormLayout, QHBoxLayout, QHeaderView,
    QLineEdit, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from app.database.models import ScheduleAction
from app.database.repositories import (
    add_schedule, delete_schedule, list_channels, list_schedules,
)
from app.services.scheduler_service import get_scheduler
from app.ui.components.cards import Card
from app.ui.components.page import Page


_HEADERS = ["Channel", "Action", "Hour", "Minute", "Day", "TZ", "Note"]


class SchedulerPage(Page):
    title = "Scheduler"
    description = "Cron-style start/stop/restart automation per channel (UTC by default)."

    def build_ui(self, layout: QVBoxLayout) -> None:
        layout.addWidget(self._build_create_card())

        actions = QHBoxLayout()
        self.refresh_btn = QPushButton("⟳  Reload Schedules")
        self.refresh_btn.clicked.connect(self.refresh)
        self.delete_btn = QPushButton("Delete Selected")
        self.delete_btn.setObjectName("danger")
        self.delete_btn.clicked.connect(self._on_delete)
        actions.addWidget(self.refresh_btn)
        actions.addWidget(self.delete_btn)
        actions.addStretch(1)
        layout.addLayout(actions)

        self.table = QTableWidget(0, len(_HEADERS))
        self.table.setHorizontalHeaderLabels(_HEADERS)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        layout.addWidget(self.table, 1)

        self.refresh()

    def _build_create_card(self) -> Card:
        card = Card()
        v = QVBoxLayout(card); v.setContentsMargins(18, 16, 18, 16); v.setSpacing(10)
        form = QFormLayout(); form.setSpacing(10)

        self.channel_in = QComboBox()
        form.addRow("Channel", self.channel_in)
        self.action_in = QComboBox()
        for a in ScheduleAction:
            self.action_in.addItem(a.value.title(), a)
        form.addRow("Action", self.action_in)

        self.hour_in = QLineEdit("0"); self.hour_in.setPlaceholderText("0-23 or */6 or 0,12")
        form.addRow("Hour", self.hour_in)
        self.minute_in = QLineEdit("0"); self.minute_in.setPlaceholderText("0-59")
        form.addRow("Minute", self.minute_in)
        self.day_in = QLineEdit("*"); self.day_in.setPlaceholderText("mon-sun or *")
        form.addRow("Day-of-week", self.day_in)
        self.tz_in = QLineEdit("UTC")
        form.addRow("Timezone", self.tz_in)
        self.note_in = QLineEdit()
        form.addRow("Note", self.note_in)

        v.addLayout(form)
        add_btn = QPushButton("Add Schedule")
        add_btn.setObjectName("primary")
        add_btn.clicked.connect(self._on_add)
        v.addWidget(add_btn, alignment=Qt.AlignRight)

        self._reload_channels()
        return card

    def on_show(self) -> None:
        self._reload_channels()
        self.refresh()

    def _reload_channels(self) -> None:
        self.channel_in.clear()
        for ch in list_channels():
            self.channel_in.addItem(ch.name, ch.id)

    def refresh(self) -> None:
        schedules = list_schedules()
        self.table.setRowCount(len(schedules))
        channels = {c.id: c.name for c in list_channels()}
        for row, sc in enumerate(schedules):
            self.table.setItem(row, 0, QTableWidgetItem(channels.get(sc.channel_id, str(sc.channel_id))))
            self.table.setItem(row, 1, QTableWidgetItem(sc.action.value))
            self.table.setItem(row, 2, QTableWidgetItem(sc.hour))
            self.table.setItem(row, 3, QTableWidgetItem(sc.minute))
            self.table.setItem(row, 4, QTableWidgetItem(sc.day_of_week))
            self.table.setItem(row, 5, QTableWidgetItem(sc.timezone))
            self.table.setItem(row, 6, QTableWidgetItem(sc.note))
            self.table.item(row, 0).setData(Qt.UserRole, sc.id)
        get_scheduler().reload()

    def _on_add(self) -> None:
        cid = self.channel_in.currentData()
        if cid is None:
            return
        add_schedule(
            channel_id=int(cid),
            action=self.action_in.currentData(),
            hour=self.hour_in.text().strip() or "*",
            minute=self.minute_in.text().strip() or "0",
            day_of_week=self.day_in.text().strip() or "*",
            timezone=self.tz_in.text().strip() or "UTC",
            note=self.note_in.text().strip(),
        )
        self.refresh()

    def _on_delete(self) -> None:
        for item in self.table.selectedItems():
            sid = self.table.item(item.row(), 0).data(Qt.UserRole)
            if sid is not None:
                delete_schedule(int(sid))
        self.refresh()
