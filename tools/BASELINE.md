# UI / OSD 基线手册（P0）

面向两个改造目标的量化闸门：**① OSD 不再随窗口缩放变大小/位置**，**② 按钮 emoji 换矢量图标**。
所有数据都在真实 mpv（`wid` 嵌入原生窗口）+ 真实 Qt 窗口下采集，不是离屏模拟。

## 脚本

| 文件 | 作用 |
|---|---|
| `tools/ui_baseline.py` | 采集基线与截图（OSD 几何 + 控制栏 UI + 全项目 emoji 分布） |
| `tools/baseline_compare.py` | 两次基线对比，按容差判定，退出码 0/1 可直接当 CI 闸门 |

## 用法

```powershell
# 一次采集（默认按系统 DPI）
python tools\ui_baseline.py --tag p0

# 指定目标设备像素比（内部换算 QT_SCALE_FACTOR = 目标 DPR / 系统 DPR）
python tools\ui_baseline.py --dpr 1.0 --tag p0 --scenes osd

# 跑完整 DPI 矩阵（1.0 / 1.25 / 1.5 各起一个子进程）并汇总
python tools\ui_baseline.py --matrix --tag p0

# 对比两轮基线：P1 想通过就必须 PASS
python tools\baseline_compare.py --old debug\baseline\p0 --new debug\baseline\p1

# P4 判定：emoji 必须清零
python tools\baseline_compare.py --old debug\baseline\p0 --new debug\baseline\p4 --strict-emoji
```

产出在 `debug/baseline/<tag>/`（已加入 `.gitignore`）：
`dpr<X>/baseline.json`、`dpr<X>/osd_*.png`、`dpr<X>/ui_control_bar_*.png`、`summary.json`（跨 DPI 汇总）。

首次运行若缺测试素材，会用 `ffmpeg` 自动生成 `debug/baseline/assets/bg_16x9.mp4`、`bg_4x3.mp4`（暗灰底，便于按颜色分割 OSD）。

## 采集场景

- 窗口档位：681×326、1280×720、1440×810（超出屏幕可用区时自动收缩并记 `clamped`）
- 每档 × 画面比例 16:9 / 4:3，另加一档全屏；共 7 个场景 / DPI
- DPI：目标 DPR 1.0 / 1.25 / 1.5

OSD 探针（与 `play_timer` 插件默认一致）：`00:00:00 计时`，`x=100 y=56 font_size=18`，颜色 **青** `#00FFFF`；
角标探针：`TL` 红 (50,30)、`BR` 黄 (1870,1050)，font_size 40。
截图用 mpv 自己的 `screenshot-to-file includes=window`，能包含嵌入的原生视频层。

## 度量口径

| 指标 | 含义 |
|---|---|
| `ruler.text_h_px` | 青色探针文字渲染后的**像素高度**（P1 核心指标：应恒定，不随窗口变化） |
| `ruler.text_h_over_osd_h` | 文字高度 / OSD 画布高度（当前实现应恒为常量，即"线性缩放"的证据） |
| `ruler.offset_px` | 文字左上角与 1920×1080 线性映射理论位置的偏差 |
| `markers.*.drift_vs_osd_canvas` | 角标质心 vs 按整块画布映射的理论位置 |
| `markers.*.drift_vs_video_area` | 角标质心 vs 按视频有效区（扣黑边）映射的理论位置 |
| `markers.*.fully_inside` | 角标是否被画面边缘裁掉 |
| `ui.themes.*.buttons[]` | 每个按钮的文本、是否已有 QIcon、几何尺寸、字号 |
| `ui.emoji_scan` | `ui/`、`plugins_available/` 下含 emoji/符号图标的行号清单 |

## P0 实测结果（回退后 4fafb77 状态）

