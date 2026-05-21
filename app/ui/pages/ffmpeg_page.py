"""FFmpeg Manager page — status, encoders, install/repair/update."""
from __future__ import annotations

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (
    QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QProgressBar, QPushButton,
    QVBoxLayout, QWidget,
)

from app.core.ffmpeg_detector import detect_status, HARDWARE_ENCODERS
from app.services.ffmpeg_manager import FFmpegInstaller, InstallProgress
from app.ui.components.cards import Card
from app.ui.components.page import Page


class _InstallThread(QThread):
    progress = Signal(object)
    finished_with = Signal(object)

    def __init__(self, repair: bool = False) -> None:
        super().__init__()
        self._repair = repair

    def run(self) -> None:
        installer = FFmpegInstaller(progress_cb=self.progress.emit)
        status = installer.repair() if self._repair else installer.install()
        self.finished_with.emit(status)


class FFmpegPage(Page):
    title = "FFmpeg Manager"
    description = "Detect, install, update, and repair the bundled FFmpeg toolchain."

    def build_ui(self, layout: QVBoxLayout) -> None:
        top = QHBoxLayout()
        top.addWidget(self._build_status_card(), 2)
        top.addWidget(self._build_actions_card(), 1)
        layout.addLayout(top)

        layout.addWidget(self._build_encoders_card(), 1)
        self._refresh_status()

    def _build_status_card(self) -> Card:
        card = Card()
        v = QVBoxLayout(card); v.setContentsMargins(20, 18, 20, 18); v.setSpacing(8)
        title = QLabel("STATUS")
        title.setStyleSheet("color:#9090c0; font-size:11px; letter-spacing:.16em; font-weight:700;")
        v.addWidget(title)
        self.status_value = QLabel("…")
        self.status_value.setStyleSheet("font-size:22px; font-weight:700;")
        v.addWidget(self.status_value)
        self.version_value = QLabel("")
        self.version_value.setStyleSheet("color:#9090c0;")
        v.addWidget(self.version_value)
        self.path_value = QLabel("")
        self.path_value.setStyleSheet("color:#7070a0;")
        self.path_value.setWordWrap(True)
        v.addWidget(self.path_value)
        v.addStretch(1)
        return card

    def _build_actions_card(self) -> Card:
        card = Card()
        v = QVBoxLayout(card); v.setContentsMargins(20, 18, 20, 18); v.setSpacing(10)
        v.addWidget(QLabel("ACTIONS"))

        self.install_btn = QPushButton("Install / Update FFmpeg")
        self.install_btn.setObjectName("primary")
        self.install_btn.clicked.connect(lambda: self._launch(repair=False))

        self.repair_btn = QPushButton("Repair Installation")
        self.repair_btn.clicked.connect(lambda: self._launch(repair=True))

        self.refresh_btn = QPushButton("Refresh Status")
        self.refresh_btn.clicked.connect(self._refresh_status)

        self.progress = QProgressBar(); self.progress.setRange(0, 100); self.progress.setValue(0)
        self.progress.setVisible(False)
        self.progress_label = QLabel("")
        self.progress_label.setStyleSheet("color:#9090c0;")
        self.progress_label.setWordWrap(True)

        for w in (self.install_btn, self.repair_btn, self.refresh_btn,
                  self.progress, self.progress_label):
            v.addWidget(w)
        v.addStretch(1)
        return card

    def _build_encoders_card(self) -> Card:
        card = Card()
        v = QVBoxLayout(card); v.setContentsMargins(20, 18, 20, 18); v.setSpacing(8)
        title = QLabel("DETECTED ENCODERS")
        title.setStyleSheet("color:#9090c0; font-size:11px; letter-spacing:.16em; font-weight:700;")
        v.addWidget(title)
        self.encoders_list = QListWidget()
        v.addWidget(self.encoders_list, 1)
        return card

    def _refresh_status(self) -> None:
        status = detect_status()
        self.encoders_list.clear()
        if status.installed:
            self.status_value.setText("Installed")
            self.status_value.setStyleSheet("font-size:22px; font-weight:700; color:#27d68b;")
            self.version_value.setText(f"Version: {status.version or 'unknown'}")
            self.path_value.setText(status.path or "")
            hw_set = set()
            for vendor, encs in HARDWARE_ENCODERS.items():
                for enc in encs:
                    if enc in status.encoders:
                        hw_set.add(enc)
            for enc in sorted(status.encoders):
                tag = " (HARDWARE)" if enc in hw_set else ""
                item = QListWidgetItem(f"{enc}{tag}")
                self.encoders_list.addItem(item)
        else:
            self.status_value.setText("Not Found")
            self.status_value.setStyleSheet("font-size:22px; font-weight:700; color:#ff4d6d;")
            self.version_value.setText("")
            self.path_value.setText("Install FFmpeg to enable streaming.")

    def _launch(self, repair: bool) -> None:
        self.install_btn.setEnabled(False)
        self.repair_btn.setEnabled(False)
        self.progress.setVisible(True)
        self.progress.setValue(0)
        self.progress_label.setText("Starting…")
        self._thread = _InstallThread(repair=repair)
        self._thread.progress.connect(self._on_progress)
        self._thread.finished_with.connect(self._on_finished)
        self._thread.start()

    def _on_progress(self, p: InstallProgress) -> None:
        self.progress.setValue(int(p.percent))
        self.progress_label.setText(f"{p.stage} — {p.message}")

    def _on_finished(self, _status) -> None:
        self.install_btn.setEnabled(True)
        self.repair_btn.setEnabled(True)
        self.progress.setVisible(False)
        self._refresh_status()
