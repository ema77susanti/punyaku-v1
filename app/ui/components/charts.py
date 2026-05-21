"""Lightweight realtime line chart drawn with QPainter (no extra deps)."""
from __future__ import annotations

from collections import deque
from typing import Iterable

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget


class RealtimeChart(QWidget):
    """Stores a fixed-size ring of values and paints them as a smooth area chart."""

    def __init__(
        self,
        capacity: int = 120,
        accent: str = "#a050ff",
        min_value: float | None = 0.0,
        max_value: float | None = 100.0,
        title: str = "",
        unit: str = "",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setMinimumHeight(140)
        self._values: deque[float] = deque(maxlen=capacity)
        self._accent = QColor(accent)
        self._min = min_value
        self._max = max_value
        self._title = title
        self._unit = unit

    def push(self, value: float) -> None:
        self._values.append(float(value))
        self.update()

    def reset(self) -> None:
        self._values.clear()
        self.update()

    def set_accent(self, color: str) -> None:
        self._accent = QColor(color)
        self.update()

    def _range(self) -> tuple[float, float]:
        if not self._values:
            return 0.0, 1.0
        lo = self._min if self._min is not None else min(self._values)
        hi = self._max if self._max is not None else max(self._values)
        if hi - lo < 1e-6:
            hi = lo + 1.0
        return lo, hi

    def paintEvent(self, _event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        rect = self.rect().adjusted(8, 14, -8, -8)
        painter.fillRect(self.rect(), QColor("#13132d"))

        # Title.
        if self._title:
            painter.setPen(QColor("#9090c0"))
            painter.drawText(QRectF(self.rect().adjusted(14, 8, -14, -rect.height())),
                             Qt.AlignLeft | Qt.AlignTop, self._title.upper())

        if len(self._values) < 2:
            painter.setPen(QColor("#404060"))
            painter.drawText(rect, Qt.AlignCenter, "no data")
            painter.end()
            return

        lo, hi = self._range()

        def x_for(i: int) -> float:
            return rect.left() + i / (self._values.maxlen - 1) * rect.width()

        def y_for(v: float) -> float:
            t = (v - lo) / (hi - lo)
            return rect.bottom() - t * rect.height()

        # Grid.
        grid_pen = QPen(QColor("#22224a"))
        grid_pen.setWidth(1)
        painter.setPen(grid_pen)
        for i in range(1, 4):
            y = rect.top() + rect.height() * i / 4
            painter.drawLine(rect.left(), y, rect.right(), y)

        # Filled area path.
        offset = (self._values.maxlen or 0) - len(self._values)
        path = QPainterPath()
        path.moveTo(x_for(offset), rect.bottom())
        for i, v in enumerate(self._values):
            path.lineTo(x_for(offset + i), y_for(v))
        path.lineTo(x_for(offset + len(self._values) - 1), rect.bottom())
        path.closeSubpath()

        grad = QLinearGradient(rect.topLeft(), rect.bottomLeft())
        c = QColor(self._accent)
        c.setAlpha(140)
        grad.setColorAt(0.0, c)
        c2 = QColor(self._accent)
        c2.setAlpha(0)
        grad.setColorAt(1.0, c2)
        painter.fillPath(path, grad)

        # Line.
        line = QPainterPath()
        first = True
        for i, v in enumerate(self._values):
            x = x_for(offset + i)
            y = y_for(v)
            if first:
                line.moveTo(x, y)
                first = False
            else:
                line.lineTo(x, y)
        line_pen = QPen(QColor(self._accent))
        line_pen.setWidthF(2.4)
        painter.setPen(line_pen)
        painter.drawPath(line)

        # Latest value label.
        last = self._values[-1]
        painter.setPen(QColor("#e8e8ff"))
        painter.drawText(QRectF(rect.right() - 140, rect.top() - 4, 140, 20),
                         Qt.AlignRight | Qt.AlignTop,
                         f"{last:.1f}{self._unit}")
        painter.end()