- **21 个场景**（3 DPI × 7 场景）全部采集成功。
- 探针文字像素高度：**4px**（681×326 @ DPR 1.0）→ **13px**（1920×1080 全屏），跨度 **9px = 3.25×**。
- 文字高度占比恒为 **0.0120–0.0125**，说明 OSD 视觉尺寸 = 窗口高度 × 常量，确认"整块 1920×1080 画布被线性缩放"是唯一机制。
- `osd-dimensions` 在 `wid` 嵌入模式下**可用**（返回 `w/h` 与黑边 `ml/mr/mt/mb`），可直接作为 P1 的视口来源；无需回退到 `video_widget` 尺寸。
- 右下角标 `BR` 在全部 21 个场景 **`fully_inside = False`**（bbox 贴到画面右/下边界），且 `drift_vs_osd_canvas` 达 (-22.2, +18.8)px —— 说明当前 `\pos` 未设 `\an`、也无边界钳制，右下锚定项会被裁。
- 控制栏：546×88 逻辑像素，9 个按钮中 **8 个**用 emoji/符号当图标（仅速度按钮是文本 `1.0x`），`QIcon` 使用数 **0**。
- 全项目 emoji/符号图标：**56 行 / 7 文件**（`main_window.py` 21、`control_bar.py` 17、`group_manager_dialog.py` 6、`playlist_view.py` 4、`play_timer/__init__.py` 4、`plugin_manager_dialog.py` 3、`system_time/__init__.py` 1）。

## P1 实测结果（OSD 分辨率无关改造后）

| 指标 | P0（改造前） | P1（改造后） |
|---|---|---|
| 探针文字 **CSS** 高度区间 | 4.0–10.4px（跨度 6.4px，3.25×） | **12.67–13.0px（跨度 0.33px，1.03×）** |
| 设备像素高度 | 4→13px（随窗口变） | 13/16/19px（只随 DPR 变，CSS 恒定） |
| 右下角标是否被裁 | 21/21 场景被裁 | **0/21 场景被裁** |
| `osd-dimensions` 视口来源 | 已可用但未被使用 | 作为 ASS 画布 `res_x/res_y`，1 ASS 单位 = 1 设备像素 |

实现要点：`core/player/osd_geometry.py`（纯几何）+ `core/player/mpv_osd_renderer.py`
（视口轮询 150ms、变化后 80ms 节流重发全部叠加层，含 `duration=0` 的持久 OSD）。
位置改为「锚点 + 偏移（CSS 像素）」，旧插件的 `x/y`（1920×1080 参考画布）自动折算成
最近锚点，`font_size` 统一按 CSS 像素解释。

## 验收阈值

| 阶段 | 判定 | 阈值 |
|---|---|---|
| P1 OSD | `baseline_compare --mode constant` PASS | 新基线跨场景 **CSS** 文字高度跨度 ≤1px；`--expect-css-height` 可选绝对值断言 |
| P1 位置 | 角标 `fully_inside` 全为 true | 21/21 |
| P3 图标 | 控制栏 `icon_buttons` == 按钮数，`emoji_buttons` == 0 | 深浅主题截图人工过目 + `emoji_scan` 对该文件清零 |
| P4 收尾 | `--strict-emoji` PASS | `emoji_scan.total_lines` == 0 |

`--mode equivalence`（默认）用于"不应改变外观"的重构：逐场景 CSS 高度变化 ≤1px、标记漂移 ≤2px。
P1 属语义变更（字号改为 CSS 像素、位置改为锚点），因此用 `--mode constant` 判定：

```powershell
python tools\baseline_compare.py --old debug\baseline\p0 --new debug\baseline\p1 --mode constant
```

P0 基线在 `--mode constant` 下会因跨度 6.4px ≫ 1px 判 FAIL（退出码 1），这正是改造前的证据。

## 单元测试

```powershell
python -m pytest tests -q        # 42 passed，纯几何/图标/配置，不加载 Qt/libmpv
```

`tests/test_osd_geometry.py` 覆盖锚点→`\an`、偏移→`\pos` 钳制、旧坐标折算、
CSS×DPR 字号换算、"字号与视口无关"契约。渲染器与真实 mpv 的联调由上面的基线对比覆盖
（本机 pytest 进程内加载 PyQt6 会触发 Qt DLL 错误，与本项目代码无关，故几何逻辑已拆到无依赖模块）。

## 已知限制

