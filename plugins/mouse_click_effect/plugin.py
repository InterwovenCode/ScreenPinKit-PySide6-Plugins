"""Global mouse left-click water ripple effect for Windows (Plugin API v2)."""

from __future__ import annotations

import ctypes
import sys
from pathlib import Path

from PySide6.QtCore import QObject, QPoint, QPointF, Qt, QTimer, QVariantAnimation
from PySide6.QtGui import QColor, QCursor, QIcon, QPainter, QPainterPath
from PySide6.QtWidgets import QWidget

from screenpinkit.i18n import get_language
from screenpinkit.plugins import (
    AppContext,
    AppExtensionContribution,
    TrayActionContribution,
)

PLUGIN_ID = "com.interwovencode.mouse_click_effect"
_ICON_PATH = Path(__file__).resolve().parent / "icons" / "mouse_click_effect.svg"
_VK_LBUTTON = 0x01


def _t(zh: str, en: str) -> str:
    return en if get_language() == "en" else zh


class ClickRippleWidget(QWidget):
    """Transient click-through expanding ring ripple widget."""

    OUTER_RADIUS = 40.0

    def __init__(self, center_pos: QPoint) -> None:
        super().__init__(None)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowTransparentForInput
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)

        diameter = int(self.OUTER_RADIUS * 2 + 12)
        self.setFixedSize(diameter, diameter)
        self.move(center_pos.x() - diameter // 2, center_pos.y() - diameter // 2)

        self._inner_radius = 4.0
        self._anim = QVariantAnimation(self)
        self._anim.setStartValue(4.0)
        self._anim.setEndValue(self.OUTER_RADIUS)
        self._anim.setDuration(380)
        self._anim.valueChanged.connect(self._on_value_changed)
        self._anim.finished.connect(self.close)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._anim.start()

    def _on_value_changed(self, value) -> None:
        self._inner_radius = float(value)
        self.update()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(Qt.PenStyle.NoPen)

        progress = min(1.0, max(0.0, self._inner_radius / self.OUTER_RADIUS))
        alpha = max(8, int(round(110 * (1.0 - progress * 0.75))))
        color = QColor(250, 204, 21, alpha)
        painter.setBrush(color)

        center = QPointF(self.width() / 2.0, self.height() / 2.0)
        outer = QPainterPath()
        outer.addEllipse(center, self.OUTER_RADIUS, self.OUTER_RADIUS)
        inner = QPainterPath()
        inner.addEllipse(center, self._inner_radius, self._inner_radius)
        painter.drawPath(outer.subtracted(inner))
        painter.end()


class _ClickWatcher(QObject):
    def __init__(self) -> None:
        super().__init__(None)
        self.active = True
        self._was_down = False
        self._ripples: set[ClickRippleWidget] = set()
        self._user32 = ctypes.windll.user32 if sys.platform.startswith("win32") else None
        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._poll)
        if self._user32 is not None:
            self._was_down = bool(self._user32.GetAsyncKeyState(_VK_LBUTTON) & 0x8000)
            self._timer.start()

    def _poll(self) -> None:
        if self._user32 is None:
            return
        is_down = bool(self._user32.GetAsyncKeyState(_VK_LBUTTON) & 0x8000)
        if is_down and not self._was_down and self.active:
            self._spawn_ripple(QCursor.pos())
        self._was_down = is_down

    def _spawn_ripple(self, pos: QPoint) -> None:
        ripple = ClickRippleWidget(pos)
        self._ripples.add(ripple)
        ripple.destroyed.connect(lambda _obj=None, w=ripple: self._ripples.discard(w))
        ripple.show()

    def shutdown(self) -> None:
        self._timer.stop()
        for ripple in list(self._ripples):
            ripple.close()
        self._ripples.clear()
        self.deleteLater()


class _ClickRuntime:
    def __init__(self) -> None:
        self.watcher: _ClickWatcher | None = None

    def start(self, _context: AppContext) -> _ClickWatcher:
        watcher = _ClickWatcher()
        self.watcher = watcher
        return watcher

    def stop(self, watcher: _ClickWatcher) -> None:
        if self.watcher is watcher:
            self.watcher = None
        watcher.shutdown()

    def is_checked(self, _context: AppContext) -> bool:
        return self.watcher is not None and self.watcher.active

    def toggle(self, _context: AppContext) -> None:
        if self.watcher is not None:
            self.watcher.active = not self.watcher.active


def register(registrar) -> None:
    runtime = _ClickRuntime()
    icon = QIcon(str(_ICON_PATH)) if _ICON_PATH.is_file() else QIcon()
    registrar.register_extension(
        AppExtensionContribution(
            id=f"{PLUGIN_ID}.watcher",
            start=runtime.start,
            stop=runtime.stop,
        )
    )
    registrar.register_tray_action(
        TrayActionContribution(
            id=f"{PLUGIN_ID}.toggle",
            label=_t("启用鼠标点击水波纹", "Enable Mouse Click Ripple"),
            icon=icon,
            triggered=runtime.toggle,
            checkable=True,
            is_checked=runtime.is_checked,
            order=50,
        )
    )
