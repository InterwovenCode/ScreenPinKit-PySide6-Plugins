"""Global hotkey configuration viewer plugin for ScreenPinKit-PySide6 (Plugin API v2)."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QSettings
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from screenpinkit.i18n import get_language
from screenpinkit.plugins import AppContext, TrayActionContribution
from screenpinkit.settings import AppSettings, HOTKEY_NAMES

PLUGIN_ID = "com.interwovencode.global_hotkey_viewer"
_ICON_PATH = Path(__file__).resolve().parent / "icons" / "hotkey_viewer.svg"

_LABELS_ZH: dict[str, str] = {
    "capture": "截图",
    "repeat": "重复上次截图",
    "paste": "剪贴板贴图",
    "mouse_through": "切换鼠标穿透",
    "screen_paint": "屏幕画笔",
    "switch_screen_paint": "显隐屏幕画笔",
}

_LABELS_EN: dict[str, str] = {
    "capture": "Capture",
    "repeat": "Repeat Capture",
    "paste": "Paste Pin",
    "mouse_through": "Toggle Click-Through",
    "screen_paint": "Screen Paint",
    "switch_screen_paint": "Toggle Screen Paint",
}


def _t(zh: str, en: str) -> str:
    return en if get_language() == "en" else zh


def format_hotkey_summary(store: QSettings | None = None) -> str:
    qsettings = store or QSettings("ScreenPinKit", "ScreenPinKit-PySide6")
    app_settings = AppSettings(qsettings)
    english = get_language() == "en"
    labels = _LABELS_EN if english else _LABELS_ZH
    unset = "(unset)" if english else "（未设置）"
    lines: list[str] = []
    for name in HOTKEY_NAMES:
        seq = app_settings.hotkeys.get(name, "").strip() or unset
        lines.append(f"{labels.get(name, name)}: {seq}")
    return "\n".join(lines)


def _show_hotkeys(context: AppContext) -> None:
    summary = format_hotkey_summary()
    QApplication.clipboard().setText(summary)
    context.show_message(
        _t("全局快捷键（已复制到剪贴板）", "Global Hotkeys (Copied)"),
        summary,
    )


def register(registrar) -> None:
    icon = QIcon(str(_ICON_PATH)) if _ICON_PATH.is_file() else QIcon()
    registrar.register_tray_action(
        TrayActionContribution(
            id=f"{PLUGIN_ID}.show",
            label=_t("查看全局快捷键", "View Global Hotkeys"),
            tooltip=_t("显示当前快捷键绑定并复制到剪贴板", "Show current global hotkeys and copy to clipboard"),
            icon=icon,
            triggered=_show_hotkeys,
            order=60,
        )
    )
