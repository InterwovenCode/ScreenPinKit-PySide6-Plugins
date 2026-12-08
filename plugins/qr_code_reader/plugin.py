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


def _qimage_to_rgba(image: QImage) -> np.ndarray | None:
    if image.isNull():
        return None
    rgba_img = image.convertToFormat(QImage.Format.Format_RGBA8888)
    width, height = rgba_img.width(), rgba_img.height()
    if width <= 0 or height <= 0:
        return None
    bpl = rgba_img.bytesPerLine()
    buf = np.frombuffer(rgba_img.constBits(), dtype=np.uint8).reshape((height, bpl))
    return np.array(buf[:, : width * 4].reshape((height, width, 4)), copy=True)


def _rgba_to_white_composited_bgr(rgba: np.ndarray) -> np.ndarray:
    rgb = rgba[:, :, :3]
    alpha = rgba[:, :, 3]
    if (alpha < 255).any():
        alpha_f = alpha[:, :, None].astype(np.float32) / 255.0
        composited = np.rint(
            rgb.astype(np.float32) * alpha_f + 255.0 * (1.0 - alpha_f)
        ).astype(np.uint8)
        return cv2.cvtColor(composited, cv2.COLOR_RGB2BGR)
    return cv2.cvtColor(np.ascontiguousarray(rgb), cv2.COLOR_RGB2BGR)


def _decode_single_or_multi(detector, img: np.ndarray, *, multi: bool = True) -> str:
    if multi:
        try:
            ok, decoded_info, _points, _ = detector.detectAndDecodeMulti(img)
            if ok and decoded_info:
                texts = [item for item in decoded_info if item]
                if texts:
                    return "\n".join(texts)
        except cv2.error:
            pass
    try:
        single, _pts, _ = detector.detectAndDecode(img)
        if single:
            return single
    except cv2.error:
        pass
    return ""


def _create_aruco_detector():
    if not hasattr(cv2, "QRCodeDetectorAruco"):
        return None
    try:
        return cv2.QRCodeDetectorAruco()
    except cv2.error:
        return None


def _decode_detected_rois(det: cv2.QRCodeDetector, aruco, img: np.ndarray) -> str:
    """When localization finds a small/soft QR inside a larger screenshot, crop & upscale."""
    height, width = img.shape[:2]
    rois: list[np.ndarray] = []
    for detector in (aruco, det):
        if detector is None:
            continue
        try:
            ok, pts = detector.detectMulti(img)
        except cv2.error:
            ok, pts = False, None
        if not ok or pts is None:
            try:
                ok, pts = detector.detect(img)
            except cv2.error:
                ok, pts = False, None
        if ok and pts is not None:
            arr = np.asarray(pts)
            if arr.ndim == 2 and arr.shape == (4, 2):
                rois.append(arr)
            elif arr.ndim == 3:
                for quad in arr:
                    if quad.shape == (4, 2):
                        rois.append(quad)

    for quad in rois[:6]:
        xs = quad[:, 0]
        ys = quad[:, 1]
        x0, x1 = float(np.min(xs)), float(np.max(xs))
        y0, y1 = float(np.min(ys)), float(np.max(ys))
        margin = max(16.0, 0.25 * max(x1 - x0, y1 - y0))
        left = max(0, int(np.floor(x0 - margin)))
        top = max(0, int(np.floor(y0 - margin)))
        right = min(width, int(np.ceil(x1 + margin)))
        bottom = min(height, int(np.ceil(y1 + margin)))
        if right - left < 16 or bottom - top < 16:
            continue
        crop = img[top:bottom, left:right]
        pad = 24
        border_val = (255, 255, 255) if crop.ndim == 3 else 255
        crop_pad = cv2.copyMakeBorder(
            crop, pad, pad, pad, pad, cv2.BORDER_CONSTANT, value=border_val
        )
        for scale in (2.0, 3.0):
            if max(crop_pad.shape[:2]) * scale > 1600:
                continue
            up = cv2.resize(
                crop_pad, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC
            )
            up_gray = cv2.cvtColor(up, cv2.COLOR_BGR2GRAY) if up.ndim == 3 else up
            _, up_otsu = cv2.threshold(
                up_gray, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU
            )
            blur = cv2.GaussianBlur(up_gray, (5, 5), 0)
            _, blur_otsu = cv2.threshold(
                blur, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU
            )
            eroded = cv2.erode(up_otsu, np.ones((3, 3), np.uint8), iterations=1)
            inv_otsu = 255 - up_otsu
            for candidate in (up, up_otsu, blur_otsu, eroded, inv_otsu):
                res = _decode_single_or_multi(det, candidate, multi=False)
                if res:
                    return res
                if aruco is not None:
                    res = _decode_single_or_multi(aruco, candidate, multi=False)
                    if res:
                        return res
    return ""


