"""Default encoder settings page — drives streaming/encoder defaults."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDoubleSpinBox, QFormLayout, QHBoxLayout, QLabel,
    QPushButton, QSpinBox, QVBoxLayout, QWidget,
)

from app.config.settings import EncoderProfile, StreamingDefaults, get_settings
from app.ui.components.cards import Card
from app.ui.components.page import Page


class EncoderPage(Page):
    title = "Encoder Settings"
    description = "Defaults applied to every channel that doesn't override its own values."

    def build_ui(self, layout: QVBoxLayout) -> None:
        s = get_settings().data
        layout.addWidget(self._build_video_card(s))
        layout.addWidget(self._build_audio_card(s))

        actions = QHBoxLayout()
        save = QPushButton("Save Defaults")
        save.setObjectName("primary")
        save.clicked.connect(self._save)
        actions.addStretch(1)
        actions.addWidget(save)
        layout.addLayout(actions)

    def _build_video_card(self, s) -> Card:
        card = Card()
        v = QVBoxLayout(card); v.setContentsMargins(18, 16, 18, 16); v.setSpacing(8)
        v.addWidget(QLabel("VIDEO ENCODER DEFAULTS"))
        form = QFormLayout(); form.setSpacing(10)

        self.codec = QComboBox()
        for c in ("libx264", "h264_nvenc", "h264_amf", "h264_qsv", "libx265", "hevc_nvenc"):
            self.codec.addItem(c)
        self.codec.setCurrentText(s.encoder.codec)
        form.addRow("Codec", self.codec)

        self.preset = QComboBox()
        for p in ("ultrafast", "superfast", "veryfast", "faster", "fast", "medium"):
            self.preset.addItem(p)
        self.preset.setCurrentText(s.encoder.preset)
        form.addRow("Preset", self.preset)

        self.width = QSpinBox(); self.width.setRange(320, 7680); self.width.setValue(s.streaming.width)
        self.height = QSpinBox(); self.height.setRange(240, 4320); self.height.setValue(s.streaming.height)
        form.addRow("Width", self.width)
        form.addRow("Height", self.height)

        self.fps = QSpinBox(); self.fps.setRange(15, 120); self.fps.setValue(s.streaming.fps)
        form.addRow("FPS", self.fps)

        self.vbr = QSpinBox(); self.vbr.setRange(500, 30000); self.vbr.setValue(s.streaming.video_bitrate_kbps)
        self.vbr.setSuffix(" kbps")
        form.addRow("Video bitrate", self.vbr)

        self.maxbr = QSpinBox(); self.maxbr.setRange(500, 35000); self.maxbr.setValue(s.streaming.maxrate_kbps)
        self.maxbr.setSuffix(" kbps")
        form.addRow("Maxrate", self.maxbr)

        self.buf = QSpinBox(); self.buf.setRange(500, 60000); self.buf.setValue(s.streaming.bufsize_kbps)
        self.buf.setSuffix(" kbps")
        form.addRow("Bufsize", self.buf)

        self.keyint = QSpinBox(); self.keyint.setRange(1, 10); self.keyint.setValue(s.encoder.keyint_seconds)
        self.keyint.setSuffix(" sec")
        form.addRow("Keyframe interval", self.keyint)

        v.addLayout(form)
        return card

    def _build_audio_card(self, s) -> Card:
        card = Card()
        v = QVBoxLayout(card); v.setContentsMargins(18, 16, 18, 16); v.setSpacing(8)
        v.addWidget(QLabel("AUDIO ENCODER DEFAULTS"))
        form = QFormLayout(); form.setSpacing(10)

        self.acodec = QComboBox()
        for c in ("aac", "libfdk_aac", "libopus"):
            self.acodec.addItem(c)
        self.acodec.setCurrentText(s.encoder.audio_codec)
        form.addRow("Audio codec", self.acodec)

        self.abr = QSpinBox(); self.abr.setRange(64, 320); self.abr.setValue(s.encoder.audio_bitrate_kbps)
        self.abr.setSuffix(" kbps")
        form.addRow("Audio bitrate", self.abr)

        self.sample = QComboBox()
        for r in (44100, 48000):
            self.sample.addItem(str(r), r)
        self.sample.setCurrentText(str(s.encoder.audio_sample_rate))
        form.addRow("Sample rate", self.sample)

        self.loudnorm = QCheckBox("Loudness normalisation (loudnorm filter)")
        self.loudnorm.setChecked(s.streaming.loudnorm)
        form.addRow("", self.loudnorm)

        self.crossfade = QDoubleSpinBox()
        self.crossfade.setRange(0.0, 5.0); self.crossfade.setSingleStep(0.5)
        self.crossfade.setSuffix(" sec")
        self.crossfade.setValue(s.streaming.crossfade_seconds)
        form.addRow("Crossfade", self.crossfade)

        v.addLayout(form)
        return card

    def _save(self) -> None:
        s = get_settings()
        data = s.data
        data.encoder = EncoderProfile(
            codec=self.codec.currentText(),
            preset=self.preset.currentText(),
            keyint_seconds=int(self.keyint.value()),
            audio_codec=self.acodec.currentText(),
            audio_bitrate_kbps=int(self.abr.value()),
            audio_sample_rate=int(self.sample.currentData()),
        )
        data.streaming = StreamingDefaults(
            width=int(self.width.value()),
            height=int(self.height.value()),
            fps=int(self.fps.value()),
            video_bitrate_kbps=int(self.vbr.value()),
            maxrate_kbps=int(self.maxbr.value()),
            bufsize_kbps=int(self.buf.value()),
            crossfade_seconds=float(self.crossfade.value()),
            loudnorm=self.loudnorm.isChecked(),
        )
        s.save()
