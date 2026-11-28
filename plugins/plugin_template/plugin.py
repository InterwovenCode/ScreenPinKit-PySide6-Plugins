"""Minimal ScreenPinKit-PySide6 Plugin API v2 starter template.

Copy this directory, change ``id`` in ``plugin.toml`` and ``PLUGIN_ID`` below,
and register any combination of tools, toolbar actions, pin menu items,
export filters, tray actions, or background app extensions.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtGui import QIcon

from screenpinkit.i18n import get_language
from screenpinkit.plugins import (
    AppContext,
    PinMenuContribution,
    PinWindowContext,
    ToolbarActionContribution,
    TrayActionContribution,
)

PLUGIN_ID = "com.interwovencode.plugin_template"
_ICON_PATH = Path(__file__).resolve().parent / "icons" / "plugin_template.svg"


def _t(zh: str, en: str) -> str:
    return en if get_language() == "en" else zh


def _on_pin_action(context: PinWindowContext) -> None:
    size = context.image_size
    context.show_message(
        _t("插件模板", "Plugin Template"),
        _t(
            "贴图尺寸：{w} × {h}",
            "Pin size: {w} × {h}",
        ).format(w=size.width(), h=size.height()),
    )


def _on_tray_action(context: AppContext) -> None:
    context.show_message(
        _t("插件模板", "Plugin Template"),
        _t(
            "数据目录：{path}",
            "Plugin data dir: {path}",
        ).format(path=context.data_dir),
    )


def register(registrar) -> None:
    icon = QIcon(str(_ICON_PATH)) if _ICON_PATH.is_file() else QIcon()
    registrar.register_toolbar_action(
        ToolbarActionContribution(
            id=f"{PLUGIN_ID}.toolbar_hello",
            label=_t("模板示例", "Template Demo"),
            tooltip=_t("插件模板工具栏按钮示例", "Plugin template toolbar action demo"),
            icon=icon,
            triggered=_on_pin_action,
            order=90,
        )
    )
    registrar.register_pin_menu_item(
        PinMenuContribution(
            id=f"{PLUGIN_ID}.menu_hello",
            label=_t("模板示例", "Template Demo"),
            icon=icon,
            menu_path=(_t("插件", "Plugins"),),
            triggered=_on_pin_action,
            order=90,
        )
    )
    registrar.register_tray_action(
        TrayActionContribution(
            id=f"{PLUGIN_ID}.tray_hello",
            label=_t("插件模板：查看数据目录", "Plugin Template: Data Dir"),
            icon=icon,
            triggered=_on_tray_action,
            order=90,
        )
    )
