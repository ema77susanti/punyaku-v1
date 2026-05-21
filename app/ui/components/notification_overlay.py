"""Floating toast notifications anchored to the bottom-right of the main window."""
from __future__ import annotations

from collections import deque

from PySide6.QtCore import (
    QEasingCurve, QPropertyAnimation, QSequentialAnimationGroup, QTimer, Qt,
)
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QFrame, QGraphicsOpacityEffect, QHBoxLayout, QLabel, QVBoxLayout, QWidget,
)

from app.services.notification_service import Notification


_SEVERITY_COLOURS = {
    "info":    "#22d3ff",
    "success": "#27d68b",
    "warning": "#ffb13c",
    "error":   "#ff4d6d",
}


class _Toast(QFrame):
    def __init__(self, n: Notification, parent: QWidget) -> None:
        super().__init__(parent)
        self.setObjectName("card")
        self.setAttribute(Qt.WA_TransparentForMouseEvents, False)
        self.setFixedWidth(330)

        color = _SEVERITY_COLOURS.get(n.severity, "#a050ff")
        self.setStyleSheet(
            f"#card {{ border-left: 4px solid {color}; }}"
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(2)
        title = QLabel(n.title)
        title.setStyleSheet("font-weight:700; color:#e8e8ff;")
        body = QLabel(n.body)
        body.setStyleSheet("color:#9090c0;")
        body.setWordWrap(True)
        layout.addWidget(title)
        layout.addWidget(body)

        self._opacity = QGraphicsOpacityEffect(self)
        self._opacity.setOpacity(0.0)
        self.setGraphicsEffect(self._opacity)

    def play(self, duration_ms: int = 4000) -> QSequentialAnimationGroup:
        fade_in = QPropertyAnimation(self._opacity, b"opacity")
        fade_in.setDuration(220)
        fade_in.setStartValue(0.0)
        fade_in.setEndValue(1.0)
        fade_in.setEasingCurve(QEasingCurve.OutCubic)

        hold = QPropertyAnimation(self._opacity, b"opacity")
        hold.setDuration(duration_ms)
        hold.setStartValue(1.0)
        hold.setEndValue(1.0)

        fade_out = QPropertyAnimation(self._opacity, b"opacity")
        fade_out.setDuration(360)
        fade_out.setStartValue(1.0)
        fade_out.setEndValue(0.0)
        fade_out.setEasingCurve(QEasingCurve.InCubic)

        group = QSequentialAnimationGroup(self)
        group.addAnimation(fade_in)
        group.addAnimation(hold)
        group.addAnimation(fade_out)
        return group


class NotificationOverlay(QWidget):
    """Stacks toasts vertically at the bottom-right of its parent."""

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setStyleSheet("background: transparent;")
        self._toasts: deque[_Toast] = deque(maxlen=5)
        parent.installEventFilter(self)
        self.raise_()
        self._reposition()

    def add(self, n: Notification) -> None:
        toast = _Toast(n, self.parent())
        toast.adjustSize()
        toast.show()
        self._toasts.append(toast)
        self._reposition()
        anim = toast.play()
        anim.finished.connect(lambda: self._remove(toast))
        anim.start()

    def _remove(self, toast: _Toast) -> None:
        try:
            self._toasts.remove(toast)
        except ValueError:
            pass
        toast.deleteLater()
        self._reposition()

    def _reposition(self) -> None:
        parent = self.parent()
        if parent is None:
            return
        parent_rect = parent.rect()
        margin = 18
        y = parent_rect.bottom() - margin
        for t in reversed(self._toasts):
            t.adjustSize()
            x = parent_rect.right() - t.width() - margin
            y -= t.height() + 10
            t.move(x, y)

    def eventFilter(self, _watched, event) -> bool:  # noqa: N802
        if event.type() in (event.Type.Resize, event.Type.Move):
            self._reposition()
        return False
