"""Custom titlebar for frameless main window with drag + window controls."""
from __future__ import annotations

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QWidget,
)


class TitleBar(QFrame):
    minimize_clicked = Signal()
    maximize_clicked = Signal()
    close_clicked = Signal()

    def __init__(self, title: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("titlebar")
        self.setFixedHeight(38)
        self._drag_pos: QPoint | None = None

        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 0, 6, 0)
        layout.setSpacing(8)

        dot = QLabel("●")
        dot.setStyleSheet("color: #a050ff; font-size: 18px;")
        layout.addWidget(dot)

        self.title_label = QLabel(title)
        self.title_label.setStyleSheet("color: #d4d4ff; font-weight: 600; letter-spacing: 0.05em;")
        layout.addWidget(self.title_label)

        layout.addStretch(1)

        self.status_label = QLabel("")
        self.status_label.setStyleSheet("color: #9090c0; padding-right: 12px;")
        layout.addWidget(self.status_label)

        self._min_btn = self._make_btn("─", self.minimize_clicked)
        self._max_btn = self._make_btn("▢", self.maximize_clicked)
        self._close_btn = self._make_btn("✕", self.close_clicked, close=True)
        for b in (self._min_btn, self._max_btn, self._close_btn):
            layout.addWidget(b)

    def _make_btn(self, text: str, signal, *, close: bool = False) -> QPushButton:
        b = QPushButton(text)
        b.setObjectName("windowControlClose" if close else "windowControl")
        b.setFixedSize(36, 28)
        b.setCursor(Qt.PointingHandCursor)
        b.clicked.connect(signal.emit)
        return b

    def set_title(self, title: str) -> None:
        self.title_label.setText(title)

    def set_status(self, status: str) -> None:
        self.status_label.setText(status)

    # ----- frameless drag helpers -----
    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.LeftButton:
            self._drag_pos = event.globalPosition().toPoint() - self.window().frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if self._drag_pos is not None and event.buttons() & Qt.LeftButton:
            self.window().move(event.globalPosition().toPoint() - self._drag_pos)
            event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        self._drag_pos = None
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        self.maximize_clicked.emit()