def _decode_visible_qr(bgr: np.ndarray) -> str:
    det = cv2.QRCodeDetector()
    aruco = _create_aruco_detector()

    # 1. Fast path on composited BGR image
    res = _decode_single_or_multi(det, bgr, multi=True)
    if res:
        return res
    if aruco is not None:
        res = _decode_single_or_multi(aruco, bgr, multi=True)
        if res:
            return res

    # 2. Crop and upscale localized candidates in large screenshots
    res = _decode_detected_rois(det, aruco, bgr)
    if res:
        return res

    # 3. Padded grayscale + Otsu threshold (fixes missing quiet zone & color/gradient contrast)
    height, width = bgr.shape[:2]
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY) if bgr.ndim == 3 else bgr
    pad = max(16, min(48, min(height, width) // 8))
    gray_pad = cv2.copyMakeBorder(
        gray, pad, pad, pad, pad, cv2.BORDER_CONSTANT, value=255
    )
    _, otsu = cv2.threshold(gray_pad, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)
    for candidate in (gray_pad, otsu):
        res = _decode_single_or_multi(det, candidate, multi=True)
        if res:
            return res
        if aruco is not None:
            res = _decode_single_or_multi(aruco, candidate, multi=False)
            if res:
                return res

    # 4. Cubic upscale for small / blurry QR images
    max_dim = max(height, width)
    if max_dim <= 960:
        for scale in (2.0, 3.0):
            if max_dim * scale > 2400:
                continue
            up = cv2.resize(
                gray_pad, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC
            )
            _, up_otsu = cv2.threshold(up, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)
            for candidate in (up, up_otsu):
                res = _decode_single_or_multi(det, candidate, multi=False)
                if res:
                    return res
                if aruco is not None:
                    res = _decode_single_or_multi(aruco, candidate, multi=False)
                    if res:
                        return res

    # 5. Inverted polarity (dark-mode / white-on-black QR codes)
    inv_otsu = 255 - otsu
    res = _decode_single_or_multi(det, inv_otsu, multi=True)
    if res:
        return res
    if aruco is not None:
        res = _decode_single_or_multi(aruco, inv_otsu, multi=False)
        if res:
            return res

    # 6. Connect stylized dot / rounded modules via blur+Otsu & dark dilation (binary erode)
    blur_src = gray_pad
    src_for_morph = otsu
    if max_dim <= 960:
        blur_src = cv2.resize(
            gray_pad, None, fx=2.0, fy=2.0, interpolation=cv2.INTER_CUBIC
        )
        _, src_for_morph = cv2.threshold(
            blur_src, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU
        )
    _, blur_otsu = cv2.threshold(
        cv2.GaussianBlur(blur_src, (5, 5), 0),
        0,
        255,
        cv2.THRESH_BINARY | cv2.THRESH_OTSU,
    )
    for candidate in (blur_otsu,):
        res = _decode_single_or_multi(det, candidate, multi=False)
        if res:
            return res
        if aruco is not None:
            res = _decode_single_or_multi(aruco, candidate, multi=False)
            if res:
                return res
    for ksize in (3, 5):
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (ksize, ksize))
        connected = cv2.erode(src_for_morph, kernel, iterations=1)
        res = _decode_single_or_multi(det, connected, multi=False)
        if res:
            return res
        if aruco is not None:
            res = _decode_single_or_multi(aruco, connected, multi=False)
            if res:
                return res

    # 7. Adaptive threshold for uneven lighting / gradients
    adapt = cv2.adaptiveThreshold(
        gray_pad, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 31, 7
    )
    return _decode_single_or_multi(det, adapt, multi=False)


def _decode_lsb_plane(rgba: np.ndarray) -> str:
    # Reconstruct LSB plane written by CombineWatermark: ((r&1)<<7) | ((g&1)<<6) | ((b&1)<<5)
    lsb = (
        ((rgba[:, :, 0] & 0x01) << 7)
        | ((rgba[:, :, 1] & 0x01) << 6)
        | ((rgba[:, :, 2] & 0x01) << 5)
    ).astype(np.uint8)
    # Normalize binary contrast (0 vs 224 -> 0 vs 255) without alpha blending so LSB stays intact
    binary = np.where(lsb >= 128, np.uint8(255), np.uint8(0))
    det = cv2.QRCodeDetector()
    direct = _decode_single_or_multi(det, binary, multi=True)
    if direct:
        return direct

    height, width = binary.shape[:2]
    pad = max(16, min(48, min(height, width) // 8))
    padded = cv2.copyMakeBorder(
        binary, pad, pad, pad, pad, cv2.BORDER_CONSTANT, value=255
    )
    res = _decode_single_or_multi(det, padded, multi=False)
    if res:
        return res
    if max(height, width) <= 640:
        up = cv2.resize(padded, None, fx=2.0, fy=2.0, interpolation=cv2.INTER_NEAREST)
        return _decode_single_or_multi(det, up, multi=False)
    return ""


def decode_qr_or_lsb(image: QImage) -> tuple[str, bool]:
    """Return ``(decoded_text, from_lsb_watermark)`` from a ``QImage``."""
    rgba = _qimage_to_rgba(image)
    if rgba is None:
        return "", False

    bgr = _rgba_to_white_composited_bgr(rgba)
    visible = _decode_visible_qr(bgr)
    if visible:
        return visible, False

    hidden = _decode_lsb_plane(rgba)
    if hidden:
        return hidden, True
    return "", False


def _export_scan_image(context: PinWindowContext) -> QImage:
    try:
        return context.export_image(kind="copy", include_chrome=False, include_shadow=False)
    except TypeError:
        return context.export_image(kind="copy")


def _notify(
    context: PinWindowContext,
    title: str,
    message: str = "",
    *,
    level: str = "info",
    duration: int = 2000,
    closable: bool = True,
    copyable: bool = False,
) -> None:
    if hasattr(context, "show_notice"):
        context.show_notice(
            title,
            message,
            level=level,
            duration=duration,
            closable=closable,
            copyable=copyable,
        )
        return
    if copyable and message:
        QApplication.clipboard().setText(message)
    context.show_message(title, message or title)


def _scan_pin_window(context: PinWindowContext) -> None:
    try:
        image = _export_scan_image(context)
        text, _from_lsb = decode_qr_or_lsb(image)
    except Exception as error:
        fail_title = _t("二维码识别失败", "QR Code Scan Failed")
        _notify(
            context,
            fail_title,
            f"{fail_title}：{error}",
            level="error",
            duration=5000,
            closable=True,
        )
        return

    if not text:
        _notify(
            context,
            _t("没有检测到二维码", "No QR code detected"),
            "",
            level="info",
            duration=2000,
            closable=False,
        )
        return

    _notify(
        context,
        _t("二维码识别成功", "QR Code Decoded"),
        text,
        level="success",
        duration=-1,
        closable=True,
        copyable=True,
    )


def register(registrar) -> None:
    icon = QIcon(str(_ICON_PATH)) if _ICON_PATH.is_file() else QIcon()
    registrar.register_pin_menu_item(
        PinMenuContribution(
            id=f"{PLUGIN_ID}.scan",
            label=_t("二维码识别", "Scan QR Code"),
            icon=icon,
            menu_path=(),
            triggered=_scan_pin_window,
            order=30,
        )
    )
