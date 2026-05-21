"""Shared base widget for application pages."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QFrame, QLabel, QVBoxLayout, QWidget


class Page(QWidget):
    """Each navigable page subclasses ``Page`` and overrides :meth:`build_ui`."""

    title = "Untitled"
    description = ""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(28, 24, 28, 24)
        outer.setSpacing(16)

        header = QFrame()
        h = QVBoxLayout(header)
        h.setContentsMargins(0, 0, 0, 4)
        h.setSpacing(2)

        self._title_label = QLabel(self.title)
        f = QFont(); f.setPointSize(20); f.setBold(True)
        self._title_label.setFont(f)
        h.addWidget(self._title_label)

        self._desc_label = QLabel(self.description)
        self._desc_label.setStyleSheet("color: #8a8aaa;")
        self._desc_label.setWordWrap(True)
        h.addWidget(self._desc_label)

        outer.addWidget(header)

        self._content_holder = QFrame()
        outer.addWidget(self._content_holder, 1)

        self._content_layout = QVBoxLayout(self._content_holder)
        self._content_layout.setContentsMargins(0, 0, 0, 0)
        self._content_layout.setSpacing(16)

        self.build_ui(self._content_layout)

    def build_ui(self, layout: QVBoxLayout) -> None:
        """Subclasses populate the page content here."""

    def set_title(self, title: str) -> None:
        self._title_label.setText(title)

    def set_description(self, description: str) -> None:
        self._desc_label.setText(description)
        self._desc_label.setVisible(bool(description))

    def on_show(self) -> None:
        """Called when the stack switches to this page."""

    def on_hide(self) -> None:
        """Called when the stack leaves this page."""
