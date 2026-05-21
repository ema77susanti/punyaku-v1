"""API Manager — YouTube OAuth + OpenAI key + AI metadata generator."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (
    QFileDialog, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPlainTextEdit,
    QPushButton, QVBoxLayout, QWidget,
)

from app.config.settings import get_settings
from app.services.ai_service import AIService, AIServiceError, GeneratedMetadata
from app.services.youtube_api import YouTubeAPI, YouTubeAPIError
from app.ui.components.cards import Card
from app.ui.components.page import Page


class _OAuthThread(QThread):
    completed = Signal(str)
    failed = Signal(str)

    def run(self) -> None:
        try:
            YouTubeAPI().authorise_interactive()
            self.completed.emit("YouTube OAuth completed.")
        except YouTubeAPIError as exc:
            self.failed.emit(str(exc))


class _AIThread(QThread):
    completed = Signal(object)
    failed = Signal(str)

    def __init__(self, theme: str, language: str) -> None:
        super().__init__()
        self._theme = theme
        self._language = language

    def run(self) -> None:
        try:
            data = AIService().generate_metadata(theme=self._theme, language=self._language)
            self.completed.emit(data)
        except AIServiceError as exc:
            self.failed.emit(str(exc))


class APIManagerPage(Page):
    title = "API Manager"
    description = "Configure YouTube OAuth + AI integrations. Credentials never leave this machine."

    def build_ui(self, layout: QVBoxLayout) -> None:
        layout.addWidget(self._build_youtube_card())
        layout.addWidget(self._build_openai_card())
        layout.addWidget(self._build_ai_demo_card(), 1)

    def _build_youtube_card(self) -> Card:
        card = Card()
        v = QVBoxLayout(card); v.setContentsMargins(18, 16, 18, 16); v.setSpacing(8)
        v.addWidget(QLabel("YOUTUBE DATA API V3"))

        row = QHBoxLayout()
        self.yt_path = QLineEdit(get_settings().data.youtube_client_secret_path)
        self.yt_path.setPlaceholderText("Path to client_secret.json (Google Cloud OAuth)")
        browse = QPushButton("Browse…")
        browse.clicked.connect(self._browse_secret)
        save = QPushButton("Save")
        save.clicked.connect(self._save_yt_path)
        row.addWidget(self.yt_path, 1)
        row.addWidget(browse)
        row.addWidget(save)
        v.addLayout(row)

        actions = QHBoxLayout()
        self.connect_btn = QPushButton("Authorise YouTube")
        self.connect_btn.setObjectName("primary")
        self.connect_btn.clicked.connect(self._oauth)
        self.status = QLabel("Not connected.")
        self.status.setStyleSheet("color:#9090c0;")
        actions.addWidget(self.connect_btn)
        actions.addWidget(self.status, 1)
        v.addLayout(actions)

        if YouTubeAPI().is_authorised():
            self.status.setText("Connected (token cached on disk).")
            self.status.setStyleSheet("color:#27d68b;")

        return card

    def _build_openai_card(self) -> Card:
        card = Card()
        v = QVBoxLayout(card); v.setContentsMargins(18, 16, 18, 16); v.setSpacing(8)
        v.addWidget(QLabel("OPENAI API"))

        row = QHBoxLayout()
        self.openai_key = QLineEdit(get_settings().data.openai_api_key)
        self.openai_key.setEchoMode(QLineEdit.Password)
        self.openai_key.setPlaceholderText("sk-...")
        self.model = QLineEdit(get_settings().data.ai_model)
        save = QPushButton("Save")
        save.clicked.connect(self._save_openai)
        row.addWidget(QLabel("API key:"))
        row.addWidget(self.openai_key, 1)
        row.addWidget(QLabel("Model:"))
        row.addWidget(self.model)
        row.addWidget(save)
        v.addLayout(row)
        return card

    def _build_ai_demo_card(self) -> Card:
        card = Card()
        v = QVBoxLayout(card); v.setContentsMargins(18, 16, 18, 16); v.setSpacing(8)
        v.addWidget(QLabel("AI METADATA GENERATOR"))

        row = QHBoxLayout()
        self.theme_in = QLineEdit("ASMR Triggers — Tingles & Relaxation")
        self.lang_in = QLineEdit("en")
        gen = QPushButton("Generate")
        gen.setObjectName("primary")
        gen.clicked.connect(self._generate)
        row.addWidget(QLabel("Theme:")); row.addWidget(self.theme_in, 2)
        row.addWidget(QLabel("Lang:")); row.addWidget(self.lang_in)
        row.addWidget(gen)
        v.addLayout(row)

        self.output = QPlainTextEdit()
        self.output.setReadOnly(True)
        self.output.setStyleSheet("font-family:'Cascadia Mono','Consolas',monospace; background:#0a0a18;")
        v.addWidget(self.output, 1)
        return card

    def _browse_secret(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Select client_secret.json", "",
                                              "JSON files (*.json);;All files (*.*)")
        if path:
            self.yt_path.setText(path)

    def _save_yt_path(self) -> None:
        get_settings().update(youtube_client_secret_path=self.yt_path.text().strip())

    def _save_openai(self) -> None:
        get_settings().update(
            openai_api_key=self.openai_key.text().strip(),
            ai_model=self.model.text().strip() or "gpt-4o-mini",
        )

    def _oauth(self) -> None:
        path = self.yt_path.text().strip()
        if not path or not Path(path).exists():
            self._error("Configure a valid client_secret.json path first.")
            return
        get_settings().update(youtube_client_secret_path=path)
        self.connect_btn.setEnabled(False)
        self.status.setText("Opening browser…")
        self._thread = _OAuthThread()
        self._thread.completed.connect(self._oauth_ok)
        self._thread.failed.connect(self._oauth_fail)
        self._thread.start()

    def _oauth_ok(self, msg: str) -> None:
        self.connect_btn.setEnabled(True)
        self.status.setText(msg)
        self.status.setStyleSheet("color:#27d68b;")

    def _oauth_fail(self, msg: str) -> None:
        self.connect_btn.setEnabled(True)
        self.status.setText(msg)
        self.status.setStyleSheet("color:#ff4d6d;")

    def _generate(self) -> None:
        self.output.setPlainText("Generating…")
        self._ai_thread = _AIThread(self.theme_in.text().strip(), self.lang_in.text().strip())
        self._ai_thread.completed.connect(self._ai_done)
        self._ai_thread.failed.connect(lambda msg: self.output.setPlainText(f"ERROR: {msg}"))
        self._ai_thread.start()

    def _ai_done(self, data: GeneratedMetadata) -> None:
        self.output.setPlainText(
            f"TITLE:\n{data.title}\n\n"
            f"DESCRIPTION:\n{data.description}\n\n"
            f"HASHTAGS:\n{' '.join(data.hashtags)}\n\n"
            f"THUMBNAIL PROMPT:\n{data.thumbnail_prompt}"
        )

    def _error(self, msg: str) -> None:
        box = QMessageBox(self)
        box.setText(msg)
        box.setIcon(QMessageBox.Warning)
        box.setStyleSheet("background:#0d0d24; color:#e8e8ff;")
        box.exec()
