# ScreenPinKit-PySide6-Plugins

Plugin market catalog and official plugins for
[ScreenPinKit-PySide6](https://gitee.com/yaoxuanzhi/ScreenPinKit-PySide6).

This repository is **isolated from the original PyQt5 ScreenPinKit plugins**
(`ScreenPinKit-Plugin-Examples`, `ScreenPinKit_Extensions`, ...). Plugins listed here
must ship a `plugin.toml` manifest and target the PySide6 plugin API.

## Layout

```text
plugin_market/
└── index.json      # market catalog (schema 2) consumed by ScreenPinKit-PySide6
```

The catalog schema and the plugin API contract are defined in the main repository
(`.spec/knowledge/plugin-development.md` and the plugin market feature document).
