"""License Manager page."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFormLayout, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton,
    QVBoxLayout, QWidget,
)

from app.core.crypto import stable_device_id
from app.services.license_service import get_license_service
from app.ui.components.cards import Card
from app.ui.components.page import Page


class LicensePage(Page):
    title = "License Manager"
    description = "Activate, deactivate, and inspect the offline license bound to this device."

    def build_ui(self, layout: QVBoxLayout) -> None:
        layout.addWidget(self._build_status_card())
        layout.addWidget(self._build_activate_card())
        layout.addStretch(1)
        self.refresh()

    def _build_status_card(self) -> Card:
        card = Card()
        v = QVBoxLayout(card); v.setContentsMargins(18, 16, 18, 16); v.setSpacing(8)
        v.addWidget(QLabel("LICENSE STATUS"))
        form = QFormLayout(); form.setSpacing(8)
        self.status = QLabel("…")
        self.status.setStyleSheet("font-size:20px; font-weight:700; color:#27d68b;")
        self.device = QLabel(stable_device_id()); self.device.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.expires = QLabel("—")
        self.features = QLabel("—")
        form.addRow("Status:", self.status)
        form.addRow("Device ID:", self.device)
        form.addRow("Expires:", self.expires)
        form.addRow("Features:", self.features)
        v.addLayout(form)

        actions = QHBoxLayout()
        self.deactivate_btn = QPushButton("Deactivate")
        self.deactivate_btn.setObjectName("danger")
        self.deactivate_btn.clicked.connect(self._deactivate)
        actions.addStretch(1)
        actions.addWidget(self.deactivate_btn)
        v.addLayout(actions)
        return card

    def _build_activate_card(self) -> Card:
        card = Card()
        v = QVBoxLayout(card); v.setContentsMargins(18, 16, 18, 16); v.setSpacing(8)
        v.addWidget(QLabel("ACTIVATE LICENSE"))
        row = QHBoxLayout()
        self.key_in = QLineEdit()
        self.key_in.setPlaceholderText("ASMR-...-...-...-...")
        activate = QPushButton("Activate")
        activate.setObjectName("primary")
        activate.clicked.connect(self._activate)
        row.addWidget(self.key_in, 1); row.addWidget(activate)
        v.addLayout(row)
        return card

    def refresh(self) -> None:
        info = get_license_service().current()
        if info.valid:
            self.status.setText(info.status_label())
            self.status.setStyleSheet("font-size:20px; font-weight:700; color:#27d68b;")
        else:
            self.status.setText(info.error or "Not activated.")
            self.status.setStyleSheet("font-size:20px; font-weight:700; color:#ff4d6d;")
        self.expires.setText(info.expires_on.isoformat() if info.expires_on else "Lifetime")
        self.features.setText(", ".join(info.features or []) or "—")

    def _activate(self) -> None:
        info = get_license_service().activate(self.key_in.text().strip())
        self.refresh()
        if not info.valid:
            box = QMessageBox(self)
            box.setText(info.error or "Activation failed.")
            box.setIcon(QMessageBox.Warning)
            box.setStyleSheet("background:#0d0d24; color:#e8e8ff;")
            box.exec()

    def _deactivate(self) -> None:
        get_license_service().deactivate()
        self.refresh()
