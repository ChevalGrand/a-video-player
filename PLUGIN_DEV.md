# 插件开发文档

## 目录

1. [插件结构](#插件结构)
2. [plugin.toml 格式](#plugintoml-格式)
3. [PluginBase 生命周期](#pluginbase-生命周期)
4. [PlayerAPI 参考](#playerapi-参考)
5. [OSD 类插件开发（重要）](#osd-类插件开发)
6. [完整示例](#完整示例)

---

## 插件结构

每个插件是一个独立目录，最低要求包含两个文件：

```
my_plugin/
├── plugin.toml       # 元数据
└── __init__.py       # 代码（必须导出 Plugin 类）
```

### 放置位置

| 位置 | 说明 |
|------|------|
| `plugins_available/` | 内置插件目录 |
| `data/plugins/` | 用户安装的第三方插件 |

---

## plugin.toml 格式

```toml
name = "my_plugin"
version = "1.0.0"
author = "Your Name"
description = "描述信息"
website = "https://example.com"
min_player_version = "1.0.0"
dependencies = []

# OSD 类插件专属字段（见下文）
[osd_overlay]
x = 100
y = 30
font_size = 18
text_color = "#FFFFFF"
bold = true
```

| 字段 | 类型 | 必填 | 说明 |
|------|------|:---:|------|
| `name` | str | 是 | 唯一标识，与目录名一致 |
| `version` | str | 是 | 语义化版本号 |
| `author` | str | 否 | 作者 |
| `description` | str | 否 | 功能描述 |
| `dependencies` | list | 否 | 依赖的插件名列表 |
| `[osd_overlay]` | section | 否 | OSD 覆盖层默认配置（仅 OSD 类插件需要） |

---

## PluginBase 生命周期

所有插件必须继承 `PluginBase`（ABC 抽象类）：

```python
from plugins.plugin_base import PluginBase, PluginInfo
from plugins.plugin_api import PlayerAPI


class Plugin(PluginBase):

    @property
    def info(self) -> PluginInfo:
        return PluginInfo(
            name="my_plugin",
            version="1.0.0",
            author="Your Name",
            description="描述",
        )

    def on_load(self, api: PlayerAPI) -> bool:
        """插件加载时调用，返回 True 表示加载成功"""
        self._api = api
        # 初始化逻辑
        return True

    def on_unload(self):
        """插件卸载时调用，清理资源"""
        pass

    def on_enable(self):
        """插件启用时调用（可选）"""
        pass

    def on_disable(self):
        """插件禁用时调用（可选）"""
        pass
```

### 生命周期顺序

```
用户启用插件
  → PluginManager.load_plugin(name)
    → plugin.on_load(api)           # 初始化资源、注册事件
    → plugin 进入已加载状态

用户禁用插件
  → plugin.on_disable()             # 暂停功能但保留资源

用户卸载插件
  → plugin.on_unload()              # 完全清理
  → plugin 从管理器中移除
```

---

## PlayerAPI 参考

`PlayerAPI` 通过 `self._api` 访问，提供以下能力的抽象接口：

### 播放控制

```python
api.play()                          # 播放
api.pause()                         # 暂停
api.stop()                          # 停止
api.seek(position_ms)               # 跳转到指定毫秒位置
api.seek_relative(offset_ms)        # 相对跳转
api.toggle_play_pause()             # 切换播放/暂停
```

### 媒体信息

```python
api.get_position() -> int           # 当前播放位置 (ms)
api.get_duration() -> int           # 总时长 (ms)
api.get_state() -> PlaybackState    # 播放状态
api.get_media_info() -> MediaInfo   # 媒体信息
```

### 音轨 / 字幕

```python
api.get_audio_tracks() -> list      # 音频轨道列表
api.get_subtitle_tracks() -> list   # 字幕轨道列表
api.set_audio_track(track_id)       # 切换音轨
api.set_subtitle_track(track_id)    # 切换字幕
```

### 视频滤镜

```python
api.set_brightness(val)             # 亮度 (-100 ~ 100, 0=默认)
api.set_contrast(val)               # 对比度 (-100 ~ 100)
api.set_saturation(val)             # 饱和度 (-100 ~ 100)
api.set_hue(val)                    # 色相 (-100 ~ 100)
```

### 事件订阅

```python
api.subscribe(EventType.KEY_PRESSED, self._on_key)
api.subscribe(EventType.STATE_CHANGED, self._on_state)
api.subscribe(EventType.MEDIA_OPENED, self._on_media_opened)
api.subscribe(EventType.POSITION_CHANGED, self._on_position)
api.subscribe(EventType.MEDIA_ENDED, self._on_media_ended)
```

### OSD 显示

```python
# 原生 OSD（简单，但样式受限）
api.show_osd(text, duration=2000, level=0)

# ASS OSD（完全自定义，支持定位、字体、颜色）
overlay_id = api.show_ass_osd(
    text="Hello", x=100, y=30,
    font_size=18, color="#FFFFFF",
    bold=True, duration=0   # duration=0 表示永久
)
api.update_ass_osd(overlay_id, "Updated text")  # 更新文本
api.remove_ass_osd(overlay_id)                   # 移除
```

### 配置访问

```python
api.get_config("key.path", default)      # 读取配置
api.set_config("key.path", value)        # 写入配置
api.save_plugin_config("my_name", {...}) # 保存插件专属配置
api.get_plugin_config("my_name") -> dict # 读取插件专属配置
```

### OSD 覆盖层 API（仅 OSD 类插件）

```python
# 注册 OSD 覆盖层（自动出现在设置对话框中）
api.register_osd_overlay("my_plugin", {
    "x": 100, "y": 30,
    "font_size": 18,
    "text_color": "#FFFFFF",
})

# 读取配置（优先级: plugin 专属 > 全局 osd.style > default）
api.get_osd_overlay_config("my_plugin", "x", default=100)
api.get_osd_overlay_config("my_plugin", "font_size", default=18)
api.get_osd_overlay_config("my_plugin", "text_color", default="#FFFFFF")
api.get_osd_overlay_config("my_plugin", "bold", default=True)
```

---

## OSD 类插件开发

OSD 类插件是指**在视频画面上持久显示信息**的插件（如系统时间、播放计时器、歌词等），使用 ASS 叠加层渲染。

### 关键概念

| 概念 | 说明 |
|------|------|
| `register_osd_overlay(name, defaults)` | 在 `on_load` 中调用，注册到设置对话框 |
| `show_ass_osd(...)` | 显示 ASS 叠加层，返回 overlay_id |
| `update_ass_osd(id, text)` | 更新已有的叠加层文本（无需重建） |
| `remove_ass_osd(id)` | 移除叠加层 |
| `get_osd_overlay_config(name, key, default)` | 读取配置，自动处理继承 |

### 配置优先级

```
plugins.config.osd.<plugin_name>.<key>     ← 最高优先级（用户独立设置）
     ↓ 未设置时
osd.style.<key>                            ← 全局默认（设置→OSD→全局默认）
     ↓ 未设置时
default 参数值                              ← 代码内 fallback
```

### 用户可自定义的属性

所有 OSD 插件自动支持以下属性的全局 + 独立自定义：

| 属性 | config key | 类型 | 说明 |
|------|-----------|------|------|
| 位置 X | `x` | int | 像素坐标（1920 参考分辨率） |
| 位置 Y | `y` | int | 像素坐标（1080 参考分辨率） |
| 字体 | `font_family` | str | 仅全局，overlay 统一使用 |
| 字号 | `font_size` | int | 6 ~ 200 |
| 文字颜色 | `text_color` | str | `#FFFFFF` 或 `white` |
| 背景颜色 | `background_color` | str | `rgba(0, 0, 0, 150)` 格式 |
| 粗体 | `bold` | bool | `true` / `false` |

### OSD 插件模板

```python
"""我的 OSD 插件"""

from PyQt6.QtCore import QTimer
from plugins.plugin_base import PluginBase, PluginInfo
from plugins.plugin_api import PlayerAPI


class Plugin(PluginBase):

    @property
    def info(self) -> PluginInfo:
        return PluginInfo(
            name="my_osd_plugin",
            version="1.0.0",
            author="Your Name",
            description="自定义 OSD 信息显示",
        )

    def on_load(self, api: PlayerAPI) -> bool:
        self._api = api
        self._enabled = True
        self._overlay_id = None

        # ★ 注册 OSD 覆盖层（必须！自动出现在设置中）
        self._api.register_osd_overlay("my_osd_plugin", {
            "x": 100, "y": 30,
            "font_size": 18,
            "text_color": "#FFFFFF",
            "bold": True,
        })

        # 定时更新
        self._timer = QTimer()
        self._timer.timeout.connect(self._update)
        self._timer.start(1000)

        return True

    def on_unload(self):
        self._enabled = False
        if hasattr(self, '_timer'):
            self._timer.stop()
        if self._overlay_id is not None:
            self._api.remove_ass_osd(self._overlay_id)

    def on_disable(self):
        self._enabled = False
        self._timer.stop()
        if self._overlay_id is not None:
            self._api.remove_ass_osd(self._overlay_id)
            self._overlay_id = None

    def on_enable(self):
        self._enabled = True
        self._timer.start()
        self._update()

    def _update(self):
        if not self._enabled:
            return

        text = "🕒 01:23:45"

        # ★ 读取配置（自动处理继承优先级）
        x = self._api.get_osd_overlay_config("my_osd_plugin", "x", 100)
        y = self._api.get_osd_overlay_config("my_osd_plugin", "y", 30)
        font_size = self._api.get_osd_overlay_config("my_osd_plugin", "font_size", 18)
        color = self._api.get_osd_overlay_config("my_osd_plugin", "text_color", "#FFFFFF")
        bold = self._api.get_osd_overlay_config("my_osd_plugin", "bold", True)

        if self._overlay_id is not None:
            self._api.update_ass_osd(self._overlay_id, text)
        else:
            self._overlay_id = self._api.show_ass_osd(
                text=text,
                x=x, y=y,
                font_size=font_size,
                color=color,
                bold=bold,
                duration=0,  # 永久显示
            )
```

### plugin.toml 配套

```toml
name = "my_osd_plugin"
version = "1.0.0"
author = "Your Name"
description = "自定义 OSD 信息显示"

[osd_overlay]
x = 100
y = 30
font_size = 18
text_color = "#FFFFFF"
bold = true
```

`[osd_overlay]` 段的字段与 `register_osd_overlay()` 的 defaults 参数一致，但 **plugin.toml 是持久化声明的权威来源**（即使用户 reset 后插件未加载，设置对话框也从中读取）。

---

## 完整示例

### 简单事件订阅插件

```python
"""播放状态通知插件"""

from plugins.plugin_base import PluginBase, PluginInfo
from plugins.plugin_api import PlayerAPI
from eventbus import EventType


class Plugin(PluginBase):

    @property
    def info(self) -> PluginInfo:
        return PluginInfo(
            name="state_notifier",
            version="1.0.0",
            description="播放状态变化时通知",
        )

    def on_load(self, api: PlayerAPI) -> bool:
        self._api = api
        self._api.subscribe(EventType.STATE_CHANGED, self._on_state)
        return True

    def on_unload(self):
        self._api.unsubscribe(EventType.STATE_CHANGED, self._on_state)

    def _on_state(self, event):
        state = event.data["state"]
        self._api.show_notification(f"状态: {state.name}", 2000)
```

### event_type.py 可用事件类型

```python
STATE_CHANGED       # 播放状态变化
POSITION_CHANGED    # 播放位置更新（约 30fps）
DURATION_CHANGED    # 时长已知
MEDIA_OPENING       # 正在打开文件
MEDIA_OPENED        # 文件已打开
MEDIA_ENDED         # 播放结束
MEDIA_ERROR         # 媒体错误
KEY_PRESSED         # 按键事件
VOLUME_CHANGED      # 音量变化
SPEED_CHANGED       # 速度变化
```

---

## 注意事项

1. **on_load 必须返回 True** — 否则插件被视为加载失败
2. **on_unload 中清理所有资源** — 包括定时器、事件订阅、OSD 叠加层
3. **OSD 叠加层永久显示用 duration=0** — 避免被自动清理
4. **配置优先用 get_osd_overlay_config()** — 自动处理三层继承，无需手动判断
5. **第三方 OSD 插件只需 plugin.toml 中声明 [osd_overlay]** — 无需额外代码即可出现在设置中
