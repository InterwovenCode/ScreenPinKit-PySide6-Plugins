# ScreenPinKit-PySide6-Plugins

[ScreenPinKit-PySide6](https://gitee.com/yaoxuanzhi/ScreenPinKit-PySide6) 官方插件市场目录（`schema: 2`）与首批 **Plugin API v2** 官方插件仓库。

> **与原版 PyQt5 插件彻底隔离**：本仓库不兼容原版 PyQt5 的 `PluginInterface` / `qfluentwidgets` / `pynput` 插件。本仓库中的所有插件均提供标准 `plugin.toml` 清单，基于 `PySide6 >= 6.8` 与宿主公开的 `screenpinkit.plugins` API v2 运行。

---

## 目录地址（默认内置于 ScreenPinKit-PySide6）

```text
https://raw.githubusercontent.com/InterwovenCode/ScreenPinKit-PySide6-Plugins/main/plugin_market/index.json
```

打开 ScreenPinKit 系统托盘 → **设置** → **插件市场** 即可浏览、筛选（全部 / 已安装 / 有更新）、一键安装、更新、启停或卸载（本机需安装 `git` 并在 `PATH` 中可用）。

---

## 官方插件列表（`v1.0.0`）

| 插件名称 | 插件 ID | 目录 | 平台 | 贡献类型与功能说明 |
| --- | --- | --- | --- | --- |
| **桌面时钟**<br>Desktop Clock | `com.interwovencode.desktop_clock` | [`plugins/desktop_clock`](plugins/desktop_clock) | Win / macOS / Linux | `AppExtension` + `TrayAction`：桌面右下角拟物表盘挂件，支持鼠标左键拖拽记忆位置与托盘菜单快捷显隐 |
| **嵌入水印**<br>Embed Watermark | `com.interwovencode.combine_watermark` | [`plugins/combine_watermark`](plugins/combine_watermark) | Win / macOS / Linux | `ExportFilter` + `TrayAction`：保存或复制贴图时将自定义文本生成二维码并经 RGB 最低有效位（LSB）隐写嵌入图像，可在托盘配置水印文本 |
| **二维码识别**<br>QR Code Reader | `com.interwovencode.qr_code_reader` | [`plugins/qr_code_reader`](plugins/qr_code_reader) | Win / macOS / Linux | `PinMenu`：贴图右键菜单「插件 → 识别二维码 / 水印」，支持识别普通二维码与还原提取 LSB 隐藏二维码水印并自动复制到剪贴板 |
| **桌面鼠标移动特效**<br>Desktop Particle Effect | `com.interwovencode.desktop_effect` | [`plugins/desktop_effect`](plugins/desktop_effect) | Win / macOS / Linux | `AppExtension` + `TrayAction`：全屏鼠标穿透的星座几何粒子连线与三角网格动画，跟随光标互动，支持托盘开关 |
| **鼠标点击特效**<br>Mouse Click Ripple | `com.interwovencode.mouse_click_effect` | [`plugins/mouse_click_effect`](plugins/mouse_click_effect) | Windows (`win32`) | `AppExtension` + `TrayAction`：每次鼠标左键点击处绽放柔和环形水波纹穿透动画，不遮挡底层窗口点击 |
| **全局快捷键查看器**<br>Global Hotkey Viewer | `com.interwovencode.global_hotkey_viewer` | [`plugins/global_hotkey_viewer`](plugins/global_hotkey_viewer) | Win / macOS / Linux | `TrayAction`：在系统托盘「插件」子菜单一键查看当前已配置的全局快捷键清单并复制到剪贴板 |
| **插件开发模板**<br>Plugin Starter Template | `com.interwovencode.plugin_template` | [`plugins/plugin_template`](plugins/plugin_template) | Win / macOS / Linux | `ToolbarAction` + `PinMenu` + `TrayAction`：面向开发者的最小参考模板，演示多入口注册与 `context.data_dir`（安装后默认禁用） |

---

## 仓库结构

```text
ScreenPinKit-PySide6-Plugins/
├── plugin_market/
│   └── index.json                  # 插件市场目录索引（schema: 2）
└── plugins/
    ├── desktop_clock/              # 桌面时钟（含 icons/、images/、preview/）
    ├── combine_watermark/          # LSB 隐写二维码水印
    ├── qr_code_reader/             # 二维码与隐藏水印识别
    ├── desktop_effect/             # 桌面粒子连线特效
    ├── mouse_click_effect/         # Windows 鼠标左键点击水波纹
    ├── global_hotkey_viewer/       # 全局快捷键查看与复制
    └── plugin_template/            # Plugin API v2 最小起步模板
```

---

## 开发与上架第三方插件

### 1. 插件目录与 `plugin.toml`

直接复制 [`plugins/plugin_template`](plugins/plugin_template) 目录开始开发，并在启动应用时通过 `--plugin-dir` 本地联调：

```powershell
$env:PYTHONPATH = "src;examples/screenpinkit_app"
.venv/Scripts/python.exe -m screenpinkit --plugin-dir path/to/your_plugins_parent_dir
```

每个插件目录必须包含 `plugin.toml`：

```toml
[plugin]
id = "com.example.my_plugin"
name = "我的插件"
version = "1.0.0"
api_version = 2
entry_module = "plugin"
entry_callable = "register"
description = "插件功能简述。"
enabled_by_default = true
```

- `id` 全局唯一（匹配 `^[A-Za-z0-9][A-Za-z0-9_.-]*$`），插件内注册的所有工具、菜单、过滤器、扩展 ID 都必须以 `<id>.` 为前缀。
- `api_version` 支持 `1` 或 `2`（使用 `ExportFilter`、`TrayAction`、`AppExtension` 时填 `2`）。

### 2. 注册入口示例（`plugin.py`）

```python
from screenpinkit.plugins import (
    AppExtensionContribution,
    ExportFilterContribution,
    PinMenuContribution,
    ToolbarActionContribution,
    TrayActionContribution,
)


def register(registrar) -> None:
    registrar.register_tray_action(
        TrayActionContribution(
            id="com.example.my_plugin.hello",
            label="打个招呼",
            triggered=lambda ctx: ctx.show_message("我的插件", f"数据目录：{ctx.data_dir}"),
        )
    )
```

### 3. 提交到市场索引（`plugin_market/index.json`）

发布版本时请先在插件仓库打上 Git 标签（例如 `v1.0.0`），然后在 `plugin_market/index.json` 的 `plugins` 数组中添加条目：

```json
{
  "id": "com.example.my_plugin",
  "name": {"zh": "我的插件", "en": "My Plugin"},
  "description": {"zh": "中文说明", "en": "English description"},
  "author": "your-name",
  "homepage": "https://github.com/owner/repo",
  "tags": ["工具"],
  "platforms": ["win32", "darwin", "linux"],
  "icon": "https://raw.githubusercontent.com/owner/repo/v1.0.0/icons/logo.svg",
  "screenshots": [],
  "version": "1.0.0",
  "api_version": 2,
  "source": {
    "repository": "https://github.com/owner/repo.git",
    "ref": "v1.0.0",
    "subdir": ""
  }
}
```

- 单仓多插件时通过 `source.subdir` 指定子目录（如 `"plugins/my_plugin"`）；单仓单插件留空字符串 `""`。
- 市场按 `source.ref` 执行浅克隆并校验目标目录中的 `plugin.toml`（`id` 必须与索引条目一致）。

---

## 许可证

MIT License。表盘图像与原版插件设计灵感源自 [InterwovenCode](https://github.com/InterwovenCode) 原作者资产。
