"""Backup Manager page."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView, QFileDialog, QHBoxLayout, QHeaderView, QLabel,
    QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from app.services.backup_service import get_backup_service
from app.ui.components.page import Page


class BackupPage(Page):
    title = "Backup Manager"
    description = "Snapshot the database, configuration, and themes. Restore in a single click."

    def build_ui(self, layout: QVBoxLayout) -> None:
        actions = QHBoxLayout()
        self.create_btn = QPushButton("Create Backup Now")
        self.create_btn.setObjectName("primary")
        self.create_btn.clicked.connect(self._create)
        self.restore_btn = QPushButton("Restore from File…")
        self.restore_btn.clicked.connect(self._restore)
        self.export_btn = QPushButton("Export Config…")
        self.export_btn.clicked.connect(self._export_config)
        self.import_btn = QPushButton("Import Config…")
        self.import_btn.clicked.connect(self._import_config)
        for b in (self.create_btn, self.restore_btn, self.export_btn, self.import_btn):
            actions.addWidget(b)
        actions.addStretch(1)
        layout.addLayout(actions)

        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Created", "File", "Size", "Note"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        layout.addWidget(self.table, 1)

        self.refresh()

    def refresh(self) -> None:
        rows = get_backup_service().list_backups()
        self.table.setRowCount(len(rows))
        for row, r in enumerate(rows):
            self.table.setItem(row, 0, QTableWidgetItem(r.created_at.isoformat(timespec="seconds")))
            self.table.setItem(row, 1, QTableWidgetItem(r.file_path))
            self.table.setItem(row, 2, QTableWidgetItem(f"{r.size_bytes / 1024:.1f} KB"))
            self.table.setItem(row, 3, QTableWidgetItem(r.note))

    def _create(self) -> None:
        get_backup_service().create_backup(note="manual")
        self.refresh()

    def _restore(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Select backup archive", "",
                                              "Backup (*.zip);;All files (*.*)")
        if not path:
            return
        get_backup_service().restore_backup(Path(path))
        self.refresh()

    def _export_config(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "Export configuration", "config.json", "JSON (*.json)")
        if path:
            get_backup_service().export_config(Path(path))

    def _import_config(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Import configuration", "", "JSON (*.json)")
        if path:
            get_backup_service().import_config(Path(path))
