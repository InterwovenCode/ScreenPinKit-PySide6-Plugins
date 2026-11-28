"""Desktop analog clock widget plugin for ScreenPinKit-PySide6 (Plugin API v2)."""

from __future__ import annotations

import json
from pathlib import Path
from time import localtime

from PySide6.QtCore import QPoint, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QApplication, QWidget

from screenpinkit.i18n import get_language
from screenpinkit.plugins import (
    AppContext,
    AppExtensionContribution,
    TrayActionContribution,
)

PLUGIN_ID = "com.interwovencode.desktop_clock"
_ROOT = Path(__file__).resolve().parent
_ICON_PATH = _ROOT / "icons" / "desktop_clock.svg"
_IMAGE_DIR = _ROOT / "images"


def _t(zh: str, en: str) -> str:
    return en if get_language() == "en" else zh


class DesktopClockWidget(QWidget):
    """Frameless translucent analog clock widget using original dial assets."""

    CLOCK_SIZE = 200
    DIAL_BASE = 465.0

    def __init__(self, state_file: Path) -> None:
        super().__init__(None)
        self._state_file = state_file
        self._drag_offset: QPoint | None = None
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setFixedSize(self.CLOCK_SIZE, self.CLOCK_SIZE)

        self._face = QPixmap(str(_IMAGE_DIR / "clockface.png"))
        self._hour = QPixmap(str(_IMAGE_DIR / "hour.png"))
        self._minute = QPixmap(str(_IMAGE_DIR / "minute.png"))
        self._second = QPixmap(str(_IMAGE_DIR / "second.png"))
        self._cap = QPixmap(str(_IMAGE_DIR / "cap.png"))

        self._hours = 0
        self._minutes = 0
        self._seconds = 0
        self._tick()

        self._timer = QTimer(self)
        self._timer.setInterval(250)
        self._timer.timeout.connect(self._tick)
        self._timer.start()
        self._restore_position()

    def _restore_position(self) -> None:
        screen = QApplication.primaryScreen()
        available = screen.availableGeometry() if screen is not None else QRectF(0, 0, 1920, 1080).toRect()
        default_x = available.right() - self.width() - 16
        default_y = available.bottom() - self.height() - 48
        if self._state_file.is_file():
            try:
                data = json.loads(self._state_file.read_text(encoding="utf-8"))
                x = int(data.get("x", default_x))
                y = int(data.get("y", default_y))
                self.move(x, y)
                return
            except (OSError, ValueError, TypeError):
                pass
        self.move(default_x, default_y)

    def _save_position(self) -> None:
        try:
            self._state_file.write_text(
                json.dumps({"x": self.x(), "y": self.y()}),
                encoding="utf-8",
            )
        except OSError:
            pass

    def _tick(self) -> None:
        now = localtime()
        if (now.tm_hour, now.tm_min, now.tm_sec) != (self._hours, self._minutes, self._seconds):
            self._hours = now.tm_hour
            self._minutes = now.tm_min
            self._seconds = now.tm_sec
            self.update()

    def _draw_hand(
        self,
        painter: QPainter,
        pixmap: QPixmap,
        pivot_x: float,
        pivot_y: float,
        angle: float,
        scale: float,
    ) -> None:
        if pixmap.isNull():
            return
        center = QPointF(self.width() / 2.0, self.height() / 2.0)
        painter.save()
        painter.translate(center)
        painter.scale(scale, scale)
        painter.rotate(angle)
        painter.drawPixmap(QPointF(-pivot_x, -pivot_y), pixmap)
        painter.restore()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

        if not self._face.isNull():
            painter.drawPixmap(self.rect(), self._face)

        scale = self.width() / self.DIAL_BASE
        hour_angle = (self._hours % 12) * 30.0 + self._minutes * 0.5
        minute_angle = self._minutes * 6.0 + self._seconds * 0.1
        second_angle = self._seconds * 6.0

        # Pivot coordinates match original desktop_clock QML rotation origins.
        self._draw_hand(painter, self._hour, 12.5, 166.0, hour_angle, scale)
        self._draw_hand(painter, self._minute, 5.5, 201.0, minute_angle, scale)
        self._draw_hand(painter, self._second, 2.0, 202.0, second_angle, scale)

        if not self._cap.isNull():
            painter.save()
            painter.translate(self.width() / 2.0, self.height() / 2.0)
            painter.scale(scale, scale)
            painter.drawPixmap(
                QPointF(-self._cap.width() / 2.0, -self._cap.height() / 2.0),
                self._cap,
            )
            painter.restore()
        painter.end()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._drag_offset is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._drag_offset is not None:
            self._drag_offset = None
            self._save_position()
            event.accept()
            return
        super().mouseReleaseEvent(event)


class _ClockRuntime:
    def __init__(self) -> None:
        self.widget: DesktopClockWidget | None = None

    def start(self, context: AppContext) -> DesktopClockWidget:
        widget = DesktopClockWidget(context.data_dir / "position.json")
        widget.show()
        self.widget = widget
        return widget

    def stop(self, widget: DesktopClockWidget) -> None:
        if self.widget is widget:
            self.widget = None
        widget.close()
        widget.deleteLater()

    def is_visible(self, _context: AppContext) -> bool:
        return self.widget is not None and self.widget.isVisible()

    def toggle(self, _context: AppContext) -> None:
        if self.widget is None:
            return
        self.widget.setVisible(not self.widget.isVisible())


def register(registrar) -> None:
    runtime = _ClockRuntime()
    icon = QIcon(str(_ICON_PATH)) if _ICON_PATH.is_file() else QIcon()
    registrar.register_extension(
        AppExtensionContribution(
            id=f"{PLUGIN_ID}.widget",
            start=runtime.start,
            stop=runtime.stop,
        )
    )
    registrar.register_tray_action(
        TrayActionContribution(
            id=f"{PLUGIN_ID}.toggle",
            label=_t("显示桌面时钟", "Show Desktop Clock"),
            tooltip=_t("切换桌面右下角时钟挂件显示/隐藏", "Toggle the desktop clock widget"),
            icon=icon,
            triggered=runtime.toggle,
            checkable=True,
            is_checked=runtime.is_visible,
            order=10,
        )
    )
