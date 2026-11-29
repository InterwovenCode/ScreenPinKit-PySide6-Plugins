"""Global mouse left-click water ripple effect for Windows (Plugin API v2)."""

from __future__ import annotations

from collections.abc import Callable
import ctypes
import sys
from pathlib import Path

from PySide6.QtCore import QObject, QPoint, QPointF, Qt, QTimer, QVariantAnimation
from PySide6.QtGui import (
    QColor,
    QCursor,
    QIcon,
    QPainter,
    QPainterPath,
    QRasterWindow,
    QSurfaceFormat,
)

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


class ClickRippleWindow(QRasterWindow):
    """Transient non-activating, click-through expanding ring ripple window.

    Uses ``QRasterWindow`` with ``WindowDoesNotAcceptFocus`` instead of ``QWidget`` so showing
    a ripple mid-click never steals Win32 activation from popups and never triggers QtWidgets'
    ``QWidgetWindow::event(QEvent::WindowBlocked)`` (which resets global ``qt_button_down``
    inside modal dialogs such as ``QColorDialog`` and ``QFontDialog``).
    """

    OUTER_RADIUS = 40.0

    def __init__(
        self,
        center_pos: QPoint,
        on_finished: Callable[[ClickRippleWindow], None] | None = None,
    ) -> None:
        super().__init__(None)
        self._on_finished = on_finished
        self._closed = False
        surface = QSurfaceFormat()
        surface.setAlphaBufferSize(8)
        self.setFormat(surface)
        self.setFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowTransparentForInput
            | Qt.WindowType.WindowDoesNotAcceptFocus
        )

        diameter = int(self.OUTER_RADIUS * 2 + 12)
        self.resize(diameter, diameter)
        self.setPosition(center_pos.x() - diameter // 2, center_pos.y() - diameter // 2)

        self._inner_radius = 4.0
        self._anim = QVariantAnimation(self)
        self._anim.setStartValue(4.0)
        self._anim.setEndValue(self.OUTER_RADIUS)
        self._anim.setDuration(380)
        self._anim.valueChanged.connect(self._on_value_changed)
        self._anim.finished.connect(self.finish)

    def start(self) -> None:
        self.showNormal()
        self.update()
        self._anim.start()

    def _on_value_changed(self, value) -> None:
        if not self._closed:
            self._inner_radius = float(value)
            self.update()

    def finish(self) -> None:
        if self._closed:
            return
        self._closed = True
        self._anim.stop()
        self.close()
        callback, self._on_finished = self._on_finished, None
        if callback is not None:
            callback(self)
        self.deleteLater()

    def paintEvent(self, _event) -> None:
        if self._closed:
            return
        painter = QPainter(self)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
        painter.fillRect(0, 0, self.width(), self.height(), Qt.GlobalColor.transparent)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(Qt.PenStyle.NoPen)

        progress = min(1.0, max(0.0, self._inner_radius / self.OUTER_RADIUS))
        alpha = max(8, int(round(110 * (1.0 - progress * 0.75))))
        painter.setBrush(QColor(250, 204, 21, alpha))

        center = QPointF(self.width() / 2.0, self.height() / 2.0)
        outer = QPainterPath()
        outer.addEllipse(center, self.OUTER_RADIUS, self.OUTER_RADIUS)
        inner = QPainterPath()
        inner.addEllipse(center, self._inner_radius, self._inner_radius)
        painter.drawPath(outer.subtracted(inner))
        painter.end()


# Keep alias for backwards compatibility with any external import.
ClickRippleWidget = ClickRippleWindow


class _ClickWatcher(QObject):
    def __init__(self) -> None:
        super().__init__(None)
        self.active = True
        self._was_down = False
        self._ripples: set[ClickRippleWindow] = set()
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

    def _discard_ripple(self, ripple: ClickRippleWindow) -> None:
        self._ripples.discard(ripple)

    def _spawn_ripple(self, pos: QPoint) -> None:
        ripple = ClickRippleWindow(pos, on_finished=self._discard_ripple)
        self._ripples.add(ripple)
        ripple.start()

    def shutdown(self) -> None:
        self._timer.stop()
        for ripple in list(self._ripples):
            ripple.finish()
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
