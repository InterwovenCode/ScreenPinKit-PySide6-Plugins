"""Multi-preset mouse left-click particle & ripple effects for Windows (Plugin API v2)."""

from __future__ import annotations

from collections.abc import Callable
import ctypes
from dataclasses import dataclass
import json
import math
from pathlib import Path
import random
import sys

from PySide6.QtCore import QObject, QPoint, QPointF, QRectF, Qt, QTimer, QVariantAnimation
from PySide6.QtGui import (
    QColor,
    QCursor,
    QIcon,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
    QRasterWindow,
    QSurfaceFormat,
)

from screenpinkit.i18n import get_language
from screenpinkit.plugins import (
    AppContext,
    AppExtensionContribution,
    PluginSettingContribution,
    TrayActionContribution,
)

PLUGIN_ID = "com.interwovencode.mouse_click_effect"
_ICON_PATH = Path(__file__).resolve().parent / "icons" / "mouse_click_effect.svg"
_VK_LBUTTON = 0x01

DEFAULT_PRESET = "starburst"
DEFAULT_SCALE_PCT = 100
MIN_SCALE_PCT = 60
MAX_SCALE_PCT = 150
PRESET_DEFS: tuple[tuple[str, str, str, int], ...] = (
    ("starburst", "星芒迸发", "Starburst Sparks", 460),
    ("confetti", "霓虹礼花", "Confetti Pop", 520),
    ("cyber", "流光双环", "Cyber Pulse", 440),
    ("firefly", "萤火微尘", "Firefly Bloom", 540),
    ("ripple", "水墨涟漪", "Ripple Droplets", 500),
)
PRESET_DURATIONS: dict[str, int] = {pid: dur for pid, _zh, _en, dur in PRESET_DEFS}


def _t(zh: str, en: str) -> str:
    return en if get_language() == "en" else zh


def _clamp_scale_pct(value: int | float) -> int:
    return max(MIN_SCALE_PCT, min(MAX_SCALE_PCT, int(round(value))))


def _ease_out_cubic(t: float) -> float:
    inv = 1.0 - t
    return 1.0 - inv * inv * inv


def _ease_out_quart(t: float) -> float:
    inv = 1.0 - t
    inv2 = inv * inv
    return 1.0 - inv2 * inv2


def _with_alpha(hex_color: str, alpha: float) -> QColor:
    color = QColor(hex_color)
    color.setAlpha(max(0, min(255, int(round(alpha)))))
    return color


@dataclass(frozen=True)
class _StarParticle:
    angle: float
    dist: float
    size: float
    is_star: bool
    color: str
    delay: float


@dataclass(frozen=True)
class _ConfettiParticle:
    vx: float
    vy: float
    rot: float
    vrot: float
    size: float
    shape: str
    color: str


@dataclass(frozen=True)
class _CyberParticle:
    angle: float
    swirl: float
    dist: float
    size: float
    color: str


@dataclass(frozen=True)
class _FireflyParticle:
    angle: float
    dist: float
    lift: float
    phase: float
    size: float
    color: str


@dataclass(frozen=True)
class _DropletParticle:
    angle: float
    dist: float
    size: float
    color: str


def _star_path(radius: float) -> QPainterPath:
    path = QPainterPath()
    outer = radius * 1.45
    inner = radius * 0.42
    for idx in range(8):
        r = outer if idx % 2 == 0 else inner
        ang = idx * (math.pi / 4.0)
        px = math.cos(ang) * r
        py = math.sin(ang) * r
        if idx == 0:
            path.moveTo(px, py)
        else:
            path.lineTo(px, py)
    path.closeSubpath()
    return path


