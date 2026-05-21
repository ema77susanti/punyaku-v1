"""Theme palette + global QSS loader."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QFile, QTextStream


@dataclass(frozen=True)
class Palette:
    name: str
    bg_primary: str
    bg_secondary: str
    bg_card: str
    accent: str
    accent_alt: str
    border: str
    text_primary: str
    text_secondary: str
    success: str
    warning: str
    danger: str


PALETTES: dict[str, Palette] = {
    "cyberpunk": Palette(
        name="cyberpunk",
        bg_primary="#070718",
        bg_secondary="#0d0d24",
        bg_card="#13132d",
        accent="#a050ff",
        accent_alt="#22d3ff",
        border="#2a2a55",
        text_primary="#e8e8ff",
        text_secondary="#9090c0",
        success="#27d68b",
        warning="#ffb13c",
        danger="#ff4d6d",
    ),
    "midnight": Palette(
        name="midnight",
        bg_primary="#04060d",
        bg_secondary="#0a1020",
        bg_card="#11182c",
        accent="#5577ff",
        accent_alt="#3ddcff",
        border="#1d2640",
        text_primary="#e6ecff",
        text_secondary="#7d8aab",
        success="#27d68b",
        warning="#ffb13c",
        danger="#ff5470",
    ),
    "purple_neon": Palette(
        name="purple_neon",
        bg_primary="#0d0820",
        bg_secondary="#1a103a",
        bg_card="#241548",
        accent="#bb44ff",
        accent_alt="#ff45e2",
        border="#3a2566",
        text_primary="#ffe8ff",
        text_secondary="#b48ed0",
        success="#42f59e",
        warning="#ffb13c",
        danger="#ff4d6d",
    ),
    "dark_premium": Palette(
        name="dark_premium",
        bg_primary="#0a0a0a",
        bg_secondary="#15151c",
        bg_card="#1d1d28",
        accent="#dbb267",
        accent_alt="#f6e3aa",
        border="#34343f",
        text_primary="#f1f1f1",
        text_secondary="#a8a8b2",
        success="#3fd07f",
        warning="#ffb13c",
        danger="#ef4866",
    ),
}


def build_qss(p: Palette) -> str:
    return f"""
    /* ---------------- root ---------------- */
    QWidget {{
        background-color: {p.bg_primary};
        color: {p.text_primary};
        font-family: 'Segoe UI', 'Inter', 'Helvetica Neue', sans-serif;
        font-size: 13px;
        selection-background-color: {p.accent};
        selection-color: #ffffff;
    }}
    QMainWindow, QDialog {{ background-color: {p.bg_primary}; }}

    /* --------------- sidebar -------------- */
    #sidebar {{
        background-color: {p.bg_secondary};
        border-right: 1px solid {p.border};
    }}
    QPushButton#navButton {{
        text-align: left;
        padding: 12px 18px 12px 22px;
        background-color: transparent;
        border-left: 3px solid transparent;
        color: {p.text_secondary};
        font-weight: 600;
        letter-spacing: 0.04em;
    }}
    QPushButton#navButton:hover {{
        background-color: rgba(160, 80, 255, 0.10);
        color: {p.text_primary};
    }}
    QPushButton#navButton:checked {{
        background-color: rgba(160, 80, 255, 0.16);
        color: {p.text_primary};
        border-left: 3px solid {p.accent};
    }}

    /* --------------- titlebar ------------- */
    #titlebar {{
        background-color: {p.bg_secondary};
        border-bottom: 1px solid {p.border};
    }}
    QPushButton#windowControl {{
        background-color: transparent;
        border: none;
        color: {p.text_secondary};
        padding: 4px 12px;
        font-size: 14px;
    }}
    QPushButton#windowControl:hover {{ color: {p.text_primary}; background: rgba(255,255,255,0.06); }}
    QPushButton#windowControlClose:hover {{ background: {p.danger}; color: white; }}

    /* --------------- cards ---------------- */
    QFrame#card, QFrame#statCard {{
        background-color: {p.bg_card};
        border: 1px solid {p.border};
        border-radius: 14px;
    }}
    QLabel#cardTitle {{
        color: {p.text_secondary};
        font-size: 11px;
        letter-spacing: 0.16em;
        font-weight: 700;
    }}
    QLabel#cardValue {{
        color: {p.text_primary};
        font-size: 24px;
        font-weight: 700;
    }}
    QLabel#cardSubtitle {{ color: {p.text_secondary}; font-size: 11px; }}

    /* --------------- buttons -------------- */
    QPushButton {{
        background-color: {p.bg_card};
        color: {p.text_primary};
        border: 1px solid {p.border};
        padding: 8px 18px;
        border-radius: 10px;
    }}
    QPushButton:hover {{ border-color: {p.accent}; color: {p.text_primary}; }}
    QPushButton:pressed {{ background-color: rgba(160, 80, 255, 0.16); }}
    QPushButton:disabled {{ color: {p.text_secondary}; border-color: {p.border}; }}

    QPushButton#primary {{
        background-color: {p.accent};
        color: #ffffff;
        border: 0;
        font-weight: 700;
    }}
    QPushButton#primary:hover {{ background-color: {p.accent_alt}; color: #08081a; }}
    QPushButton#primary:disabled {{ background-color: #555570; color: #aaaab0; }}

    QPushButton#danger {{ background-color: {p.danger}; color: white; border: 0; font-weight: 700; }}
    QPushButton#danger:hover {{ background-color: #ff7090; }}

    QPushButton#ghost {{ background-color: transparent; border: 1px solid {p.border}; }}

    /* --------------- inputs --------------- */
    QLineEdit, QPlainTextEdit, QTextEdit, QSpinBox, QDoubleSpinBox, QComboBox {{
        background-color: {p.bg_card};
        border: 1px solid {p.border};
        border-radius: 9px;
        padding: 6px 10px;
        color: {p.text_primary};
        selection-background-color: {p.accent};
    }}
    QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus,
    QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus {{
        border: 1px solid {p.accent};
    }}
    QComboBox::drop-down {{ width: 22px; border: 0; }}
    QComboBox QAbstractItemView {{
        background-color: {p.bg_secondary};
        border: 1px solid {p.border};
        selection-background-color: {p.accent};
        selection-color: white;
        outline: 0;
    }}
    QCheckBox::indicator {{
        width: 16px; height: 16px; border-radius: 4px;
        border: 1px solid {p.border}; background: {p.bg_secondary};
    }}
    QCheckBox::indicator:checked {{
        background: {p.accent}; border-color: {p.accent};
    }}

    /* --------------- tables --------------- */
    QHeaderView::section {{
        background-color: {p.bg_secondary};
        color: {p.text_secondary};
        padding: 8px 10px;
        border: 0;
        border-bottom: 1px solid {p.border};
        font-weight: 600;
    }}
    QTableWidget, QListWidget {{
        background-color: {p.bg_card};
        alternate-background-color: {p.bg_secondary};
        gridline-color: {p.border};
        border: 1px solid {p.border};
        border-radius: 10px;
        outline: 0;
    }}
    QTableWidget::item:selected, QListWidget::item:selected {{
        background-color: rgba(160, 80, 255, 0.20);
        color: {p.text_primary};
    }}

    /* --------------- tabs ----------------- */
    QTabBar::tab {{
        background: transparent;
        color: {p.text_secondary};
        padding: 8px 18px;
        margin-right: 4px;
        border-radius: 8px 8px 0 0;
        font-weight: 600;
    }}
    QTabBar::tab:selected {{
        color: {p.text_primary};
        background-color: {p.bg_card};
        border-bottom: 2px solid {p.accent};
    }}
    QTabWidget::pane {{ border: 1px solid {p.border}; border-radius: 10px; background: {p.bg_card}; }}

    /* --------------- scrollbar ------------ */
    QScrollBar:vertical {{ width: 10px; background: {p.bg_primary}; }}
    QScrollBar:horizontal {{ height: 10px; background: {p.bg_primary}; }}
    QScrollBar::handle:vertical, QScrollBar::handle:horizontal {{
        background: {p.border}; border-radius: 5px; min-height: 30px;
    }}
    QScrollBar::handle:vertical:hover, QScrollBar::handle:horizontal:hover {{
        background: {p.accent};
    }}
    QScrollBar::add-line, QScrollBar::sub-line {{ background: none; border: none; }}

    /* --------------- progress ------------- */
    QProgressBar {{
        background: {p.bg_secondary};
        border: 1px solid {p.border};
        border-radius: 8px;
        text-align: center;
        color: {p.text_primary};
    }}
    QProgressBar::chunk {{
        background-color: {p.accent};
        border-radius: 8px;
    }}

    /* --------------- tooltips ------------- */
    QToolTip {{
        background-color: {p.bg_secondary};
        color: {p.text_primary};
        border: 1px solid {p.accent};
        border-radius: 6px;
        padding: 6px 10px;
    }}

    /* --------------- menus ---------------- */
    QMenu {{ background: {p.bg_secondary}; border: 1px solid {p.border}; }}
    QMenu::item:selected {{ background: rgba(160, 80, 255, 0.22); }}

    /* --------------- status indicators ---- */
    QLabel#dotLive {{ color: {p.success}; font-size: 14px; }}
    QLabel#dotOffline {{ color: {p.text_secondary}; font-size: 14px; }}
    QLabel#dotError {{ color: {p.danger}; font-size: 14px; }}
    QLabel#dotWarn {{ color: {p.warning}; font-size: 14px; }}
    """


def load_palette(name: str) -> Palette:
    return PALETTES.get(name, PALETTES["cyberpunk"])


def apply_theme(app, name: str) -> Palette:
    """Apply ``name`` palette to ``QApplication`` and return the palette used."""
    pal = load_palette(name)
    app.setStyleSheet(build_qss(pal))
    return pal
