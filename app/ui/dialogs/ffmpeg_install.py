"""Modal that downloads & installs FFmpeg with a progress bar."""
from __future__ import annotations

import threading

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (
    QDialog, QHBoxLayout, QLabel, QProgressBar, QPushButton, QVBoxLayout, QWidget,
)

from app.services.ffmpeg_manager import FFmpegInstaller, InstallProgress


class _Worker(QThread):
    progress = Signal(object)
    finished_with = Signal(object)

    def run(self) -> None:
        installer = FFmpegInstaller(progress_cb=self.progress.emit)
        status = installer.install()
        self.finished_with.emit(status)


class FFmpegInstallDialog(QDialog):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Install FFmpeg")
        self.setModal(True)
        self.setMinimumWidth(520)
        self.setStyleSheet("background:#0d0d24; color:#e8e8ff;")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 28, 28, 22)
        layout.setSpacing(14)

        title = QLabel("FFmpeg is required")
        title.setStyleSheet("font-size:18px; font-weight:700;")
        layout.addWidget(title)

        body = QLabel(
            "ASMR Broadcaster needs FFmpeg to encode and push live streams.\n"
            "Click Install to download the official static build for this platform."
        )
        body.setWordWrap(True)
        body.setStyleSheet("color:#9090c0;")
        layout.addWidget(body)

        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        layout.addWidget(self.progress)

        self.status_label = QLabel("Ready.")
        self.status_label.setStyleSheet("color:#9090c0;")
        layout.addWidget(self.status_label)

        btn_row = QHBoxLayout()
        btn_row.addStretch(1)
        self.cancel_btn = QPushButton("Cancel")
        self.cancel_btn.clicked.connect(self.reject)
        self.install_btn = QPushButton("Install FFmpeg")
        self.install_btn.setObjectName("primary")
        self.install_btn.clicked.connect(self._start)
        btn_row.addWidget(self.cancel_btn)
        btn_row.addWidget(self.install_btn)
        layout.addLayout(btn_row)

        self._worker: _Worker | None = None

    def _start(self) -> None:
        self.install_btn.setEnabled(False)
        self.cancel_btn.setEnabled(False)
        self._worker = _Worker(self)
        self._worker.progress.connect(self._on_progress)
        self._worker.finished_with.connect(self._on_finished)
        self._worker.start()

    def _on_progress(self, p: InstallProgress) -> None:
        self.progress.setValue(int(p.percent))
        self.status_label.setText(f"{p.stage.title()} — {p.message}")

    def _on_finished(self, status) -> None:
        if status.installed:
            self.status_label.setText(f"FFmpeg {status.version or ''} installed at {status.path}.")
            self.install_btn.setText("Close")
            self.install_btn.setEnabled(True)
            self.install_btn.clicked.disconnect()
            self.install_btn.clicked.connect(self.accept)
        else:
            self.status_label.setText("Install failed — see logs for details.")
            self.install_btn.setEnabled(True)
            self.cancel_btn.setEnabled(True)
