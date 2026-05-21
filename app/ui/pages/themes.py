"""Theme Manager page — live-preview palette switching."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget,
)

from app.config.settings import get_settings
from app.ui.components.cards import Card
from app.ui.components.page import Page
from app.ui.theme import PALETTES


class ThemesPage(Page):
    title = "Theme Manager"
    description = "Pick a preset palette. Themes hot-reload across the whole window."

    on_theme_changed = None  # set by main_window for hot reload

    def build_ui(self, layout: QVBoxLayout) -> None:
        grid = QGridLayout(); grid.setSpacing(14)
        for i, (key, pal) in enumerate(PALETTES.items()):
            grid.addWidget(self._theme_card(key, pal), i // 2, i % 2)
        layout.addLayout(grid)

    def _theme_card(self, key: str, pal) -> Card:
        card = Card()
        v = QVBoxLayout(card); v.setContentsMargins(18, 16, 18, 16); v.setSpacing(8)
        title = QLabel(key.replace("_", " ").title())
        title.setStyleSheet(f"font-size:18px; font-weight:700; color:{pal.text_primary};")
        v.addWidget(title)
        swatch = QFrame()
        swatch.setFixedHeight(64)
        swatch.setStyleSheet(
            f"background: qlineargradient(x1:0,y1:0,x2:1,y2:0, "
            f"stop:0 {pal.bg_secondary}, stop:0.5 {pal.bg_card}, stop:1 {pal.accent});"
            "border-radius:10px;"
        )
        v.addWidget(swatch)
        info = QLabel(f"Accent {pal.accent}    Alt {pal.accent_alt}")
        info.setStyleSheet(f"color:{pal.text_secondary};")
        v.addWidget(info)
        btn = QPushButton("Apply")
        btn.setObjectName("primary")
        btn.clicked.connect(lambda _=False, k=key: self._apply(k))
        v.addWidget(btn, alignment=Qt.AlignRight)
        return card

    def _apply(self, key: str) -> None:
        get_settings().update(theme=key)
        if callable(self.on_theme_changed):
            self.on_theme_changed(key)