- 屏幕逻辑尺寸 1536×816（物理 1920×1080 @ DPR 1.25），高档位窗口会被收缩，实际尺寸与 `clamped` 标记都写在 `baseline.json`，对比按场景 id 对齐不受影响。
- 窗口 resize 后 VO 会短暂失效（`osd-dimensions.w == 0`），脚本对每场景重新 `loadfile` 并做 5 次重试；若某场景仍失败会写 `skipped`，对比时跳过。
- 度量依赖 mpv 截图（物理像素），与 Qt 逻辑像素的换算关系记录在 `device_pixel_ratio` / `screen_logical` / `screen_physical`。

## P2 实测结果（插件/设置页迁移 + 字号缩放开关）

设置页新增 **字号缩放**：`固定像素`（默认）与 `随窗口缩放`（+ 参考高度）。渲染层对应
`osd.style.font_scale_mode` / `osd.style.font_scale_reference_height`，插件位置迁到
「锚点 + 偏移(px) + font_size_px」。

基线脚本相应支持 `--osd-font-scale fixed|window`（window 的结果落在
`debug/baseline/<tag>/dpr1.25-winfont/`）：

```powershell
# 固定字号（默认）：与 P1 完全一致
python tools\ui_baseline.py --matrix --tag p2
python tools\baseline_compare.py --old debug\baseline\p1 --new debug\baseline\p2
# => PASS，21/21 场景 CSS 高度与标记位置零变化

# 随窗口缩放：复现改造前的行为
python tools\ui_baseline.py --dpr 1.25 --tag p2win --scenes osd --osd-font-scale window
python tools\baseline_compare.py --old debug\baseline\p2win --new debug\baseline\p2win --mode constant
# => FAIL（跨场景 CSS 高度跨度 8.80px），正是"随窗口缩放"应有的表现
```

| 模式 | 探针字体 18px 的实测 CSS 高度（681×326 / 1280×720 / 全屏） |
|---|---|
| `fixed`（默认） | 13.0 / 13.0 / 13.0（跨度 0.33px，跨 DPI 也恒定） |
| `window` | 4.0 / 11.2 / 12.8（跨度 8.80px，随窗口高度线性缩放） |

## P3 实测结果（emoji → 内联 SVG 图标）

实现：`ui/styles/icons.py`（24×24 内联 SVG → `QSvgRenderer` 渲染 `QPixmap`，按主题色着色，
`lru_cache` 缓存）+ `ui/styles/theme.py` 的 `Palette`。控制栏 8 个按钮、组管理器
「重命名/设置颜色/上移/下移」、播放列表「上移/下移」全部改为图标；搜索框去掉 🔍 前缀。

自动化采集项（`--scenes ui`）：

| 指标 | P2 | P3 |
|---|---|---|
| 控制栏 emoji 按钮数 | 8 | **0** |
| 控制栏图标按钮数 | 0 | **8** |
| 图标实际绘制数（裁剪区颜色数 ≥10） | — | **8** |
| 控制栏尺寸 | 546×88 | **546×88**（布局未变） |
| 全项目 emoji/符号残留 | 56 行 / 7 文件 | **28 行 / 4 文件** |

3 档 DPR（1.0/1.25/1.5）× 深浅两主题结果一致。剩余 28 行属 P4 范围：
`main_window.py` 的 OSD 文案（20 行）、`plugin_manager_dialog.py` 的状态符号（●◐○，3 行）、
`play_timer`/`system_time` 的 OSD 文案（5 行）。

单测：`python -m pytest tests -q` → **34 passed**（新增 `tests/test_icons.py` 8 条：
SVG 合法性/无位图引用/颜色占位符/别名回退/调色板/三个文件已无 emoji）。

## P4 实测结果（UI emoji 清零，OSD 文案按需求保留）

口径调整：扫描只判定 **Qt 控件文本**（`setText` / `setPlaceholderText` / `setToolTip` /
`QPushButton(...)` / `QListWidgetItem(...)` 等调用里的 emoji），mpv OSD 文案
（`show_osd(...)` 里的 🔇 ⏩ 🔂 🔄 👥 🔀 🔖 ⏸ 等）**按需求保留**，不计入 UI 残留。

