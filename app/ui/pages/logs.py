"""Logs Viewer — live tail + DB-backed search + export."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QTextCharFormat, QTextCursor, QColor
from PySide6.QtWidgets import (
    QComboBox, QFileDialog, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit,
    QPushButton, QTabWidget, QVBoxLayout, QWidget,
)

from app.core.logger import get_tail_handler
from app.database.repositories import fetch_logs
from app.ui.components.cards import Card
from app.ui.components.page import Page


_LEVEL_COLOURS = {
    "DEBUG": "#7070a0",
    "INFO": "#a0a0d0",
    "WARNING": "#ffb13c",
    "ERROR": "#ff4d6d",
    "CRITICAL": "#ff7070",
}


class LogsPage(Page):
    title = "Logs Viewer"
    description = "Realtime log tail + searchable historical entries from the database."

    def build_ui(self, layout: QVBoxLayout) -> None:
        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_live_tab(), "Live Tail")
        self.tabs.addTab(self._build_db_tab(), "Historical (DB)")
        layout.addWidget(self.tabs, 1)

    # -------- live tab --------
    def _build_live_tab(self) -> QWidget:
        w = QWidget(); v = QVBoxLayout(w); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(10)
        actions = QHBoxLayout()
        self.live_filter = QLineEdit()
        self.live_filter.setPlaceholderText("Filter (case-insensitive substring)")
        clear = QPushButton("Clear")
        clear.clicked.connect(lambda: self.live_view.clear())
        export = QPushButton("Export…")
        export.clicked.connect(self._export_live)
        actions.addWidget(self.live_filter, 1)
        actions.addWidget(clear)
        actions.addWidget(export)
        v.addLayout(actions)

        self.live_view = QPlainTextEdit()
        self.live_view.setReadOnly(True)
        self.live_view.setStyleSheet("font-family: 'Cascadia Mono','Consolas',monospace; background:#0a0a18;")
        v.addWidget(self.live_view, 1)

        tail = get_tail_handler()
        for msg in tail.snapshot():
            self._append(msg, "INFO")
        tail.subscribe(self._on_log)
        return w

    def _on_log(self, msg: str, level: str) -> None:
        flt = self.live_filter.text().strip().lower()
        if flt and flt not in msg.lower():
            return
        self._append(msg, level)

    def _append(self, msg: str, level: str) -> None:
        fmt = QTextCharFormat()
        fmt.setForeground(QColor(_LEVEL_COLOURS.get(level, "#a0a0d0")))
        cursor = self.live_view.textCursor()
        cursor.movePosition(QTextCursor.End)
        cursor.insertText(msg + "\n", fmt)
        self.live_view.setTextCursor(cursor)
        if self.live_view.document().blockCount() > 5000:
            cursor = self.live_view.textCursor()
            cursor.movePosition(QTextCursor.Start)
            cursor.movePosition(QTextCursor.Down, QTextCursor.KeepAnchor, 1000)
            cursor.removeSelectedText()

    def _export_live(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "Save logs", "asmr-live.log", "Log files (*.log);;All files (*.*)")
        if not path:
            return
        Path(path).write_text(self.live_view.toPlainText(), encoding="utf-8")

    # -------- db tab --------
    def _build_db_tab(self) -> QWidget:
        w = QWidget(); v = QVBoxLayout(w); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(10)
        actions = QHBoxLayout()
        self.level_picker = QComboBox()
        self.level_picker.addItem("All levels", None)
        for lv in ("INFO", "WARNING", "ERROR", "DEBUG", "CRITICAL"):
            self.level_picker.addItem(lv, lv)
        self.source_picker = QLineEdit(); self.source_picker.setPlaceholderText("Source filter")
        load_btn = QPushButton("Search")
        load_btn.setObjectName("primary")
        load_btn.clicked.connect(self._reload_db)
        actions.addWidget(QLabel("Level:"))
        actions.addWidget(self.level_picker)
        actions.addWidget(self.source_picker, 1)
        actions.addWidget(load_btn)
        v.addLayout(actions)

        self.db_view = QPlainTextEdit(); self.db_view.setReadOnly(True)
        self.db_view.setStyleSheet("font-family: 'Cascadia Mono','Consolas',monospace; background:#0a0a18;")
        v.addWidget(self.db_view, 1)
        self._reload_db()
        return w

    def _reload_db(self) -> None:
        rows = fetch_logs(
            limit=2000,
            level=self.level_picker.currentData(),
            source=self.source_picker.text().strip() or None,
        )
        self.db_view.clear()
        for r in rows:
            self.db_view.appendPlainText(
                f"{r.timestamp.isoformat(timespec='seconds')} | {r.level:<8} | {r.source:<22} | {r.message}"
            )
