"""Glassmorphic card containers + stat cards."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QFrame, QGraphicsDropShadowEffect, QLabel, QVBoxLayout, QWidget


class Card(QFrame):
    """Base rounded card."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("card")
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(36)
        shadow.setOffset(0, 12)
        shadow.setColor(Qt.black)
        self.setGraphicsEffect(shadow)

    def set_padding(self, p: int) -> None:
        layout = self.layout()
        if layout is not None:
            layout.setContentsMargins(p, p, p, p)


class StatCard(Card):
    """Title + big value + optional subtitle."""

    def __init__(self, title: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("statCard")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(4)

        self.title = QLabel(title.upper())
        self.title.setObjectName("cardTitle")
        layout.addWidget(self.title)

        self.value = QLabel("—")
        self.value.setObjectName("cardValue")
        layout.addWidget(self.value)

        self.subtitle = QLabel("")
        self.subtitle.setObjectName("cardSubtitle")
        layout.addWidget(self.subtitle)
        layout.addStretch(1)

    def set_value(self, value: str, subtitle: str = "") -> None:
        self.value.setText(value)
        self.subtitle.setText(subtitle)
        self.subtitle.setVisible(bool(subtitle))