| 指标 | P3 | P4 |
|---|---|---|
| UI 控件文本 emoji 行数（判据） | 1（`⚠️ 错误` 状态栏） | **0** |
| 控制栏 emoji / 图标 / 绘制 | 0 / 8 / 8 | **0 / 8 / 8** |
| 插件管理器状态前缀 | `● ◐ ○` 文本 | **圆点图标**（绿实心 / 橙空心 / 灰空心） |
| 全量 emoji 行（含 OSD 文案，仅供参考） | 28 | **25** |

判定命令（只看 UI）：

```powershell
python tools\ui_baseline.py --matrix --tag p4 --scenes ui
python tools\baseline_compare.py --old debug\baseline\p3 --new debug\baseline\p4 --strict-emoji
# => PASS（ui_emoji_total 28 → 0）
```

单测：`python -m pytest tests -q` → **42 passed**（`tests/test_icons.py` 11 条，
含"UI 控件文本 emoji 必须为 0"与"OSD 文案 emoji 必须保留"两条互斥断言）。

## 阶段 A 实测结果（设置页布局修复）

设置页的挤压问题单独由离屏脚本判定，不依赖 mpv，也不需要真实桌面：

```powershell
python tools\settings_layout_check.py                 # 720x660 + 640x520 各查一遍
python tools\settings_layout_check.py --size 640,520  # 只查指定尺寸
# => PASS（0 个控件被压扁；OSD 页滚动范围 152）
```

判据：

- 挤压：`QComboBox / QSpinBox / QLineEdit / QPushButton` 高度 ≥ 24px、
  `QCheckBox` ≥ 18px、`QTableWidget` ≥ 120px（同时不小于各自的 `minimumSizeHint()`）
- 滚动：内容最小高度超出视口时，垂直滚动条范围必须 > 0
- 语义：色值标签非空；选「全局默认」时「独立设置」整组禁用；「继承全局」勾选/取消能正确置灰
- 产物：`debug/baseline/settings/<宽>x<高>/tab<N>_<名称>.png` + `dialog.png`

| 指标（640×520） | 修复前 | 修复后 |
|---|---|---|
| 被压扁的输入控件 | 7 行表单整页塌陷 | **0**（OSD 页 27 个控件全部达标） |
| OSD 页 内容高 / 视口高 / 滚动范围 | 598 / 446 / 0（控件被压） | 598 / 446 / **152** |
| 其余 4 个标签页 | 内容 < 视口，无滚动条 | 不变（355 / 319 / 252 / 252 高） |

控制栏基线（`--scenes ui`）在阶段 A 无变化：`546x88`、emoji 0、图标 8/8 绘制，
`baseline_compare --old p4 --new p5 --strict-emoji` → PASS。

## 阶段 B 实测结果（设置页 OSD 模拟预览）

预览不依赖 mpv：`tools/settings_layout_check.py` 顺带把它纳入判定（同一份脚本、同一条命令）。

```powershell
python tools\settings_layout_check.py
# => PASS（挤压 0；OSD 页滚动范围 550；预览 5 项语义断言全过）
```

判据与实测：

| 判据 | 实测 |
|---|---|
| 画布 16:9（误差 < 2%） | 626×352 @ 760×760 窗口（缩放系数 0.489） |
| 左上 100,56 → 文字框贴左上、落在画面内 | 相对 x=0.08，`inside=True` |
| 右下 50,30 → 右边缘贴近画面右侧 | 右侧留白 0.04 |
| 字号 18 → 36 px 等比放大 | 预览 9 → 18 px |
| `随窗口缩放`（模拟画布 720 / 参考 1080） | 预览 9 → 6 px（0.667×，与 `font_scale_for` 一致） |
| 切换 OSD → 示例文案跟随 `preview_text` | `⏱ 00:12:34` / `🕒 14:30:22` / `片段 2/5 · …` |

像素级复核（`pv.grab()` + Pillow，确认不是"只算对坐标但没画出来"）：

```
system_time 文字框 (75, 18, 166, 28) 尺寸=(91, 10) 近白像素=160/910
```

