"""Multi-channel manager — CRUD on channels."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView, QHBoxLayout, QHeaderView, QLabel, QMessageBox,
    QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from app.core.crypto import mask
from app.database.repositories import (
    create_channel, delete_channel, get_channel, list_channels, update_channel,
)
from app.ui.components.page import Page
from app.ui.dialogs.channel_edit import ChannelEditDialog


_HEADERS = ["Name", "Platform", "Ingest URL", "Stream Key", "Resolution", "Bitrate", "Enabled"]


class ChannelsPage(Page):
    title = "Channels"
    description = "Configure every broadcast destination (YouTube, Twitch, Facebook, TikTok, custom)."

    def build_ui(self, layout: QVBoxLayout) -> None:
        actions = QHBoxLayout()
        self.new_btn = QPushButton("＋  New Channel")
        self.new_btn.setObjectName("primary")
        self.new_btn.clicked.connect(self._on_new)

        self.edit_btn = QPushButton("Edit")
        self.edit_btn.clicked.connect(self._on_edit)

        self.delete_btn = QPushButton("Delete")
        self.delete_btn.setObjectName("danger")
        self.delete_btn.clicked.connect(self._on_delete)

        actions.addWidget(self.new_btn)
        actions.addWidget(self.edit_btn)
        actions.addWidget(self.delete_btn)
        actions.addStretch(1)
        layout.addLayout(actions)

        self.table = QTableWidget(0, len(_HEADERS))
        self.table.setHorizontalHeaderLabels(_HEADERS)
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.table.itemDoubleClicked.connect(lambda _i: self._on_edit())
        layout.addWidget(self.table, 1)

        self.refresh()

    def refresh(self) -> None:
        channels = list_channels()
        self.table.setRowCount(len(channels))
        for row, ch in enumerate(channels):
            self.table.setItem(row, 0, QTableWidgetItem(ch.name))
            self.table.setItem(row, 1, QTableWidgetItem(ch.platform.value))
            self.table.setItem(row, 2, QTableWidgetItem(ch.rtmp_url))
            self.table.setItem(row, 3, QTableWidgetItem(mask(ch.stream_key_encrypted, 4)))
            self.table.setItem(row, 4, QTableWidgetItem(f"{ch.width or '—'}×{ch.height or '—'} @ {ch.fps or '—'}"))
            self.table.setItem(row, 5, QTableWidgetItem(f"{ch.video_bitrate_kbps or 0} kbps"))
            self.table.setItem(row, 6, QTableWidgetItem("Yes" if ch.enabled else "No"))
            self.table.item(row, 0).setData(Qt.UserRole, ch.id)

    def _selected_id(self) -> int | None:
        items = self.table.selectedItems()
        if not items:
            return None
        return self.table.item(items[0].row(), 0).data(Qt.UserRole)

    def _on_new(self) -> None:
        dialog = ChannelEditDialog(parent=self)
        if dialog.exec() != dialog.DialogCode.Accepted:
            return
        create_channel(**dialog.values())
        self.refresh()

    def _on_edit(self) -> None:
        cid = self._selected_id()
        if cid is None:
            return
        ch = get_channel(cid)
        if ch is None:
            return
        dialog = ChannelEditDialog(channel=ch, parent=self)
        if dialog.exec() != dialog.DialogCode.Accepted:
            return
        update_channel(cid, **dialog.values())
        self.refresh()

    def _on_delete(self) -> None:
        cid = self._selected_id()
        if cid is None:
            return
        ch = get_channel(cid)
        if ch is None:
            return
        confirm = QMessageBox(self)
        confirm.setIcon(QMessageBox.Warning)
        confirm.setText(f"Delete channel '{ch.name}' and its playlists & schedules?")
        confirm.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
        confirm.setStyleSheet("background:#0d0d24; color:#e8e8ff;")
        if confirm.exec() != QMessageBox.Yes:
            return
        delete_channel(cid)
        self.refresh()
