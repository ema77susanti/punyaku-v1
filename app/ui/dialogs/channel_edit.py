"""Channel create / edit modal."""
from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout,
    QHBoxLayout, QLabel, QLineEdit, QPushButton, QSpinBox, QTextEdit, QVBoxLayout,
    QWidget,
)

from app.core.crypto import decrypt, encrypt, mask
from app.database.models import Channel, StreamPlatform


_DEFAULT_INGEST = {
    StreamPlatform.YOUTUBE: "rtmp://a.rtmp.youtube.com/live2",
    StreamPlatform.TWITCH:  "rtmp://live.twitch.tv/app",
    StreamPlatform.FACEBOOK: "rtmps://live-api-s.facebook.com:443/rtmp",
    StreamPlatform.TIKTOK:   "rtmp://push.tiktokcdn.com/live",
    StreamPlatform.CUSTOM:   "rtmp://your-server/app",
}


class ChannelEditDialog(QDialog):
    def __init__(self, channel: Optional[Channel] = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Edit Channel" if channel else "New Channel")
        self.setModal(True)
        self.setMinimumWidth(580)
        self.setStyleSheet("background:#0d0d24; color:#e8e8ff;")

        self._channel = channel
        self._build()

    def _build(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 22, 22, 18)
        layout.setSpacing(14)

        form = QFormLayout()
        form.setSpacing(10)

        self.name_in = QLineEdit(self._channel.name if self._channel else "")
        form.addRow("Name", self.name_in)

        self.platform_in = QComboBox()
        for p in StreamPlatform:
            self.platform_in.addItem(p.value.capitalize(), p)
        if self._channel:
            self.platform_in.setCurrentText(self._channel.platform.value.capitalize())
        self.platform_in.currentIndexChanged.connect(self._on_platform_change)
        form.addRow("Platform", self.platform_in)

        self.rtmp_in = QLineEdit(self._channel.rtmp_url if self._channel else _DEFAULT_INGEST[StreamPlatform.YOUTUBE])
        form.addRow("RTMP URL", self.rtmp_in)

        key_row = QHBoxLayout()
        self.stream_key_in = QLineEdit()
        self.stream_key_in.setPlaceholderText("Stream key (stored encrypted)")
        if self._channel and self._channel.stream_key_encrypted:
            self.stream_key_in.setText(decrypt(self._channel.stream_key_encrypted))
        self.stream_key_in.setEchoMode(QLineEdit.Password)
        toggle = QPushButton("Show")
        toggle.setCheckable(True)
        toggle.toggled.connect(lambda on: self.stream_key_in.setEchoMode(QLineEdit.Normal if on else QLineEdit.Password))
        key_row.addWidget(self.stream_key_in, 1)
        key_row.addWidget(toggle)
        wrap = QWidget(); wrap.setLayout(key_row)
        form.addRow("Stream Key", wrap)

        self.title_in = QLineEdit(self._channel.title if self._channel else "ASMR — 24/7 Tingles")
        form.addRow("Stream Title", self.title_in)

        self.desc_in = QTextEdit()
        self.desc_in.setFixedHeight(80)
        self.desc_in.setPlainText(self._channel.description if self._channel else "")
        form.addRow("Description", self.desc_in)

        self.tags_in = QLineEdit(self._channel.tags if self._channel else "asmr, relax, sleep")
        form.addRow("Tags (comma)", self.tags_in)

        # Encoder overrides
        self.width_in = QSpinBox(); self.width_in.setRange(320, 7680); self.width_in.setValue(self._channel.width or 1920 if self._channel else 1920)
        self.height_in = QSpinBox(); self.height_in.setRange(240, 4320); self.height_in.setValue(self._channel.height or 1080 if self._channel else 1080)
        self.fps_in = QSpinBox(); self.fps_in.setRange(15, 120); self.fps_in.setValue(self._channel.fps or 30 if self._channel else 30)
        self.vbitrate_in = QSpinBox(); self.vbitrate_in.setRange(500, 30000); self.vbitrate_in.setSingleStep(250); self.vbitrate_in.setSuffix(" kbps")
        self.vbitrate_in.setValue(self._channel.video_bitrate_kbps or 4500 if self._channel else 4500)
        self.abitrate_in = QSpinBox(); self.abitrate_in.setRange(64, 320); self.abitrate_in.setSuffix(" kbps")
        self.abitrate_in.setValue(self._channel.audio_bitrate_kbps or 160 if self._channel else 160)

        wh = QHBoxLayout(); wh.addWidget(self.width_in); wh.addWidget(QLabel("×")); wh.addWidget(self.height_in)
        ww = QWidget(); ww.setLayout(wh)
        form.addRow("Resolution", ww)
        form.addRow("FPS", self.fps_in)
        form.addRow("Video bitrate", self.vbitrate_in)
        form.addRow("Audio bitrate", self.abitrate_in)

        self.encoder_in = QComboBox()
        for cand in ("auto", "libx264", "h264_nvenc", "h264_amf", "h264_qsv", "h264_videotoolbox"):
            self.encoder_in.addItem(cand)
        if self._channel and self._channel.encoder_codec:
            self.encoder_in.setCurrentText(self._channel.encoder_codec)
        form.addRow("Encoder", self.encoder_in)

        self.auto_reconnect_in = QCheckBox("Auto reconnect on RTMP failure")
        self.auto_reconnect_in.setChecked(self._channel.auto_reconnect if self._channel else True)
        self.auto_restart_in = QCheckBox("Auto-restart by watchdog if process dies")
        self.auto_restart_in.setChecked(self._channel.auto_restart_on_failure if self._channel else True)
        self.loudnorm_in = QCheckBox("Loudness normalisation")
        self.loudnorm_in.setChecked(self._channel.loudnorm if self._channel else True)
        self.enabled_in = QCheckBox("Channel enabled")
        self.enabled_in.setChecked(self._channel.enabled if self._channel else True)

        for w in (self.auto_reconnect_in, self.auto_restart_in, self.loudnorm_in, self.enabled_in):
            form.addRow("", w)

        layout.addLayout(form)

        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self._submit)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self._buttons = buttons

    def _on_platform_change(self) -> None:
        platform = self.platform_in.currentData()
        # Only swap if user hasn't customised.
        for default in _DEFAULT_INGEST.values():
            if self.rtmp_in.text().strip() == default:
                self.rtmp_in.setText(_DEFAULT_INGEST[platform])
                return
        if not self._channel:
            self.rtmp_in.setText(_DEFAULT_INGEST[platform])

    def values(self) -> dict:
        encoder = self.encoder_in.currentText()
        return {
            "name": self.name_in.text().strip(),
            "platform": self.platform_in.currentData(),
            "rtmp_url": self.rtmp_in.text().strip(),
            "stream_key_encrypted": encrypt(self.stream_key_in.text().strip()),
            "title": self.title_in.text().strip(),
            "description": self.desc_in.toPlainText().strip(),
            "tags": self.tags_in.text().strip(),
            "encoder_codec": None if encoder == "auto" else encoder,
            "width": int(self.width_in.value()),
            "height": int(self.height_in.value()),
            "fps": int(self.fps_in.value()),
            "video_bitrate_kbps": int(self.vbitrate_in.value()),
            "audio_bitrate_kbps": int(self.abitrate_in.value()),
            "auto_reconnect": self.auto_reconnect_in.isChecked(),
            "auto_restart_on_failure": self.auto_restart_in.isChecked(),
            "loudnorm": self.loudnorm_in.isChecked(),
            "enabled": self.enabled_in.isChecked(),
        }

    def _submit(self) -> None:
        if not self.name_in.text().strip():
            self.name_in.setFocus()
            return
        self.accept()