产物：`debug/baseline/settings/<宽>x<高>/preview.png`（预览控件）、`dialog_osd.png`（整页）。

## 阶段 C 实测结果（OSD 样式实时刷新）

同样不需要 mpv：`tools/osd_style_event_check.py` 用桩 API 加载三个 OSD 插件，
事件走真实 `EventBus`，渲染器用假 player 记录 `osd_overlay` 命令。

```powershell
python tools\osd_style_event_check.py
# => PASS（渲染层 update_style/repaint_all 正常；3/3 插件订阅并即时刷新）
```

| 判据 | 实测 |
|---|---|
| `update_style` 是否真改 ASS 数据 | 新颜色写成 `&H000000FF`、`bold=False` 写成 `\b0` |
| `repaint_all()` | 1 个叠加层 → 新增 1 条 `osd_overlay` 命令 |
| 三个插件是否订阅 `OSD_STYLE_CHANGED` | 3/3（并 `register_event` 登记，unload 会退订） |
| 事件后是否**同步**刷新（不等定时器） | 3/3 在同一次 `emit()` 内各调用刷新方法 1 次 |
| 新颜色/粗体是否下发 | `system_time`、`play_timer` 的 `update_ass_osd` 收到 `color=#FF0000`、`bold=False` |
| `EventType` 总数 | 24 → 25 |

说明：`segment_player` 的 OSD 只在有片段时显示，因此判定它"被事件唤醒并调用 `_update_osd()`"，
样式下发的端到端检查由另外两个插件覆盖。

## 修复：设置页保存报 `NoneType is not TOML serializable`

现象：改 OSD 设置点「保存/应用」，日志报 4 条
`[ERROR] vpp.config: Config save error: Object of type 'NoneType' is not TOML serializable`，
**本次改动全部丢失**（一次保存 2 次写盘 × 点两次 = 4 条）。

根因：`ConfigManager.set(key, None)` 把 `None` 真的写进配置树。TOML 没有 null，
`tomli_w.dump()` 直接抛错，`save()` 的 `except` 吞掉后整份配置一个字节都没写。
触发点是 `_save_osd_settings()` 清旧字段（`x` / `y` / `font_size`）和「重置默认值」。

修复：

| 位置 | 改动 |
|---|---|
| `ConfigManager.set()` | `None` = 恢复默认：DEFAULTS 有该键就写回默认值，没有就删键（并清理被删空的 section） |
| `ConfigManager.save()` | 兜底 `_strip_none()`：即便有脏值，也只丢这些键并记 warning，不再放弃整份配置 |
| `_is_serializable()` | 容器里的 `None`（如 `[1, None]`）在 `set()` 阶段就拒绝 |

验证：

```powershell
python -m pytest tests -q                     # 42 passed（新增 tests/test_config_manager_none.py 5 条）
python tools\settings_layout_check.py         # 新增「保存」检查：临时配置 + 断言无错误日志、无 null
# 禁用 _strip_none 复现旧行为 -> ERROR Config save error: Object of type 'NoneType' ...
```

探针产物 `debug/baseline/settings/config_probe.toml` 里 play_timer 只剩
`anchor / offset_x / offset_y`，旧字段 `x` / `y` / `font_size` 已被正确清除。

## 阶段 D 实测结果（锚点九宫格）

`tools/settings_layout_check.py` 的 OSD 语义段顺带校验九宫格：

| 判据 | 实测 |
|---|---|
| 按钮数 / 文案顺序 | 9 个：左上 上中 右上 / 左中 居中 右中 / 左下 下中 右下 |
| 互斥单选 | 切到「右下」后仅该键 checked |
| 切换生效 | `set_anchor("bottom-right")` → 预览锚点同步（文字贴右下，留白 0.04） |
| 继承联动 | 取消「继承全局」→ 可用；勾选 → 置灰 |
| 尺寸 | 单键 80×28，整块 248×92；OSD 页内容高 891（可滚动 616），无控件被压扁 |

## 修复验证：滚轮守卫 + 插件启用状态

两个都是从实际使用里发现的问题，验收脚本同步补了断言。

### 滚轮守卫（`ui/widgets/no_wheel.py`）

