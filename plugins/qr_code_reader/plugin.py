"""QR code & LSB hidden watermark reader for ScreenPinKit-PySide6 (Plugin API v2)."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
from PySide6.QtGui import QIcon, QImage
from PySide6.QtWidgets import QApplication

from screenpinkit.i18n import get_language
from screenpinkit.plugins import PinMenuContribution, PinWindowContext

PLUGIN_ID = "com.interwovencode.qr_code_reader"
_ICON_PATH = Path(__file__).resolve().parent / "icons" / "qr_code.svg"


def _t(zh: str, en: str) -> str:
    return en if get_language() == "en" else zh


def _decode_array(detector: cv2.QRCodeDetector, gray_or_bgr: np.ndarray) -> str:
    ok, decoded_info, _points, _ = detector.detectAndDecodeMulti(gray_or_bgr)
    if ok and decoded_info:
        texts = [item for item in decoded_info if item]
        if texts:
            return "\n".join(texts)
    single, _pts, _ = detector.detectAndDecode(gray_or_bgr)
    return single or ""


def decode_qr_or_lsb(image: QImage) -> tuple[str, bool]:
    """Return ``(decoded_text, from_lsb_watermark)`` from a ``QImage``."""
    rgba_img = image.convertToFormat(QImage.Format.Format_RGBA8888)
    width, height = rgba_img.width(), rgba_img.height()
    if width <= 0 or height <= 0:
        return "", False
    bpl = rgba_img.bytesPerLine()
    buf = np.frombuffer(rgba_img.constBits(), dtype=np.uint8).reshape((height, bpl))
    rgba = buf[:, : width * 4].reshape((height, width, 4))
    rgb = np.ascontiguousarray(rgba[:, :, :3])

    detector = cv2.QRCodeDetector()
    direct = _decode_array(detector, cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR))
    if direct:
        return direct, False

    # Reconstruct LSB plane written by CombineWatermark: ((r&1)<<7) | ((g&1)<<6) | ((b&1)<<5)
    lsb = (
        ((rgb[:, :, 0] & 0x01) << 7)
        | ((rgb[:, :, 1] & 0x01) << 6)
        | ((rgb[:, :, 2] & 0x01) << 5)
    ).astype(np.uint8)
    # Normalize binary contrast (0 vs 224 -> 0 vs 255) for robust QR finder detection
    binary = np.where(lsb >= 128, np.uint8(255), np.uint8(0))
    hidden = _decode_array(detector, binary)
    if hidden:
        return hidden, True
    return "", False


def _scan_pin_window(context: PinWindowContext) -> None:
    image = context.export_image(kind="copy")
    text, from_lsb = decode_qr_or_lsb(image)
    if not text:
        context.show_message(
            _t("二维码识别", "QR Code Reader"),
            _t("未检测到二维码或隐藏水印。", "No QR code or hidden watermark detected."),
        )
        return
    QApplication.clipboard().setText(text)
    if from_lsb:
        title = _t("已识别隐藏水印（已复制）", "Hidden Watermark Decoded (Copied)")
    else:
        title = _t("二维码已识别（已复制）", "QR Code Decoded (Copied)")
    context.show_message(title, text)


def register(registrar) -> None:
    icon = QIcon(str(_ICON_PATH)) if _ICON_PATH.is_file() else QIcon()
    registrar.register_pin_menu_item(
        PinMenuContribution(
            id=f"{PLUGIN_ID}.scan",
            label=_t("识别二维码 / 水印", "Scan QR / Watermark"),
            icon=icon,
            menu_path=(_t("插件", "Plugins"),),
            triggered=_scan_pin_window,
            order=30,
        )
    )
