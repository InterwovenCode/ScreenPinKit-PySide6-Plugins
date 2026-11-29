"""Desktop constellation particle overlay for ScreenPinKit-PySide6 (Plugin API v2)."""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QCursor, QIcon, QPainter, QPen
from PySide6.QtWidgets import QApplication, QWidget

from screenpinkit.i18n import get_language
from screenpinkit.plugins import (
    AppContext,
    AppExtensionContribution,
    TrayActionContribution,
)

PLUGIN_ID = "com.interwovencode.desktop_effect"
_ICON_PATH = Path(__file__).resolve().parent / "icons" / "desktop_effect.svg"


def _t(zh: str, en: str) -> str:
    return en if get_language() == "en" else zh


@dataclass
class _Particle:
    x: float
    y: float
    vx: float
    vy: float
    radius: float


class DesktopEffectOverlay(QWidget):
    """Click-through full-screen particle network following the cursor."""

    PARTICLE_COUNT = 72
    MAX_LINK_DIST = 100.0
    CURSOR_JUMP_DIST = 20.0

    def __init__(self) -> None:
        super().__init__(None)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowTransparentForInput
            | Qt.WindowType.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

        screen = QApplication.primaryScreen()
        geom = screen.geometry() if screen is not None else QRect(0, 0, 1920, 1080)
        self.setGeometry(geom)

        self._last_cursor = QCursor.pos()
        self._particles: list[_Particle] = self._create_particles(geom.width(), geom.height())

        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._step)
        self._timer.start()

    def _random_velocity(self) -> tuple[float, float, float]:
        speed = 0.6 + random.random() * 2.2
        angle = random.uniform(0.0, math.tau)
        radius = max(1.2, (6.0 * speed - 0.5) / 2.5 / 2.0)
        return math.cos(angle) * speed, math.sin(angle) * speed, radius

    def _create_particles(self, width: int, height: int) -> list[_Particle]:
        items: list[_Particle] = [_Particle(0.0, 0.0, 0.0, 0.0, 0.0)]
        step_x = max(1.0, width / self.PARTICLE_COUNT)
        mid_y = height / 2.0
        for idx in range(1, self.PARTICLE_COUNT):
            vx, vy, radius = self._random_velocity()
            items.append(_Particle(step_x * idx, mid_y, vx, vy, radius))
        return items

    def _step(self) -> None:
        w = float(self.width())
        h = float(self.height())
        cursor = QCursor.pos() - self.geometry().topLeft()
        self._particles[0].x = float(cursor.x())
        self._particles[0].y = float(cursor.y())

        for p in self._particles[1:]:
            p.x += p.vx
            p.y += p.vy
            if p.x < 0.0 or p.x > w:
                p.vx = -p.vx
            if p.y < 0.0 or p.y > h:
                p.vy = -p.vy

        dx = float(self._last_cursor.x() - cursor.x())
        dy = float(self._last_cursor.y() - cursor.y())
        if math.hypot(dx, dy) > self.CURSOR_JUMP_DIST and len(self._particles) > 2:
            picked = self._particles[random.randint(1, len(self._particles) - 1)]
            picked.x = float(self._last_cursor.x())
            picked.y = float(self._last_cursor.y())
        self._last_cursor = QPoint(cursor)
        self.update()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        base = QColor(85, 171, 228)
        pen = QPen()
        pen.setWidthF(1.2)
        max_d = self.MAX_LINK_DIST
        max_d2 = max_d * max_d
        pts = self._particles
        n = len(pts)

        for i in range(n):
            pi = pts[i]
            for j in range(i + 1, n):
                pj = pts[j]
                dx = pi.x - pj.x
                dy = pi.y - pj.y
                d2 = dx * dx + dy * dy
                if d2 >= max_d2:
                    continue
                dist = math.sqrt(d2)
                alpha = max(1, min(255, round(max_d - dist)))
                line_color = QColor(base.red(), base.green(), base.blue(), alpha)
                pen.setColor(line_color)
                painter.setPen(pen)
                painter.drawLine(QPointF(pi.x, pi.y), QPointF(pj.x, pj.y))

                fill_color = QColor(base.red(), base.green(), base.blue(), max(1, alpha // 3))
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(fill_color)
                for k in range(j + 1, n):
                    pk = pts[k]
                    if (pk.x - pi.x) ** 2 + (pk.y - pi.y) ** 2 < max_d2 and (
                        (pk.x - pj.x) ** 2 + (pk.y - pj.y) ** 2 < max_d2
                    ):
                        painter.drawPolygon([QPointF(pi.x, pi.y), QPointF(pj.x, pj.y), QPointF(pk.x, pk.y)])

            if i > 0 and pi.radius > 0:
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(252, 251, 243, 210))
                r = pi.radius
                painter.drawEllipse(QRectF(pi.x - r, pi.y - r, r * 2.0, r * 2.0))
        painter.end()


class _EffectRuntime:
    def __init__(self) -> None:
        self.overlay: DesktopEffectOverlay | None = None

    def start(self, _context: AppContext) -> DesktopEffectOverlay:
        overlay = DesktopEffectOverlay()
        overlay.show()
        self.overlay = overlay
        return overlay

    def stop(self, overlay: DesktopEffectOverlay) -> None:
        if self.overlay is overlay:
            self.overlay = None
        overlay.close()
        overlay.deleteLater()

    def is_visible(self, _context: AppContext) -> bool:
        return self.overlay is not None and self.overlay.isVisible()

    def toggle(self, _context: AppContext) -> None:
        if self.overlay is not None:
            self.overlay.setVisible(not self.overlay.isVisible())


def register(registrar) -> None:
    runtime = _EffectRuntime()
    icon = QIcon(str(_ICON_PATH)) if _ICON_PATH.is_file() else QIcon()
    registrar.register_extension(
        AppExtensionContribution(
            id=f"{PLUGIN_ID}.overlay",
            start=runtime.start,
            stop=runtime.stop,
        )
    )
    registrar.register_tray_action(
        TrayActionContribution(
            id=f"{PLUGIN_ID}.toggle",
            label=_t("显示桌面移动特效", "Show Desktop Particle Effect"),
            icon=icon,
            triggered=runtime.toggle,
            checkable=True,
            is_checked=runtime.is_visible,
            order=40,
        )
    )