`tools/settings_layout_check.py` 往控件里派发真实 `QWheelEvent`：

| 判据 | 实测 |
|---|---|
| 字号 spin / 缩放 combo / 字体 combo，**以及它们的内部 QLineEdit** | 值全部**不变**（真实 Windows 平台同样验证） |
| 同一次滚轮是否滚动了页面 | 垂直滚动条 0 → 60 |
| 控件获得焦点后 | 普通滚轮**仍然不改值**（策略确定，不看焦点） |
| `Ctrl + 滚轮` | 字号 16 → 6，改值通道保留 |
| 守卫是否装上 | 滚动区有 `_wheel_guard` |

实现要点：事件过滤器装在滚动区**全部子控件**上（真实滚轮事件的目标常是 `QSpinBox` /
可编辑 `QComboBox` 内部的 `QLineEdit`，只守本体会漏），命中「祖先里有 `QComboBox` /
`QAbstractSpinBox` / `QSlider`」就 `return True` 吞掉原事件，并把复制的 `QWheelEvent`
转给滚动区 **viewport**（实测转给 `QAbstractScrollArea` 本身不会滚动）。
策略是确定性的：**不看焦点**，普通滚轮永远只滚页面；`Ctrl+滚轮` 才放行去改值。

### 插件启用状态

| 判据 | 实测 |
|---|---|
| opt-out 默认启用 | 只把 `system_time` 写 `false` → 重启加载 6/7 个插件，`system_time` 不在其中 |
| 未加载插件的「启用」按钮 | 可用；点击后先 `load_plugin` 再 `enable`，落盘 `plugins.enabled.system_time = true` |
| 连点启用 → 禁用 | 两次作用在同一插件（刷新列表按名字保持选中，不再跳回第 0 行） |
| 写盘失败 | `save()` 返回 `False` → 弹窗提示（`test_save_returns_false_when_unwritable` 覆盖） |

单测：`python -m pytest tests -q` → **49 passed**（新增 `tests/test_plugin_enable_policy.py` 5 条）。

## 播放列表拖拽交互实测

```powershell
python tools\playlist_drag_check.py     # offscreen 与真实 Windows 平台各跑一遍都 PASS
```

关键修正：`QListWidget` 默认 `ScrollPerItem`（滚动条单位是「行」），
`bar.setValue(+12)` 实际是 12 行 = 384px，自动滚动被放大 32 倍 —— 改成 `ScrollPerPixel` 后曲线才生效。

| 判据 | 实测 |
|---|---|
| 滚动单位 | `ScrollPerPixel`；60 行列表 `bar.max=1502`（像素；改前 47「行」） |
| 自动滚动（期间不发鼠标事件） | 贴边 4px：5px/帧（上限 6），内容位移 = 5px，≈300 px/s；连续 10 帧全为 5 |
| 每帧上限 | 内容位移 ≤ `_MAX_STEP_PX`(6)（拖拽中切 `NoSelection`，避免 scrollTo 造成 15/17px 跳变） |
| 移回中部 | 立即停滚、边缘提示消失 |
| 虚影 | 位图 324×32、内容灰度跨度 160（不是空白块），绘制在光标处（抬高 6px、内缩 3px） |
| 实时让位 | 拖拽中顺序已变（`from=1` → 落点行 10）；松手 `rows_moved(1,4)` |
| Esc 取消 | 顺序还原、不发信号 |
| 过滤时禁用 | `set_drag_enabled(False)` 后不进入拖拽态 |
| 视觉像素复核 | accent：提示条 y1–22 / 空位虚线（左侧 54px、底边 541px）/ 虚影顶边 200px |
| 单测 | `python -m pytest tests -q` → **55 passed** |

速度曲线（`ui/widgets/drag_scroll.py`，边缘带 48px、单帧上限 6px、16ms 一帧，单位=像素）：

| 距边缘 | 单帧 | 折算 |
|---|---|---|
| 0px（贴边） | 6px | ≈375 px/s |
| 24px | 2px | ≈125 px/s |
| 44px（带内边界） | 1px | ≈60 px/s |
