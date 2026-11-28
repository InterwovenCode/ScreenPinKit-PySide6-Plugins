"""LSB QR-code watermark export filter for ScreenPinKit-PySide6 (Plugin API v2)."""

from __future__ import annotations

import json
from pathlib import Path

import cv2
import numpy as np
from PySide6.QtGui import QIcon, QImage
from PySide6.QtWidgets import QInputDialog

from screenpinkit.i18n import get_language
from screenpinkit.plugins import (
    AppContext,
    ExportFilterContribution,
    TrayActionContribution,
)

PLUGIN_ID = "com.interwovencode.combine_watermark"
DEFAULT_TEXT = "https://github.com/YaoXuanZhi/ScreenPinKit"
_ICON_PATH = Path(__file__).resolve().parent / "icons" / "watermark.svg"


def _t(zh: str, en: str) -> str:
    return en if get_language() == "en" else zh


def _config_path(data_dir: Path) -> Path:
    return data_dir / "watermark.json"


def _read_watermark_text(data_dir: Path | None) -> str:
    if data_dir is not None:
        cfg = _config_path(data_dir)
        if cfg.is_file():
            try:
                data = json.loads(cfg.read_text(encoding="utf-8"))
                text = str(data.get("text", "")).strip()
                if text:
                    return text
            except (OSError, ValueError, TypeError):
                pass
    return DEFAULT_TEXT


def encode_qr_mask(text: str, max_width: int, max_height: int) -> np.ndarray:
    """Encode text into a grayscale uint8 QR matrix sized to fit inside target dimensions."""
    encoder = cv2.QRCodeEncoder.create()
    raw = encoder.encode(text)
    if raw is None or raw.size == 0:
        raise RuntimeError("QRCodeEncoder returned an empty matrix")
    padded = np.pad(raw, 4, constant_values=255)
    qh, qw = padded.shape[:2]
    scale = min(3, max_width // qw, max_height // qh)
    if scale >= 2:
        return cv2.resize(
            padded,
            (qw * scale, qh * scale),
            interpolation=cv2.INTER_NEAREST,
        )
    if qw <= max_width and qh <= max_height:
        return padded
    raise ValueError(
        f"Image ({max_width}x{max_height}) is smaller than minimum QR watermark ({qw}x{qh})"
    )


def embed_lsb_watermark(image: QImage, text: str) -> QImage:
    """Embed QR code bits into the RGB least-significant bits (matching legacy encoding)."""
    rgba_img = image.convertToFormat(QImage.Format.Format_RGBA8888)
    width, height = rgba_img.width(), rgba_img.height()
    bpl = rgba_img.bytesPerLine()
    buf = np.frombuffer(rgba_img.constBits(), dtype=np.uint8).reshape((height, bpl))
    pixels = buf[:, : width * 4].reshape((height, width, 4)).copy()

    qr = encode_qr_mask(text, width, height)
    qh, qw = qr.shape[:2]

    region = pixels[:qh, :qw, :3]
    bits_r = (qr >> 7) & 0x01
    bits_g = (qr >> 6) & 0x01
    bits_b = (qr >> 5) & 0x01
    region[:, :, 0] = (region[:, :, 0] & 0xFE) | bits_r
    region[:, :, 1] = (region[:, :, 1] & 0xFE) | bits_g
    region[:, :, 2] = (region[:, :, 2] & 0xFE) | bits_b

    out = QImage(pixels.data, width, height, width * 4, QImage.Format.Format_RGBA8888)
    return out.copy()


class _WatermarkState:
    def __init__(self) -> None:
        self.data_dir: Path | None = None

    def apply(self, image: QImage, _kind: str) -> QImage:
        text = _read_watermark_text(self.data_dir)
        return embed_lsb_watermark(image, text)

    def configure(self, context: AppContext) -> None:
        self.data_dir = context.data_dir
        current = _read_watermark_text(context.data_dir)
        value, ok = QInputDialog.getText(
            None,
            _t("设置嵌入水印文本", "Configure Watermark Text"),
            _t("水印内容（二维码文本/链接）：", "Watermark QR text / URL:"),
            text=current,
        )
        if not ok:
            return
        cleaned = value.strip() or DEFAULT_TEXT
        _config_path(context.data_dir).write_text(
            json.dumps({"text": cleaned}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        context.show_message(
            _t("嵌入水印", "Watermark"),
            _t("水印内容已更新：{text}", "Watermark text updated: {text}").format(text=cleaned),
        )


def register(registrar) -> None:
    state = _WatermarkState()
    icon = QIcon(str(_ICON_PATH)) if _ICON_PATH.is_file() else QIcon()
    registrar.register_export_filter(
        ExportFilterContribution(
            id=f"{PLUGIN_ID}.embed",
            apply=state.apply,
            kinds=("save", "copy"),
            order=20,
        )
    )
    registrar.register_tray_action(
        TrayActionContribution(
            id=f"{PLUGIN_ID}.configure",
            label=_t("设置水印内容…", "Watermark Text…"),
            tooltip=_t("配置保存与复制时嵌入的隐藏二维码内容", "Set hidden QR watermark text"),
            icon=icon,
            triggered=state.configure,
            order=20,
        )
    )
