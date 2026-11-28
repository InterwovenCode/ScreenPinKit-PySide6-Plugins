# ScreenPinKit-PySide6-Plugins

Official plugin market catalog (`schema: 2`) and first-party **Plugin API v2** plugins for
[ScreenPinKit-PySide6](https://gitee.com/yaoxuanzhi/ScreenPinKit-PySide6).

> Isolated from the legacy PyQt5 plugin repositories (`ScreenPinKit-Plugin-Examples`,
> `ScreenPinKit_Extensions`, etc.). Every plugin here ships a `plugin.toml` manifest and
> runs on PySide6 >= 6.8 without `qfluentwidgets` or `pynput`.

## Official Plugins (`v1.0.0`)

| ID | Directory | Contributions |
| --- | --- | --- |
| `com.interwovencode.desktop_clock` | `plugins/desktop_clock` | `AppExtension` + `TrayAction` (draggable analog clock widget) |
| `com.interwovencode.combine_watermark` | `plugins/combine_watermark` | `ExportFilter` + `TrayAction` (LSB hidden QR watermark on save/copy) |
| `com.interwovencode.qr_code_reader` | `plugins/qr_code_reader` | `PinMenu` (decode visible QR codes & LSB hidden watermarks) |
| `com.interwovencode.desktop_effect` | `plugins/desktop_effect` | `AppExtension` + `TrayAction` (click-through particle network overlay) |
| `com.interwovencode.mouse_click_effect` | `plugins/mouse_click_effect` | `AppExtension` + `TrayAction` (Windows left-click water ripple) |
| `com.interwovencode.global_hotkey_viewer` | `plugins/global_hotkey_viewer` | `TrayAction` (inspect & copy configured global hotkeys) |
| `com.interwovencode.plugin_template` | `plugins/plugin_template` | Starter template (`ToolbarAction` + `PinMenu` + `TrayAction`, disabled by default) |

## Layout

```text
plugin_market/
└── index.json                # Market catalog (schema 2)
plugins/
├── desktop_clock/
├── combine_watermark/
├── qr_code_reader/
├── desktop_effect/
├── mouse_click_effect/
├── global_hotkey_viewer/
└── plugin_template/
```
