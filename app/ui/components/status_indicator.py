"""Animated pulse dot used by Live Manager and Dashboard."""
from __future__ import annotations

from PySide6.QtCore import QPropertyAnimation, Qt, Signal, Property, QEasingCurve
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QWidget

from app.database.models import ChannelStatus


_COLOURS = {
    ChannelStatus.LIVE: "#27d68b",
    ChannelStatus.STARTING: "#22d3ff",
    ChannelStatus.RECONNECTING: "#ffb13c",
    ChannelStatus.PAUSED: "#a050ff",
    ChannelStatus.STOPPING: "#888899",
    ChannelStatus.ERROR: "#ff4d6d",
    ChannelStatus.OFFLINE: "#5a5a78",
}


class StatusDot(QWidget):
    """Small pulsing colour dot reflecting :class:`ChannelStatus`."""

    def __init__(self, status: ChannelStatus = ChannelStatus.OFFLINE, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(14, 14)
        self._status = status
        self._pulse = 0.0
        self._anim = QPropertyAnimation(self, b"pulse", self)
        self._anim.setDuration(1400)
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.setEasingCurve(QEasingCurve.InOutSine)
        self._anim.setLoopCount(-1)
        self._anim.start()

    def set_status(self, status: ChannelStatus) -> None:
        self._status = status
        self.update()

    def getPulse(self) -> float:  # noqa: N802
        return self._pulse

    def setPulse(self, v: float) -> None:  # noqa: N802
        self._pulse = v
        self.update()

    pulse = Property(float, getPulse, setPulse)  # type: ignore[arg-type]

    def paintEvent(self, _event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        color = QColor(_COLOURS.get(self._status, "#5a5a78"))
        r = self.rect().adjusted(2, 2, -2, -2)
        glow_alpha = int(80 + 100 * (0.5 + 0.5 * (self._pulse - 0.5)))
        glow = QColor(color)
        glow.setAlpha(glow_alpha)
        painter.setBrush(glow)
        painter.setPen(Qt.NoPen)
        painter.drawEllipse(self.rect())
        painter.setBrush(color)
        painter.drawEllipse(r)
        painter.end()