class ClickRippleWindow(QRasterWindow):
    """Non-activating, click-through particle & ripple window rendered via ``QRasterWindow``.

    Uses ``QRasterWindow`` with ``WindowDoesNotAcceptFocus`` instead of ``QWidget`` so spawning
    effects mid-click never steals Win32 activation from popups and never triggers QtWidgets'
    ``QWidgetWindow::event(QEvent::WindowBlocked)`` inside modal dialogs.
    """

    DIAMETER = 136

    def __init__(
        self,
        center_pos: QPoint,
        *,
        preset: str = DEFAULT_PRESET,
        scale: float = 1.0,
        on_finished: Callable[[ClickRippleWindow], None] | None = None,
    ) -> None:
        super().__init__(None)
        self.preset = preset if preset in PRESET_DURATIONS else DEFAULT_PRESET
        self.scale = max(0.1, float(scale))
        self._on_finished = on_finished
        self._closed = False
        self._progress = 0.0
        self._base_angle = random.uniform(0.0, math.tau)
        self._particles = self._build_particles(self.preset, self._base_angle)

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

        diameter = max(84, int(round(self.DIAMETER * self.scale)))
        half = diameter // 2
        self.resize(diameter, diameter)
        self.setPosition(center_pos.x() - half, center_pos.y() - half)

        self._duration_ms = PRESET_DURATIONS[self.preset]
        self._anim = QVariantAnimation(self)
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.setDuration(self._duration_ms)
        self._anim.valueChanged.connect(self._on_value_changed)
        self._anim.finished.connect(self.finish)

    @staticmethod
    def _build_particles(preset: str, base_angle: float) -> tuple[object, ...]:
        if preset == "starburst":
            palette = ("#FACC15", "#FB923C", "#FEF08A", "#F59E0B")
            return tuple(
                _StarParticle(
                    angle=base_angle + (i / 14.0) * math.tau + random.uniform(-0.14, 0.14),
                    dist=random.uniform(34.0, 54.0),
                    size=random.uniform(2.2, 4.0),
                    is_star=(i % 2 == 0),
                    color=palette[i % len(palette)],
                    delay=random.uniform(0.0, 0.08),
                )
                for i in range(14)
            )
        if preset == "confetti":
            palette = ("#38BDF8", "#FB7185", "#34D399", "#FBBF24", "#A78BFA")
            shapes = ("circle", "rect", "diamond")
            items = []
            for i in range(16):
                ang = base_angle + (i / 16.0) * math.tau + random.uniform(-0.22, 0.22)
                speed = random.uniform(65.0, 116.0)
                items.append(
                    _ConfettiParticle(
                        vx=math.cos(ang) * speed,
                        vy=math.sin(ang) * speed - random.uniform(10.0, 26.0),
                        rot=random.uniform(0.0, math.tau),
                        vrot=random.uniform(-7.0, 7.0),
                        size=random.uniform(2.8, 4.5),
                        shape=shapes[i % len(shapes)],
                        color=palette[i % len(palette)],
                    )
                )
            return tuple(items)
        if preset == "cyber":
            palette = ("#22D3EE", "#818CF8", "#38BDF8")
            return tuple(
                _CyberParticle(
                    angle=base_angle + (i / 10.0) * math.tau,
                    swirl=random.uniform(0.38, 0.65),
                    dist=random.uniform(30.0, 48.0),
                    size=random.uniform(1.8, 3.0),
                    color=palette[i % len(palette)],
                )
                for i in range(10)
            )
        if preset == "firefly":
            palette = ("#FDE047", "#BEF264", "#5EEAD4", "#FDBA74")
            return tuple(
                _FireflyParticle(
                    angle=base_angle + (i / 12.0) * math.tau + random.uniform(-0.25, 0.25),
                    dist=random.uniform(24.0, 46.0),
                    lift=random.uniform(10.0, 24.0),
                    phase=random.uniform(0.0, math.tau),
                    size=random.uniform(2.2, 3.8),
                    color=palette[i % len(palette)],
                )
                for i in range(12)
            )
        return tuple(
            _DropletParticle(
                angle=base_angle + (i / 8.0) * math.tau + random.uniform(-0.20, 0.20),
                dist=random.uniform(30.0, 48.0),
                size=random.uniform(2.0, 3.4),
                color="#38BDF8" if i % 2 == 0 else "#7DD3FC",
            )
            for i in range(8)
        )

    def start(self) -> None:
        self.showNormal()
        self.update()
        self._anim.start()

    def _on_value_changed(self, value) -> None:
        if not self._closed:
            self._progress = max(0.0, min(1.0, float(value)))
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

        center = QPointF(self.width() / 2.0, self.height() / 2.0)
        painter.translate(center)
        painter.scale(self.scale, self.scale)
        painter.translate(-center)
        t = self._progress
        if self.preset == "starburst":
            self._paint_starburst(painter, center, t)
        elif self.preset == "confetti":
            self._paint_confetti(painter, center, t)
        elif self.preset == "cyber":
            self._paint_cyber(painter, center, t)
        elif self.preset == "firefly":
            self._paint_firefly(painter, center, t)
        else:
            self._paint_ripple(painter, center, t)
        painter.end()

    def _paint_starburst(self, painter: QPainter, center: QPointF, t: float) -> None:
        cx, cy = center.x(), center.y()
        e1 = _ease_out_quart(t)
        if t < 0.25:
            flash_alpha = (1.0 - t / 0.25) * 190.0
            grad = QRadialGradient(center, 16.0)
            grad.setColorAt(0.0, QColor(254, 249, 195, int(round(flash_alpha))))
            grad.setColorAt(1.0, QColor(250, 204, 21, 0))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(grad)
            painter.drawEllipse(center, 16.0, 16.0)

        pen = QPen(_with_alpha("#FACC15", (1.0 - t) * 200.0))
        pen.setWidthF(max(1.0, 2.8 * (1.0 - t)))
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        r1 = 6.0 + 34.0 * e1
        painter.drawEllipse(center, r1, r1)

        if t > 0.08:
            e2 = _ease_out_cubic((t - 0.08) / 0.92)
            pen2 = QPen(_with_alpha("#FB923C", (1.0 - t) * 135.0))
            pen2.setWidthF(max(0.8, 1.8 * (1.0 - t)))
            painter.setPen(pen2)
            r2 = 4.0 + 23.0 * e2
            painter.drawEllipse(center, r2, r2)

        for item in self._particles:
            p: _StarParticle = item  # type: ignore[assignment]
            if t <= p.delay:
                continue
            pt = min(1.0, (t - p.delay) / (1.0 - p.delay))
            ep = _ease_out_quart(pt)
            r = 5.0 + p.dist * ep
            tail_r = max(2.0, r - 9.5 * (1.0 - pt))
            cos_a = math.cos(p.angle)
            sin_a = math.sin(p.angle)
            px, py = cx + cos_a * r, cy + sin_a * r
            tx, ty = cx + cos_a * tail_r, cy + sin_a * tail_r
            fade = (1.0 - pt) ** 1.25

            streak_pen = QPen(_with_alpha(p.color, fade * 165.0))
            streak_pen.setWidthF(1.4)
            streak_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(streak_pen)
            painter.drawLine(QPointF(tx, ty), QPointF(px, py))

            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(_with_alpha(p.color, fade * 255.0))
            if p.is_star:
                painter.save()
                painter.translate(px, py)
                painter.rotate(math.degrees(p.angle + pt * 1.4))
                painter.drawPath(_star_path(p.size * (1.0 - pt * 0.35)))
                painter.restore()
            else:
                rad = p.size * 0.72 * (1.0 - pt * 0.3)
                painter.drawEllipse(QPointF(px, py), rad, rad)

    def _paint_confetti(self, painter: QPainter, center: QPointF, t: float) -> None:
        cx, cy = center.x(), center.y()
        dt = t * (self._duration_ms / 1000.0)
        e = _ease_out_cubic(t)

        ring_pen = QPen(_with_alpha("#38BDF8", (1.0 - t) * 140.0))
        ring_pen.setWidthF(max(0.8, 2.0 * (1.0 - t)))
        painter.setPen(ring_pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        ring_r = 5.0 + 26.0 * e
        painter.drawEllipse(center, ring_r, ring_r)

        drag = (1.0 - math.exp(-4.2 * dt)) / 4.2
        gravity = 145.0 * dt * dt
        scale = max(0.15, 1.0 - (t ** 1.6))
        alpha = ((1.0 - t) ** 1.15) * 255.0

        painter.setPen(Qt.PenStyle.NoPen)
        for item in self._particles:
            p: _ConfettiParticle = item  # type: ignore[assignment]
            px = cx + p.vx * drag
            py = cy + p.vy * drag + gravity
            s = p.size * scale
            painter.save()
            painter.translate(px, py)
            painter.rotate(math.degrees(p.rot + p.vrot * dt))
            painter.setBrush(_with_alpha(p.color, alpha))
            if p.shape == "circle":
                painter.drawEllipse(QPointF(0.0, 0.0), s * 0.85, s * 0.85)
            elif p.shape == "rect":
                painter.drawRoundedRect(QRectF(-s * 1.15, -s * 0.55, s * 2.3, s * 1.1), 1.2, 1.2)
            else:
                diamond = QPainterPath()
                diamond.moveTo(0.0, -s * 1.2)
                diamond.lineTo(s * 0.9, 0.0)
                diamond.lineTo(0.0, s * 1.2)
                diamond.lineTo(-s * 0.9, 0.0)
                diamond.closeSubpath()
                painter.drawPath(diamond)
            painter.restore()

    def _paint_cyber(self, painter: QPainter, center: QPointF, t: float) -> None:
        cx, cy = center.x(), center.y()
        e = _ease_out_quart(t)
        inner_r = 4.0 + 22.0 * e
        outer_r = 8.0 + 36.0 * e

        inner_pen = QPen(_with_alpha("#22D3EE", (1.0 - t) * 210.0))
        inner_pen.setWidthF(max(1.0, 2.2 * (1.0 - t)))
        painter.setPen(inner_pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(center, inner_r, inner_r)

        arc_pen = QPen(_with_alpha("#818CF8", (1.0 - t) * 220.0))
        arc_pen.setWidthF(max(1.1, 2.4 * (1.0 - t)))
        arc_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(arc_pen)
        arc_rect = QRectF(cx - outer_r, cy - outer_r, outer_r * 2.0, outer_r * 2.0)
        span_deg = math.degrees(1.18 * (1.0 - t * 0.35))
        for k in range(3):
            a0_deg = math.degrees(self._base_angle + t * 2.1 + (k * math.tau) / 3.0)
            painter.drawArc(arc_rect, int(round(-a0_deg * 16)), int(round(-span_deg * 16)))

        swirl_ease = _ease_out_cubic(t)
        alpha = ((1.0 - t) ** 1.3) * 255.0
        painter.setPen(Qt.PenStyle.NoPen)
        for item in self._particles:
            p: _CyberParticle = item  # type: ignore[assignment]
            ang = p.angle + p.swirl * swirl_ease
            r = 6.0 + p.dist * e
            px = cx + math.cos(ang) * r
            py = cy + math.sin(ang) * r
            rad = p.size * (1.0 - t * 0.3)
            painter.setBrush(_with_alpha(p.color, alpha))
            painter.drawEllipse(QPointF(px, py), rad, rad)

    def _paint_firefly(self, painter: QPainter, center: QPointF, t: float) -> None:
        cx, cy = center.x(), center.y()
        e = _ease_out_cubic(t)
        glow_r = 12.0 + 28.0 * e

        grad = QRadialGradient(center, glow_r)
        grad.setColorAt(0.0, _with_alpha("#FDE047", (1.0 - t) * 72.0))
        grad.setColorAt(1.0, QColor(94, 234, 212, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(grad)
        painter.drawEllipse(center, glow_r, glow_r)

        fade = (1.0 - t) ** 1.15
        for item in self._particles:
            p: _FireflyParticle = item  # type: ignore[assignment]
            r = 4.0 + p.dist * e
            wobble = math.sin(t * 6.0 + p.phase) * 3.5
            px = cx + math.cos(p.angle) * r + wobble
            py = cy + math.sin(p.angle) * r - p.lift * t * t
            pt_center = QPointF(px, py)

            painter.setBrush(_with_alpha(p.color, fade * 82.0))
            painter.drawEllipse(pt_center, p.size * 2.4, p.size * 2.4)
            painter.setBrush(_with_alpha(p.color, fade * 242.0))
            painter.drawEllipse(pt_center, p.size * 0.85, p.size * 0.85)

    def _paint_ripple(self, painter: QPainter, center: QPointF, t: float) -> None:
        cx, cy = center.x(), center.y()
        painter.setBrush(Qt.BrushStyle.NoBrush)
        rings = (
            (0.00, 40.0, 2.6, 204.0),
            (0.14, 31.0, 2.0, 158.0),
            (0.28, 22.0, 1.5, 122.0),
        )
        for delay, max_r, width, base_alpha in rings:
            if t < delay:
                continue
            rt = (t - delay) / (1.0 - delay)
            er = _ease_out_cubic(rt)
            pen = QPen(_with_alpha("#38BDF8", (1.0 - rt) * base_alpha))
            pen.setWidthF(max(0.8, width * (1.0 - rt)))
            painter.setPen(pen)
            rad = 4.0 + max_r * er
            painter.drawEllipse(center, rad, rad)

        ep = _ease_out_quart(t)
        alpha = ((1.0 - t) ** 1.35) * 255.0
        painter.setPen(Qt.PenStyle.NoPen)
        for item in self._particles:
            p: _DropletParticle = item  # type: ignore[assignment]
            r = 6.0 + p.dist * ep
            px = cx + math.cos(p.angle) * r
            py = cy + math.sin(p.angle) * r
            rad = p.size * (1.0 - t * 0.35)
            painter.setBrush(_with_alpha(p.color, alpha))
            painter.drawEllipse(QPointF(px, py), rad, rad)


# Keep alias for backwards compatibility with any external import.
ClickRippleWidget = ClickRippleWindow


class _ClickWatcher(QObject):
    def __init__(
        self,
        *,
        active: bool = True,
        preset: str = DEFAULT_PRESET,
        scale_pct: int = DEFAULT_SCALE_PCT,
    ) -> None:
        super().__init__(None)
        self.active = active
        self.preset = preset if preset in PRESET_DURATIONS else DEFAULT_PRESET
        self.scale_pct = _clamp_scale_pct(scale_pct)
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

    def _spawn_ripple(
        self,
        pos: QPoint,
        *,
        preset: str | None = None,
        scale: float | None = None,
    ) -> None:
        chosen = preset if preset in PRESET_DURATIONS else self.preset
        chosen_scale = (self.scale_pct / 100.0) if scale is None else float(scale)
        ripple = ClickRippleWindow(
            pos,
            preset=chosen,
            scale=chosen_scale,
            on_finished=self._discard_ripple,
        )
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
        self.active: bool = True
        self.preset: str = DEFAULT_PRESET
        self.scale_pct: int = DEFAULT_SCALE_PCT
        self._state_file: Path | None = None

    def _load_state(self, state_file: Path) -> None:
        self._state_file = state_file
        if not state_file.is_file():
            return
        try:
            payload = json.loads(state_file.read_text(encoding="utf-8"))
        except (OSError, ValueError, TypeError):
            return
        if not isinstance(payload, dict):
            return
        if isinstance(payload.get("active"), bool):
            self.active = payload["active"]
        saved_preset = payload.get("preset")
        if isinstance(saved_preset, str) and saved_preset in PRESET_DURATIONS:
            self.preset = saved_preset
        saved_scale = payload.get("scale")
        if not isinstance(saved_scale, bool) and isinstance(saved_scale, (int, float)):
            self.scale_pct = _clamp_scale_pct(saved_scale)

    def _save_state(self, context: AppContext | None = None) -> None:
        target = self._state_file
        if target is None and context is not None:
            target = context.data_dir / "settings.json"
            self._state_file = target
        if target is None:
            return
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(
                json.dumps(
                    {
                        "active": self.active,
                        "preset": self.preset,
                        "scale": self.scale_pct,
                    },
                    indent=2,
                ),
                encoding="utf-8",
            )
        except OSError:
            pass

    def _ensure_loaded(self, context: AppContext) -> None:
        if self._state_file is None:
            self._load_state(context.data_dir / "settings.json")

    def start(self, context: AppContext) -> _ClickWatcher:
        self._load_state(context.data_dir / "settings.json")
        watcher = _ClickWatcher(
            active=self.active,
            preset=self.preset,
            scale_pct=self.scale_pct,
        )
        self.watcher = watcher
        return watcher

    def stop(self, watcher: _ClickWatcher) -> None:
        if self.watcher is watcher:
            self.watcher = None
        watcher.shutdown()

    def is_checked(self, context: AppContext) -> bool:
        self._ensure_loaded(context)
        return self.active if self.watcher is None else self.watcher.active

    def toggle(self, context: AppContext) -> None:
        self._ensure_loaded(context)
        self.active = not self.active
        if self.watcher is not None:
            self.watcher.active = self.active
        self._save_state(context)

    def get_preset(self, context: AppContext) -> str:
        self._ensure_loaded(context)
        return self.preset if self.watcher is None else self.watcher.preset

    def set_preset(self, context: AppContext, value: object) -> None:
        self._ensure_loaded(context)
        new_preset = str(value)
        if new_preset not in PRESET_DURATIONS:
            return
        self.preset = new_preset
        if self.watcher is not None:
            self.watcher.preset = new_preset
        self._save_state(context)
        if self.watcher is not None and self.watcher.active:
            self.watcher._spawn_ripple(QCursor.pos(), preset=new_preset)

    def get_scale(self, context: AppContext) -> int:
        self._ensure_loaded(context)
        return self.scale_pct if self.watcher is None else self.watcher.scale_pct

    def set_scale(self, context: AppContext, value: object) -> None:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return
        self._ensure_loaded(context)
        clamped = _clamp_scale_pct(value)
        self.scale_pct = clamped
        if self.watcher is not None:
            self.watcher.scale_pct = clamped
        self._save_state(context)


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
            label=_t("启用鼠标点击特效", "Enable Mouse Click Effect"),
            icon=icon,
            triggered=runtime.toggle,
            checkable=True,
            is_checked=runtime.is_checked,
            order=50,
        )
    )
    registrar.register_setting(
        PluginSettingContribution(
            id=f"{PLUGIN_ID}.setting.preset",
            label=lambda: _t("点击特效样式", "Click Effect Style"),
            description=lambda: _t(
                "选择鼠标左键按下时绽放的粒子与波纹风格",
                "Choose the particle and ripple style shown on left click",
            ),
            kind="choice",
            options=tuple(
                (lambda zh=zh_name, en=en_name: _t(zh, en), preset_id)
                for preset_id, zh_name, en_name, _duration in PRESET_DEFS
            ),
            get_value=runtime.get_preset,
            set_value=runtime.set_preset,
            order=10,
        )
    )
    registrar.register_setting(
        PluginSettingContribution(
            id=f"{PLUGIN_ID}.setting.scale",
            label=lambda: _t("特效尺寸百分比", "Effect Scale (%)"),
            description=lambda: _t(
                "调整点击粒子与波纹的整体半径比例（默认 100%）",
                "Scale the overall radius of click particles and ripples (default 100%)",
            ),
            kind="int",
            minimum=MIN_SCALE_PCT,
            maximum=MAX_SCALE_PCT,
            get_value=runtime.get_scale,
            set_value=runtime.set_scale,
            order=20,
        )
    )
