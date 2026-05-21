"""Collapsible animated sidebar with checkable nav buttons."""
from __future__ import annotations

from typing import Callable, Optional

from PySide6.QtCore import QPropertyAnimation, QSize, Qt, Signal
from PySide6.QtGui import QFont, QIcon
from PySide6.QtWidgets import (
    QButtonGroup, QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy,
    QSpacerItem, QVBoxLayout, QWidget,
)


class NavButton(QPushButton):
    def __init__(self, icon_char: str, label: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("navButton")
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self._icon_char = icon_char
        self._label = label
        self.setText(f"  {icon_char}   {label}")
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setMinimumHeight(40)


class Sidebar(QFrame):
    """Vertical navigation. Emits :pyattr:`navigated` when a button is clicked."""

    navigated = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("sidebar")
        self.setFixedWidth(240)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 18, 0, 18)
        outer.setSpacing(6)

        title = QLabel("◆ ASMR BROADCASTER")
        f = QFont(); f.setBold(True); f.setLetterSpacing(QFont.AbsoluteSpacing, 1.2)
        title.setFont(f)
        title.setStyleSheet("padding: 0 22px 14px 22px; color: #a050ff;")
        outer.addWidget(title)

        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        self._buttons: dict[str, NavButton] = {}

        sections = [
            ("dashboard",     "◉", "Dashboard"),
            ("live_manager",  "▶", "Live Manager"),
            ("channels",      "◇", "Channels"),
            ("playlists",     "♪", "Playlists"),
            ("scheduler",     "⏱", "Scheduler"),
            ("ffmpeg",        "⚙", "FFmpeg"),
            ("encoder",       "▤", "Encoder"),
            ("logs",          "≡", "Logs"),
            ("analytics",     "▣", "Analytics"),
            ("settings",      "✣", "Settings"),
            ("api",           "⚷", "API Manager"),
            ("backup",        "▽", "Backup"),
            ("license",       "✦", "License"),
            ("remote",        "◍", "Remote Control"),
            ("themes",        "✿", "Themes"),
        ]
        for key, icon_char, label in sections:
            btn = NavButton(icon_char, label)
            btn.clicked.connect(lambda _checked, k=key: self.navigated.emit(k))
            self._group.addButton(btn)
            self._buttons[key] = btn
            outer.addWidget(btn)

        outer.addItem(QSpacerItem(0, 0, QSizePolicy.Minimum, QSizePolicy.Expanding))

        footer = QLabel("v1.0 · 24/7 Engine")
        footer.setStyleSheet("color:#7070a0; padding: 0 22px; font-size: 11px;")
        outer.addWidget(footer)

    def select(self, key: str) -> None:
        btn = self._buttons.get(key)
        if btn:
            btn.setChecked(True)
