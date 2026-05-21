"""Remote Control page — surfaces the URL, token, and live status of the web dashboard."""
from __future__ import annotations

import socket
import threading
import urllib.parse

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QPushButton, QVBoxLayout,
    QWidget,
)

from app.config.settings import get_settings
from app.services.remote_server import get_remote_server
from app.ui.components.cards import Card
from app.ui.components.page import Page


class RemotePage(Page):
    title = "Remote Control"
    description = "Run the dashboard from another device on your LAN or over a reverse proxy."

    def build_ui(self, layout: QVBoxLayout) -> None:
        layout.addWidget(self._build_status_card())
        layout.addWidget(self._build_token_card())
        layout.addWidget(self._build_help_card(), 1)
        self._timer = QTimer(self); self._timer.timeout.connect(self.refresh); self._timer.start(4000)
        self.refresh()

    def _build_status_card(self) -> Card:
        card = Card()
        v = QVBoxLayout(card); v.setContentsMargins(18, 16, 18, 16); v.setSpacing(8)
        v.addWidget(QLabel("STATUS"))
        self.status = QLabel("…")
        self.status.setStyleSheet("font-size:20px; font-weight:700;")
        v.addWidget(self.status)

        row = QHBoxLayout()
        self.url_in = QLineEdit(); self.url_in.setReadOnly(True)
        copy = QPushButton("Copy")
        copy.clicked.connect(lambda: QGuiApplication.clipboard().setText(self.url_in.text()))
        row.addWidget(QLabel("Dashboard URL:"))
        row.addWidget(self.url_in, 1)
        row.addWidget(copy)
        v.addLayout(row)

        ctrl = QHBoxLayout()
        self.start_btn = QPushButton("Start Server")
        self.start_btn.setObjectName("primary")
        self.start_btn.clicked.connect(self._start_server)
        self.stop_btn = QPushButton("Stop Server")
        self.stop_btn.setObjectName("danger")
        self.stop_btn.clicked.connect(self._stop_server)
        ctrl.addWidget(self.start_btn)
        ctrl.addWidget(self.stop_btn)
        ctrl.addStretch(1)
        v.addLayout(ctrl)
        return card

    def _build_token_card(self) -> Card:
        card = Card()
        v = QVBoxLayout(card); v.setContentsMargins(18, 16, 18, 16); v.setSpacing(8)
        v.addWidget(QLabel("ACCESS TOKEN"))
        row = QHBoxLayout()
        self.token_in = QLineEdit(get_settings().data.remote_token)
        self.token_in.setReadOnly(True)
        regen = QPushButton("Rotate Token")
        regen.clicked.connect(self._rotate)
        row.addWidget(self.token_in, 1); row.addWidget(regen)
        v.addLayout(row)
        return card

    def _build_help_card(self) -> Card:
        card = Card()
        v = QVBoxLayout(card); v.setContentsMargins(18, 16, 18, 16); v.setSpacing(8)
        v.addWidget(QLabel("HOW TO USE"))
        help_text = QPlainTextEdit()
        help_text.setReadOnly(True)
        help_text.setPlainText(
            "1. Make sure 'Remote web dashboard' is enabled in Settings.\n"
            "2. Forward TCP/<port> from your LAN/router if you want WAN access.\n"
            "3. Open the dashboard URL above on your phone/tablet/laptop.\n"
            "4. Append ?token=… or send X-Asmr-Token header for API calls.\n\n"
            "The dashboard refreshes the channel list every 10 seconds and streams "
            "live CPU/RAM/Bandwidth metrics via the /ws/live WebSocket."
        )
        v.addWidget(help_text, 1)
        return card

    def refresh(self) -> None:
        s = get_settings().data
        host = self._lan_ip() if s.remote_host in ("0.0.0.0", "") else s.remote_host
        url = f"http://{host}:{s.remote_port}/?token={urllib.parse.quote(s.remote_token)}"
        self.url_in.setText(url)
        is_running = self._server_alive(s.remote_port)
        if is_running:
            self.status.setText("Online")
            self.status.setStyleSheet("font-size:20px; font-weight:700; color:#27d68b;")
        else:
            self.status.setText("Offline")
            self.status.setStyleSheet("font-size:20px; font-weight:700; color:#ff4d6d;")

    def _lan_ip(self) -> str:
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.connect(("8.8.8.8", 80))
                return s.getsockname()[0]
        except OSError:
            return "127.0.0.1"

    def _server_alive(self, port: int) -> bool:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.4):
                return True
        except OSError:
            return False

    def _start_server(self) -> None:
        get_remote_server().start()
        self.refresh()

    def _stop_server(self) -> None:
        get_remote_server().stop()
        self.refresh()

    def _rotate(self) -> None:
        import secrets
        new_token = secrets.token_urlsafe(24)
        get_settings().update(remote_token=new_token)
        self.token_in.setText(new_token)
        self.refresh()
