# 插件开发文档

## 目录

1. [插件结构](#插件结构)
2. [plugin.toml 格式](#plugintoml-格式)
3. [PluginBase 生命周期](#pluginbase-生命周期)
4. [PlayerAPI 参考](#playerapi-参考)
5. [UI 扩展 API](#ui-扩展-api)
6. [OSD 类插件开发（重要）](#osd-类插件开发)
7. [完整示例](#完整示例)
8. [API 变更记录](#api-变更记录)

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

# OSD 类插件专属字段（见下文）：位置用「锚点 + 偏移（CSS 像素）」
[osd_overlay]
anchor = "top-left"
offset_x = 100
offset_y = 56
font_size_px = 18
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

### 播放列表

```python
api.get_playlist() -> list[str]         # 获取播放列表（文件路径列表）
api.get_playlist_items() -> list[dict]  # 条目快照（含 group/shortcut/is_current），按组编排用这个
api.add_to_playlist(file_path)          # 添加到播放列表
api.remove_from_playlist(index)         # 从播放列表移除
api.play_at(index)                      # 播放指定索引的媒体

# 接管「下一集/上一集」的顺序（自定义播放控制插件就是这么做的）
api.set_playback_order_provider("next", callback)      # callback(current_index, items) -> int | None
api.set_playback_order_provider("previous", callback)
api.set_playback_order_provider("next", None)          # 撤销（务必在 on_unload 里调用）
```

---

## UI 扩展 API

### 菜单项

```python
# 添加菜单项到工具菜单
api.add_menu_item(menu_path, text, callback)

# 添加可勾选菜单项（支持复选框）
api.add_checkable_menu_item(menu_path, text, callback, checked=False)

# 添加右键菜单项
api.add_context_menu_item(menu_path, text, callback)
```

**menu_path 格式**：
- `"segment"` → 添加到工具菜单下的 segment 子菜单
- `"play"` → 添加到播放菜单
- `"play/segment"` → 添加到播放菜单下的 segment 子菜单
- `"tools/segment"` → 添加到工具菜单下的 segment 子菜单

**示例**：
```python
def on_load(self, api: PlayerAPI) -> bool:
    self._api = api
    
    # 添加到工具菜单
    self._api.add_menu_item("tools/my_plugin", "打开管理器", self._open_manager)
    
    # 添加到播放菜单
    self._api.add_menu_item("play", "仅播放片段", self._toggle_mode)
    
    # 添加可勾选菜单项
    self._api.add_checkable_menu_item("play", "仅播放片段", 
                                       self._on_mode_changed, checked=False)
    
    # 添加右键菜单项
    self._api.add_context_menu_item("我的插件", "执行操作", self._do_action)
    
    return True
```

### 工具栏按钮

```python
api.add_toolbar_button(text, icon=None, callback=None)
```

**示例**：
```python
self._api.add_toolbar_button("我的插件", None, self._open_manager)
```

### 快捷键

```python
api.add_shortcut(config_name, default_key, action, callback, display_name=None)
```

**参数说明**：
| 参数 | 类型 | 说明 |
|------|------|------|
| `config_name` | str | 配置名称（用于 config.toml 中的 shortcuts 部分） |
| `default_key` | str | 默认快捷键（如 "T", "Ctrl+Shift+M"） |
| `action` | str | 动作名称（用于 CUSTOM 事件） |
| `callback` | Callable | 快捷键触发时的回调函数 |
| `display_name` | str | 显示名称（用于设置对话框，如果为 None 则使用 action） |

**示例**：
```python
def _setup_shortcuts(self):
    """设置快捷键"""
    # 切换模式
    self._api.add_shortcut(
        config_name="my_plugin_toggle",
        default_key="Ctrl+Shift+T",
        action="toggle_mode",
        callback=self._toggle_mode,
        display_name="切换模式"  # 在设置对话框中显示
    )
    
    # 打开管理器
    self._api.add_shortcut(
        config_name="my_plugin_manager",
        default_key="Ctrl+Shift+M",
        action="open_manager",
        callback=self._open_manager,
        display_name="打开管理器"
    )
```

**快捷键自定义**：
用户可以在 `config.toml` 的 `[shortcuts]` 部分自定义快捷键：
```toml
[shortcuts]
my_plugin_toggle = "Ctrl+Shift+T"
my_plugin_manager = "Ctrl+Shift+M"
```

快捷键也会自动出现在设置对话框的"快捷键"标签页中，用户可以在那里修改。

### 设置页面

```python
api.add_settings_page(title, widget_factory)
```

**示例**：
```python
def on_load(self, api: PlayerAPI) -> bool:
    self._api = api
    self._api.add_settings_page("我的插件", self._create_settings_widget)
    return True

def _create_settings_widget(self):
    """创建设置页面控件"""
    from PyQt6.QtWidgets import QWidget, QVBoxLayout, QLabel
    
    widget = QWidget()
    layout = QVBoxLayout(widget)
    layout.addWidget(QLabel("插件设置"))
    return widget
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
| `get_osd_overlay_placement(name)` | **推荐**：一次拿到 anchor/offset/font_size_px/颜色/粗体 |
| `show_ass_osd(...)` | 显示 ASS 叠加层，返回 overlay_id（支持 `anchor` + `offset` + `font_size_px`） |
| `update_ass_osd(id, text, ...)` | 更新已有叠加层的文本，可选同步更新位置/字号 |
| `remove_ass_osd(id)` | 移除叠加层 |
| `get_osd_overlay_config(name, key, default)` | 按单个 key 读取配置（旧接口，仍可用） |

### 坐标系：锚点 + 偏移（P2 起）

位置不再用 1920×1080 参考画布的绝对坐标，而是「9 宫格锚点 + 离该边的偏移」：

* `anchor`：`top-left` / `top-center` / `top-right` / `middle-left` / `center` /
  `middle-right` / `bottom-left` / `bottom-center` / `bottom-right`
* `offset_x` / `offset_y`：**CSS 像素**，始终是"从该边指向画面内部"的距离
* `font_size_px`：**CSS 像素**；字号是否随窗口缩放由全局配置
  `osd.style.font_scale_mode`（`fixed` 恒定 / `window` 随窗口高度缩放）决定

缩放窗口时偏移与字号都不跑偏，右下/右上的 OSD 也不会被画面边缘裁掉。
旧字段 `x` / `y` / `font_size` 仍然兼容（自动折算成最近锚点 + 偏移），但新插件请直接用锚点。

### 配置优先级

```
plugins.config.osd.<plugin_name>.<key>     ← 最高优先级（用户独立设置）
     ↓ 未设置时
osd.style.<key>                            ← 全局默认（设置→OSD→全局默认）
     ↓ 未设置时
plugin.toml [osd_overlay] / defaults 参数  ← 插件自带默认
     ↓ 未设置时
代码内 fallback
```

### 用户可自定义的属性

| 属性 | config key | 类型 | 说明 |
|------|-----------|------|------|
| 锚点 | `anchor` | str | 9 宫格位置，缩放窗口不变 |
| 水平偏移 | `offset_x` | int | CSS 像素，从锚点边向内 |
| 垂直偏移 | `offset_y` | int | CSS 像素，从锚点边向内 |
| 字体 | `font_family` | str | 仅全局，overlay 统一使用 |
| 字号 | `font_size_px` | int | CSS 像素，6 ~ 200 |
| 字号缩放 | `font_scale_mode` | str | 仅全局：`fixed`（恒定）/ `window`（随窗口高度） |
| 参考高度 | `font_scale_reference_height` | int | 仅全局，`window` 模式的基准高度（默认 1080） |
| 文字颜色 | `text_color` | str | `#FFFFFF` 或 `white` |
| 背景颜色 | `background_color` | str | `rgba(0, 0, 0, 150)` 格式 |
| 粗体 | `bold` | bool | `true` / `false` |
| 预览文案 | `preview_text` | str | 仅设置页模拟预览用的示例文字，不参与真实渲染 |

> 旧字段 `x` / `y` / `font_size` 仍被识别（1920×1080 参考画布），但不建议新插件使用。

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
            "anchor": "top-left", "offset_x": 100, "offset_y": 30,
            "font_size_px": 18,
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

        # ★ 读取配置（自动处理继承优先级 + 旧 x/y 兼容）
        place = self._api.get_osd_overlay_placement("my_osd_plugin")
        offset = (place["offset_x"], place["offset_y"])

        if self._overlay_id is not None:
            self._api.update_ass_osd(self._overlay_id, text,
                                     anchor=place["anchor"], offset=offset,
                                     font_size_px=place["font_size_px"])
        else:
            self._overlay_id = self._api.show_ass_osd(
                text=text,
                anchor=place["anchor"], offset=offset,
                font_size_px=place["font_size_px"],
                color=place["color"],
                bold=place["bold"],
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
anchor = "top-left"
offset_x = 100
offset_y = 30
font_size_px = 18
text_color = "#FFFFFF"
bold = true
preview_text = "⏱ 00:12:34"
```

`[osd_overlay]` 段的字段与 `register_osd_overlay()` 的 defaults 参数一致，但 **plugin.toml 是持久化声明的权威来源**（即使用户 reset 后插件未加载，设置对话框也从中读取）。

`preview_text` 只是给设置页「预览」用的示例文案（例如 `preview_text = "⏱ 00:12:34"`），不参与真实渲染；留空时设置页显示通用占位文案。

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
OSD_STYLE_CHANGED   # OSD 样式（字体/字号缩放/颜色/粗体/位置）已变化
```

---

## 注意事项

1. **on_load 必须返回 True** — 否则插件被视为加载失败
2. **on_unload 中清理所有资源** — 包括定时器、事件订阅、OSD 叠加层
3. **OSD 叠加层永久显示用 duration=0** — 避免被自动清理
4. **配置优先用 get_osd_overlay_config()** — 自动处理三层继承，无需手动判断
5. **第三方 OSD 插件只需 plugin.toml 中声明 [osd_overlay]** — 无需额外代码即可出现在设置中
6. **OSD 插件要订阅 `OSD_STYLE_CHANGED`** — 设置页保存后立刻重画，别等下一次定时刷新；刷新时把
   `color` / `bold` / `bg_color` 一起传给 `update_ass_osd()`，否则只换文字不会变色
7. **插件默认启用（opt-out）** — 用户没主动关掉的插件都会被加载（见 `plugins/enable_policy.py`），
   不要假设"必须先被启用"；需要"默认关闭"的场景请自己做开关并写进 `plugin.toml` 说明

---

## API 变更记录
### 2026-11-30 播放顺序钩子（自定义播放控制 M1）

| 新增 / 变更 | 说明 |
|------|------|
| `get_playlist_items()` | 播放列表条目快照：`index` / `path` / `title` / `group` / `shortcut` / `duration` / `is_current`（书签是拷贝，插件改它不会污染列表） |
| `set_playback_order_provider(direction, callback)` | 接管「下一集/上一集」的顺序。`direction` = `"next"` / `"previous"`；`callback(current_index, items) -> int \| None`，返回 `None` / 越界 / 抛异常一律回落内置循环与随机。传 `None` 撤销该方向 |
| `PlaylistManager.set_playback_order_provider()` 等 | 核心实现；手动「下一集/上一集」与自动续播都走 `get_next_index()`，所以口径一致 |
| 约定 | 插件必须在 `on_unload()` 里撤销 provider，否则卸载后钩子悬空（会继续被调用） |

### 阶段 C：OSD 样式实时刷新（`OSD_STYLE_CHANGED`）

| 新增 / 变更 | 说明 |
|------|------|
| `EventType.OSD_STYLE_CHANGED` | 设置页保存后广播；持久 OSD 插件应订阅它并立即重画 |
| `update_ass_osd(..., color=, bg_color=, bold=)` | 更新文本时一并同步颜色/背景/粗体（不传则保持不变） |
| `MPVOSDRenderer.update_style()` / `repaint_all()` | 渲染层按新样式重发单个叠加层 / 全部叠加层 |

### 2026-06-08 新增 UI 扩展 API

#### 新增方法

| 方法 | 说明 | 版本 |
|------|------|------|
| `add_menu_item` | 添加菜单项到工具菜单或播放菜单 | 1.0.0 |
| `add_checkable_menu_item` | 添加可勾选菜单项（支持复选框） | 1.0.0 |
| `add_context_menu_item` | 添加右键菜单项 | 1.0.0 |
| `add_toolbar_button` | 添加工具栏按钮 | 1.0.0 |
| `add_shortcut` | 添加快捷键（支持自定义） | 1.0.0 |
| `add_settings_page` | 添加设置页面 | 1.0.0 |

#### 快捷键系统

- 插件可以通过 `add_shortcut` 方法注册快捷键
- 快捷键会自动出现在设置对话框的"快捷键"标签页中
- 用户可以在 `config.toml` 的 `[shortcuts]` 部分自定义快捷键
- 快捷键支持组合键（如 `Ctrl+Shift+T`）

#### 菜单路径

- `"play"` → 添加到播放菜单
- `"tools"` → 添加到工具菜单
- `"tools/segment"` → 添加到工具菜单下的 segment 子菜单

---

## 附录：segment_player 插件示例

`segment_player` 插件是一个完整的插件示例，展示了：

1. **UI 扩展**：菜单项、右键菜单、工具栏按钮、快捷键
2. **事件订阅**：POSITION_CHANGED、MEDIA_OPENED、MEDIA_ENDED 等
3. **数据持久化**：使用 JSON 文件存储片段数据
4. **OSD 显示**：显示当前片段信息
5. **播放控制**：自动跳转、循环播放等

### 文件结构

```
plugins_available/segment_player/
├── __init__.py          # 插件主代码
├── plugin.toml          # 插件元数据
├── data_models.py       # 数据模型
├── segment_manager.py   # 片段管理器
├── segment_dialog.py    # 片段管理对话框
└── README.md            # 使用说明
```

### 快捷键示例

```python
def _setup_shortcuts(self):
    """设置快捷键"""
    self._api.add_shortcut("segment_toggle", "T", "segment_toggle", 
                          self._toggle_segment_mode, "切换片段播放模式")
    self._api.add_shortcut("segment_next", "]", "segment_next", 
                          self._jump_to_next, "跳转到下一个片段")
    self._api.add_shortcut("segment_prev", "[", "segment_prev", 
                          self._jump_to_previous, "跳转到上一个片段")
    self._api.add_shortcut("segment_start", "Shift+[", "segment_start", 
                          self._set_segment_start, "设置为片段起点")
    self._api.add_shortcut("segment_end", "Shift+]", "segment_end", 
                          self._set_segment_end, "设置为片段终点")
    self._api.add_shortcut("segment_manager", "Ctrl+Shift+M", "segment_manager", 
                          self._open_manager, "打开片段管理器")
```

### 菜单示例

```python
def _setup_menus(self):
    """设置菜单"""
    # 工具菜单 - 片段管理
    self._api.add_menu_item("tools/segment", "片段管理器", self._open_manager)
    self._api.add_menu_item("tools/segment", "播放模式", self._toggle_play_mode)
    
    # 播放菜单 - 仅播放片段选项
    self._segment_only_action = self._api.add_checkable_menu_item(
        "play", "仅播放片段", self._on_segment_only_mode, checked=False
    )
    self._full_video_action = self._api.add_checkable_menu_item(
        "play", "播放完整视频", self._on_full_video_mode, checked=True
    )
    
    # 右键菜单
    self._api.add_context_menu_item("片段", "设置为片段起点", self._set_segment_start)
    self._api.add_context_menu_item("片段", "设置为片段终点", self._set_segment_end)
```

---

## UI 图标约定（P3 起）

插件界面**不要用 emoji 当图标**（彩色位图字形，无法随主题着色、跨机字体回退不一致）。
主程序自带矢量图标库，直接复用即可：

```python
from PyQt6.QtCore import QSize
from core.config import get_config
from ui.styles.icons import make_icon
from ui.styles.theme import Theme, get_palette

theme_name = get_config().get("general.theme", "dark")
palette = get_palette(Theme.DARK if theme_name == "dark" else Theme.LIGHT)
btn.setIcon(make_icon("edit", palette.icon, 16, self.devicePixelRatioF()))
btn.setIconSize(QSize(16, 16))
```

可用图标见 `ui/styles/icons.icon_names()`（play / pause / stop / prev / next /
volume_* / shuffle / repeat_* / group / fullscreen_* / arrow_up / arrow_down /
search / edit / palette / dot / dot_hollow）。

> 说明：mpv OSD 文案（`show_osd` / `show_ass_osd`）里的 emoji 不在此约定内，
> 它走 ASS 字体渲染，默认保持不变。
