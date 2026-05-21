"""Application settings page."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QFormLayout, QHBoxLayout, QLabel, QPushButton,
    QSpinBox, QVBoxLayout, QWidget,
)

from app.config.settings import get_settings
from app.ui.components.cards import Card
from app.ui.components.page import Page


class SettingsPage(Page):
    title = "Settings"
    description = "Global preferences for the desktop app and background services."

    settings_saved = None  # populated by main window for theme hot-reload

    def build_ui(self, layout: QVBoxLayout) -> None:
        s = get_settings().data
        layout.addWidget(self._build_general_card(s))
        layout.addWidget(self._build_performance_card(s))

        actions = QHBoxLayout()
        save = QPushButton("Save")
        save.setObjectName("primary")
        save.clicked.connect(self._save)
        actions.addStretch(1)
        actions.addWidget(save)
        layout.addLayout(actions)

    def _build_general_card(self, s) -> Card:
        card = Card()
        v = QVBoxLayout(card); v.setContentsMargins(18, 16, 18, 16); v.setSpacing(8)
        v.addWidget(QLabel("GENERAL"))
        form = QFormLayout(); form.setSpacing(10)

        self.theme = QComboBox()
        for t in ("cyberpunk", "midnight", "purple_neon", "dark_premium"):
            self.theme.addItem(t)
        self.theme.setCurrentText(s.theme)
        form.addRow("Theme", self.theme)

        self.language = QComboBox()
        self.language.addItems(["en", "id"])
        self.language.setCurrentText(s.language)
        form.addRow("Language", self.language)

        self.auto_launch = QCheckBox("Launch at system startup")
        self.auto_launch.setChecked(s.auto_launch_on_boot)
        self.tray = QCheckBox("Minimise to tray instead of close")
        self.tray.setChecked(s.minimize_to_tray_on_close)
        self.notify = QCheckBox("Desktop notifications")
        self.notify.setChecked(s.notifications_enabled)
        self.notify_sound = QCheckBox("Notification sound")
        self.notify_sound.setChecked(s.notification_sound)
        for w in (self.auto_launch, self.tray, self.notify, self.notify_sound):
            form.addRow("", w)

        v.addLayout(form)
        return card

    def _build_performance_card(self, s) -> Card:
        card = Card()
        v = QVBoxLayout(card); v.setContentsMargins(18, 16, 18, 16); v.setSpacing(8)
        v.addWidget(QLabel("PERFORMANCE & SERVICES"))
        form = QFormLayout(); form.setSpacing(10)

        self.cache = QSpinBox(); self.cache.setRange(64, 8192); self.cache.setSuffix(" MB"); self.cache.setValue(s.cache_size_mb)
        form.addRow("Cache size", self.cache)

        self.watchdog = QCheckBox("Watchdog service enabled")
        self.watchdog.setChecked(s.watchdog_enabled)
        self.watchdog_interval = QSpinBox(); self.watchdog_interval.setRange(2, 120); self.watchdog_interval.setSuffix(" sec")
        self.watchdog_interval.setValue(s.watchdog_interval_seconds)
        self.network_monitor = QCheckBox("Network monitor enabled")
        self.network_monitor.setChecked(s.network_monitor_enabled)
        self.remote = QCheckBox("Remote web dashboard")
        self.remote.setChecked(s.remote_enabled)
        self.remote_port = QSpinBox(); self.remote_port.setRange(1024, 65535); self.remote_port.setValue(s.remote_port)
        self.auto_backup = QCheckBox("Auto backup")
        self.auto_backup.setChecked(s.auto_backup_enabled)
        self.auto_backup_h = QSpinBox(); self.auto_backup_h.setRange(1, 720); self.auto_backup_h.setSuffix(" hours")
        self.auto_backup_h.setValue(s.auto_backup_interval_hours)

        form.addRow("", self.watchdog)
        form.addRow("Watchdog interval", self.watchdog_interval)
        form.addRow("", self.network_monitor)
        form.addRow("", self.remote)
        form.addRow("Remote port", self.remote_port)
        form.addRow("", self.auto_backup)
        form.addRow("Backup interval", self.auto_backup_h)

        v.addLayout(form)
        return card

    def _save(self) -> None:
        s = get_settings()
        new = s.data.model_copy(update={
            "theme": self.theme.currentText(),
            "language": self.language.currentText(),
            "auto_launch_on_boot": self.auto_launch.isChecked(),
            "minimize_to_tray_on_close": self.tray.isChecked(),
            "notifications_enabled": self.notify.isChecked(),
            "notification_sound": self.notify_sound.isChecked(),
            "cache_size_mb": int(self.cache.value()),
            "watchdog_enabled": self.watchdog.isChecked(),
            "watchdog_interval_seconds": int(self.watchdog_interval.value()),
            "network_monitor_enabled": self.network_monitor.isChecked(),
            "remote_enabled": self.remote.isChecked(),
            "remote_port": int(self.remote_port.value()),
            "auto_backup_enabled": self.auto_backup.isChecked(),
            "auto_backup_interval_hours": int(self.auto_backup_h.value()),
        })
        s.replace(new)
        if callable(self.settings_saved):
            self.settings_saved(new)
