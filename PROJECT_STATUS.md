# Video Player Pro — 项目开发文档

> 最后更新：2026-06-07 | 版本 v1.0.0

---

## 一、项目概述

基于 PyQt6 + python-mpv 的本地视频播放器，支持完整播放功能、插件扩展系统、ASS OSD 显示、亮暗双主题。

### 技术栈

| 层 | 技术 |
|----|------|
| GUI | PyQt6 |
| 播放核心 | python-mpv (mpv) |
| 配置 | TOML |
| 插件 | 动态导入 + 事件驱动 |
| 架构 | MVC + Event-Driven |
| 打包 | Nuitka standalone |

### 快速启动

```bash
pip install -r requirements.txt
python main.py
```

---

## 二、架构概览

```
┌──────────────────────────────────────────────┐
│  main.py          应用入口                    │
├──────────────────────────────────────────────┤
│  ui/              界面层                      │
│  ├── main_window.py  主窗口 + PlayerAPI 实现   │
│  ├── widgets/        控件 (控制栏/进度条/列表)  │
│  ├── dialogs/        对话框 (设置/音轨/滤镜)    │
│  └── styles/         主题 (暗色/亮色 QSS)       │
├──────────────────────────────────────────────┤
│  core/             核心层                      │
│  ├── player/         MPV 播放器 + OSD 渲染器    │
│  ├── playlist/       播放列表模型和管理器        │
│  ├── config/         TOML 配置管理器            │
│  └── logger.py       日志系统                   │
├──────────────────────────────────────────────┤
│  eventbus/          事件总线                   │
│  ├── event_bus.py    发布/订阅 + 优先级         │
│  └── event_types.py  25 种事件类型              │
├──────────────────────────────────────────────┤
│  plugins/           插件框架                   │
│  ├── plugin_base.py  基类 + PluginInfo        │
│  ├── plugin_api.py   PlayerAPI 抽象接口        │
│  └── plugin_manager.py 发现/加载/卸载管理       │
└──────────────────────────────────────────────┘
```

### 事件驱动流程

```
用户操作 → keyPressEvent / mouseEvent
  → _on_key_pressed() 读取 config shortcuts
  → emit KEY_PRESSED 事件 (插件可拦截)
  → emit CUSTOM 事件 (插件动作)
  → if-elif 执行内置动作
  → mpv_player 执行命令
  → property_observer 发射 STATE_CHANGED / POSITION_CHANGED 等
  → UI 更新 + 插件响应
```

---

## 三、已完成功能

### Phase 1-3: 核心功能 ✅

| 模块 | 文件 |
|------|------|
| MPV 播放核心 (播放/暂停/停止/跳转/音量/速度/音轨/字幕) | `core/player/mpv_player.py` |
| 事件总线 (25种事件，优先级，取消传播) | `eventbus/` |
| 配置管理 (TOML，点号路径，深度合并) | `core/config/` |
| 播放列表 (添加/删除/移动/保存JSON/拖放排序) | `core/playlist/` |
| 插件系统 (基类/API/管理器/动态导入) | `plugins/` |
| 主窗口 (菜单栏/快捷键/事件处理/工具栏) | `ui/main_window.py` |
| 控制栏 (播放/停止/循环/随机/倍速下拉/音量) | `ui/widgets/control_bar.py` |
| 进度条 (点击跳转/拖拽预览/节流) | `ui/widgets/progress_slider.py` |
| OSD 系统 (MPV原生 + ASS叠加层) | `core/player/mpv_osd_renderer.py` |
| 视频滤镜 (亮度/对比度/饱和度/色相 -100~100) | `ui/dialogs/video_filter_dialog.py` |
| AB 循环 / 书签 | `core/bookmark_manager.py` |
| 全屏播放 (鼠标检测显示控制栏) | `ui/main_window.py` |

### Phase 4: 用户体验优化 ✅

| 功能 | 说明 |
|------|------|
| 日志系统 | `core/logger.py` → `data/player.log`，控制台仅 WARNING+ |
| 快捷键系统 | config 驱动，设置对话框可视化修改 + 按键捕获 + 冲突检测 |
| 快捷键自定义 | 设置→快捷键，点击"修改"弹出捕获对话框 |
| 亮色/暗色主题 | `theme.py` LIGHT_STYLE / DARK_STYLE，标题栏 DWM 跟随 |
| 倍速下拉菜单 | QToolButton + QMenu (0.25x~4.0x，9档)，替代循环按钮 |
| 循环模式 | 控制栏按钮 + 下拉菜单 (关闭/单曲/列表) |
| 随机播放 | 随机图标按钮，激活时用强调色着色 |
| Play Timer 手动控制 | 显示即待命，快捷键切换/重置，防抖保护 |
| 插件管理面板 | `ui/dialogs/plugin_manager_dialog.py` 完整生命周期 |
| OSD 可视化设置 | 设置→OSD，全局 + 每插件独立；**锚点 + 偏移(px)**、颜色、粗体、**字号缩放策略** |
| OSD 自注册 | `plugin.toml [osd_overlay]` 声明（anchor / offset_x / offset_y / font_size_px）→ 自动发现 |
| 播放列表排序 | 拖放重排 + 上移/下移图标按钮 + 持久化 |
| 位置恢复 | 启动恢复上次文件和播放位置 + 整个播放列表 |
| 工具栏 | QToolBar + `add_toolbar_button` API |
| OSD 管理 | `update_osd / hide_osd / clear_osd` 完整实现 |
| 标题栏主题 | Windows DWM API 暗/亮跟随 |
| 文档 | README.md + PLUGIN_DEV.md |

### Phase 5: 打包发布 ✅

| 功能 | 说明 |
|------|------|
| Nuitka 打包 | `build.bat` 一键构建 standalone exe |
| 图标支持 | `resources/app.ico` 自动嵌入 |
| 路径适配 | frozen 模式 DLL 路径自动检测 |

### Phase 6: OSD 分辨率无关 + UI 图标化 ✅

针对"OSD 随窗口缩放变形"和"按钮内嵌 emoji 不美观"两个问题，分 P0–P4 五阶段完成，
每阶段都有可复跑的机器判据（`tools/ui_baseline.py` + `tools/baseline_compare.py`）。

| 阶段 | 内容 | 关键产出 |
|------|------|----------|
| P0 | 基线采集工具 | 真实 mpv 截图 + 3 档 DPR × 7 场景，量化"探针文字 CSS 高度跨度" |
| P1 | OSD 分辨率无关 | ASS 画布改用 `osd-dimensions` 设备像素；位置改「锚点 + 偏移」；视口变化自动重发 |
| P2 | 字号缩放可配 + 插件迁移 | `osd.style.font_scale_mode`（fixed/window）；插件与设置页迁到锚点语义 |
| P3 | emoji → 矢量图标 | `ui/styles/icons.py` 内联 SVG（20 个），控制栏/对话框/播放列表统一图标 |
| P4 | UI emoji 清零 | 状态栏与插件管理器状态符号改图标；OSD 文案 emoji 按需求保留 |

| 验收指标 | 改造前 | 改造后 |
|------|------|------|
| OSD 文字 CSS 高度跨度（681×326 → 1920×1080） | 4.0–10.4px（3.25×） | **12.67–13.0px（1.03×）** |
| 右下角 OSD 被裁 | 21/21 场景 | **0/21** |
| 控制栏 emoji 按钮 / 图标按钮 | 8 / 0 | **0 / 8** |
| UI 控件文本 emoji 残留 | 4 处 | **0** |
| 单元测试 | 0 | **55 passed**（`tests/`） |

### Phase 7: 设置页布局修复（阶段 A）✅

设置对话框在 640×520 最小窗下会把表单压成一条线（7 行挤成一行、下拉框文字被裁），
原因是整页无滚动区、控件也没有高度下限。阶段 A 只改布局，不动任何配置语义。

| 改动 | 说明 |
|------|------|
| 滚动容器 | 5 个内置页 + 插件注册页全部经 `_wrap_in_scroll()` 包进 `QScrollArea`（无边框、按需滚动） |
| 最小高度 | `_apply_control_min_sizes()`：下拉/数值/输入 26px、按钮 28px、表格 200px；表单垂直间距 8px、标签右对齐、字段列拉伸 |
| OSD 页重排 | 单列；字号/偏移/参考高度带 ` px` 后缀；颜色行 = 色块按钮 + 十六进制色值标签 |
| 继承置灰 | 「继承全局」统一靠右，勾选即置灰对应控件；未选具体 OSD 时「独立设置」整组禁用（不再隐藏，避免跳版） |
| 尺寸记忆 | `ui.settings_dialog.size` / `.tab` 记住窗口尺寸与标签页，恢复时按屏幕可用区钳制 |
| 验收脚本 | `tools/settings_layout_check.py`（offscreen；720×660 与 640×520 双尺寸断言 + 逐页截图） |

| 指标 | 修复前 | 修复后 |
|------|------|------|
| 被压扁的输入控件（640×520） | 7 行表单整页塌陷 | **0**（OSD 页 27 个控件全部 ≥ 下限） |
| OSD 页内容高 / 视口高 | 598 / 446，无滚动条（控件被压） | 598 / 446，**滚动范围 152** |
| 窗口尺寸可调 | 无滚动区，放大后照样挤压 | 任意尺寸可调，且尺寸被记住 |

### Phase 8: 设置页 OSD 模拟预览（阶段 B）✅

调 OSD 样式以前要「保存 → 回播放器 → 等 OSD 重画」才能看到效果。阶段 B 在设置页里加一块
自绘模拟画面，改任何一项立刻能看见，**几何换算复用 `core.player.osd_geometry`**，
所以预览里的位置/字号与实际渲染同源，不是另画一套近似效果。

| 改动 | 说明 |
|------|------|
| 新控件 | `ui/widgets/osd_preview.py`：`OSDPreview`（`QWidget` 自绘，不依赖 libmpv / 真实视频） |
| 画布 | 模拟 1280×720 设备像素画布，按 16:9 等比缩放进控件；中等亮度底色 + 网格，深浅文字都看得清 |
| 换算 | `resolve_render_params()` + `font_scale_for()`：`font_size_css × 画面缩放 × font_scale`，`anchor_position()` 定 `\pos`，锚点方向决定文字左/右/中对齐 |
| 实时性 | 字体/字号/缩放模式/参考高度/粗体/锚点/偏移/颜色 + 5 个「继承全局」全部连到 `_update_osd_preview()` |
| 继承语义 | 用 `resolve_placement(per_plugin, plugin默认, 全局默认)` 现算，未勾选的项才覆盖；信息行区分「继承插件默认」与「继承全局」 |
| 示例文案 | 插件 `plugin.toml [osd_overlay] preview_text`（`⏱ 00:12:34` 等），留空回落到通用占位 |
| 边界 | 文字框钳在画面内（对应真实渲染的裁切）；「全局默认」没有位置语义 → 用位置控件当前值作示意并标注 |

| 验收指标（`tools/settings_layout_check.py`） | 结果 |
|------|------|
| 画布比例 | 626×352 @ 760×760 窗口，16:9 误差 < 2% |
| 左上 100,56 / 右下 50,30 | 文字框落在画面内，边缘留白 0.00–0.15 |
| 字号 18 → 36 px | 预览字号 9 → 18 px（等比） |
| `随窗口缩放`（720/1080） | 预览字号 9 → 6 px，与 `font_scale_for` 一致 |
| 切换 OSD | 示例文案跟随插件 `preview_text` |
| 像素级复核 | 文字框内 160/910 像素为近白（白色文字确实画出来了） |

### Phase 9: OSD 样式实时刷新（阶段 C）✅

阶段 B 只解决了"看得到"；保存设置后播放器里已经显示的 OSD 还要等插件下一次定时刷新（最长 1s），
而且原来 `update_ass_osd()` 只更新文字/几何，**改颜色和粗体根本不生效**。阶段 C 补上这两条。

| 改动 | 说明 |
|------|------|
| 新事件 | `EventType.OSD_STYLE_CHANGED`（第 25 个事件）：设置页保存后由主窗口广播 |
| 渲染层 | `MPVOSDRenderer.update_style(overlay_id, color/bg_color/bold)` + 公开 `repaint_all()` |
| API | `update_ass_osd(..., color=, bg_color=, bold=)`：更新文本时一并同步样式（None 保持不变） |
| 插件 | `system_time` / `play_timer` / `segment_player` 订阅事件，收到即重画；刷新时把 `color`/`bold`/`bg_color` 一起传下去 |
| 定时间隔 | 事件路径不依赖定时器：`segment_player` 额外跳过 250ms 节流 |

| 验收指标（`tools/osd_style_event_check.py`） | 结果 |
|------|------|
| 渲染层：`update_style` 写入 ASS | `&H000000FF`（红）+ `\\b0` 出现在 `osd_overlay` 数据里 |
| 渲染层：`repaint_all` | 1 个叠加层 → 重发 1 条命令 |
| 插件订阅 | 3/3 订阅 `OSD_STYLE_CHANGED` 且 `register_event` 登记进 unload 清理 |
| 事件后是否立刻刷新 | 3/3 在同一次 `emit()` 内各刷新 1 次（无定时器参与） |
| 新样式是否真的下发 | `system_time` / `play_timer` 刷新时 `color=#FF0000`、`bold=False` |
| 事件类型总数 | 24 → **25** |

### Phase 10: 锚点九宫格（阶段 D）✅

锚点原来是一个 9 项下拉框：要展开、要用滚轮或键盘挑，鼠标滚轮滑过时还会**顺手改掉锚点**。
阶段 D 换成 3×3 九宫格按钮，一眼就是"贴在哪个角/边"。

| 改动 | 说明 |
|------|------|
| 新控件 | `ui/widgets/anchor_grid.py`：`AnchorGrid`，9 个互斥 QPushButton（`setAutoExclusive`），走主题的 `QPushButton:checked` 高亮 |
| 接口 | `anchor()` / `set_anchor(value)` / `valueChanged`，刻意和原下拉框调用点对齐，替换只动了 8 处 |
| 文案 | 统一为 左上 / 上中 / 右上 / 左中 / 居中 / 右中 / 左下 / 下中 / 右下（tooltip 附英文值） |
| 联动 | `valueChanged` 接进预览刷新链；「继承全局」勾选时整块置灰（仍在 `_sync_osd_inherit_states()` 里） |

| 验收指标（`tools/settings_layout_check.py`） | 结果 |
|------|------|
| 按钮数 / 文案顺序 | 9 个，与九宫格顺序完全一致 |
| 互斥单选 | 切到「右下」后只有该键 checked |
| 切换生效 | `set_anchor("bottom-right")` → 预览锚点同步、文字贴右下（留白 0.04） |
| 继承联动 | 取消继承→可用；勾选继承→置灰 |
| 挤压 | OSD 页 35 个控件全部 ≥ 下限（九宫格按钮 80×28） |

### Phase 11: 滚轮守卫 + 插件启用状态修复 ✅

两条来自实际使用的反馈，都是"行为不符合直觉"类问题。

| 问题 | 根因 | 处理 |
|------|------|------|
| 滚动设置页时，鼠标滑过下拉框/数值框会把值改掉 | `QComboBox`/`QAbstractSpinBox`/`QSlider` 自带 `wheelEvent`，吃到滚轮就改值；且真实事件目标常是控件**内部的 QLineEdit**（QSpinBox / 可编辑 combo），只守本体会漏 | `ui/widgets/no_wheel.py`：守卫装到滚动区**全部子控件**，按"祖先里有敏感控件"判断；普通滚轮一律转给滚动区 viewport（页面照常滚），`Ctrl+滚轮` 才改值 |
| 插件启用/禁用状态下次启动就丢 | ① `save()` 遇到内存里的 `None` 整份写盘失败（上一轮已修）；② 列表刷新永远选中第 0 行，连点「启用→禁用」会作用到别的插件；③ 未加载插件的「启用」按钮是灰的，点了没反应 | ① 已有兜底；② `_refresh_list()` 按插件名保持选中；③ `_btn_enable` 只依赖 `enabled`，启用时自动先加载；④ `save()` 返回 bool，失败弹窗告知 |

附带的一致性改动：`plugins.enabled` 从 **opt-in** 改为 **opt-out**（`plugins/enable_policy.py`）。
以前全新配置下 `{}` 意味着"一个插件都不加载"，新装插件必须手动启用；现在默认加载，只有显式 `false` 才跳过。
`save()` 同时改为返回 `bool`，设置页与插件管理器在写盘失败时会弹窗提示（不再静默丢设置）。

| 验收指标 | 结果 |
|------|------|
| 滚轮：select/缩放/字体 combo + 字号 spin（含内部编辑框） | 值均**不变**，滚动条 0 → 60；有焦点也不变；Ctrl+滚轮才改值 |
| 插件 opt-out | 只把 `system_time` 写 false → 重启加载 6/7，`system_time` 不在其中 |
| 未加载插件的启用按钮 | 可用；点击后先加载再启用，落盘 `true` |
| 连点启用→禁用 | 两次都作用在同一个插件（选中不再跳回第 0 行） |
| 单测 | 49 passed（新增 `tests/test_plugin_enable_policy.py` 5 条 + `save()` 返回值 2 条） |

### Phase 12: 播放列表拖拽交互（虚影跟随 + 实时让位 + 逐像素滚动）✅

这条交互迭代了三轮，最终形态对齐常见"可排序列表"（参考 shift.gif 的观感）：

1. 第一轮"实时滑动重排"：看不出在搬哪条，而且滚动飞快；
2. 查因：`QListWidget` 默认 `ScrollPerItem`（滚动条单位是行，`bar.setValue(+12)` = 384px），
   曲线被放大 32 倍；实时换位又没有任何视觉标记；
3. 第二轮"原位 + 插入线"：滚动正常了，但缺少动态感；
4. 最终：**被拖行抓成半透明虚影跟着鼠标 + 列表实时让位（虚线空位跟着走）**。

| 改动 | 说明 |
|------|------|
| 滚动单位 | `setVerticalScrollMode(ScrollPerPixel)`；上限 `_MAX_STEP_PX` = 6px/帧（≈375 px/s） |
| 虚影 | `_capture_ghost()` 拖拽开始时把该行抓成位图；绘制时 0.88 不透明度 + 投影 + accent 细边，随鼠标移动（再抬高 6px、内缩 3px，让空位露出边角） |
| 实时让位 | 鼠标越过半行就 `takeItem`/`insertItem` 一次，其余行立刻错开 / 让回 |
| 空位 | 落点那格用列表底色盖住文字 + accent 虚线框，读作"这一格是空的" |
| 提示条 | 顶部 22px：`移动中 2 → 11 · Esc 取消` |
| 选中 | 拖拽期间切 `NoSelection`（`setCurrentItem` 会让 view 自动 scrollTo，表现为滚动忽快忽慢） |
| 取消 | Esc / 移出列表：还原成拖拽前顺序（模型未动） |

验收（`tools/playlist_drag_check.py`，offscreen 与真实 Windows 平台各跑一遍）：

| 判据 | 实测 |
|------|------|
| 滚动单位 | `ScrollPerPixel`；60 行列表 `bar.max=1502`（像素；改前 47「行」） |
| 单帧步长 | 贴边 4px：5px/帧（上限 6），内容位移 = 5px，≈300 px/s；连续 10 帧全为 5 |
| 虚影 | 位图 324×32、内容灰度跨度 160（不是空白块），绘制在光标处 |
| 实时让位 | 拖拽中顺序已变（`from=1` → 落点行 10），松手 `rows_moved(1,4)` |
| 视觉像素复核 | accent：提示条 y1–22 / 空位虚线（左侧 54px、底边 541px）/ 虚影顶边 200px |
| Esc 取消 | 顺序还原、不发信号 |
| 过滤时禁用 | 不进入拖拽态 |
| 单测 | 55 passed |

可调常量：`_EDGE_PX` / `_MAX_STEP_PX` / `_SCROLL_TICK_MS` / `_DRAG_ACCENT`；虚影抬升量在 `_paint_ghost()`。

### Phase 13: 播放列表「替换视频」✅

右键条目 → **替换视频…**：选一个新视频替换该条目的文件，**组与视频快捷键跟着条目走**
（`video_shortcuts` 里指向旧文件的映射同步改指新文件），不用先删再添加。

| 行为 | 说明 |
|------|------|
| 继承 | 组、视频快捷键（`config.video_shortcuts` 同步重映射）、行位置、当前播放标记 |
| 重置 | 标题改新文件名、时长、`audio_track` / `subtitle_track`（旧文件的轨道 id 无意义） |
| 书签 | **新旧时长相同时继承**；不同则弹窗说明「N 个书签不会继承」再让用户确认 |
| 重复 | 目标文件已在列表里 → 警告并中止（避免两条指向同一文件） |
| 正在播放的条目 | 替换后自动切到新文件，避免「列表指向 A 却在放 B」 |

时长探测走独立 libmpv 实例（`core/media_probe.py`）：`vo=null`、`ao=null`、`pause=True`
只解析容器头，不打扰正在播放的播放器。实测开销：

| 场景 | 耗时 |
|------|------|
| 探针实例创建（进程内只建一次） | ~5 ms |
| 单文件探测（首次） | 40–150 ms |
| 之后探测同一/其它文件 | 6–20 ms |

只有「旧条目确实带书签」时才探测（要比较时长才决定是否继承），普通替换零额外开销；
因此直接同步在 UI 线程做，不需要后台线程或时长缓存。

验收：`tests/test_playlist_replace.py`（8 条：模型层保留/重置、容差判定、子进程真实探测）；
另用桩对象跑过 5 个交互场景（继承 / 时长不同 / 取消 / 重复 / 选到自身）。

### Phase 14: 自定义播放控制插件（M1）✅

播放列表原生只有「无 / 单曲 / 全部 / 组内」四种循环，做不到「A 组循环 2 遍 → B 组 1 遍」
这类段间轮转。M1 落地「核心钩子 + 预设引擎 + 插件骨架」，预设手工编辑 JSON 即可生效。

**核心侧（通用，不含业务逻辑）**

| 改动 | 位置 | 说明 |
|------|------|------|
| 播放顺序钩子 | `PlaylistManager.set_playback_order_provider("next"/"previous", cb)` | `get_next_index()` / `get_previous_index()` 先问 provider；返回 `None` / 越界 / 抛异常一律回落内置逻辑 |
| 列表快照 | `PlayerAPI.get_playlist_items()` | `index/path/title/group/shortcut/duration/is_current`（书签为拷贝） |

`_on_next` / `_on_previous` / 自动续播都经过 `get_next_index()`，所以**手动下一集与自动续播
同一套顺序**；这也是没采用「插件 `cancel()` 掉 `MEDIA_ENDED` 再自己 `play_at()`」方案的原因
——那条路只能管自动续播，且会吞掉其它插件对 `MEDIA_ENDED` 的处理。

**插件侧（`plugins_available/custom_playback/`，单文件）**

| 能力 | 实现 |
|------|------|
| 预设结构 | 有序步骤：`source`（group / playlist / paths）+ `order`（as_listed / shuffle）+ `repeat`（遍数）+ `advance`（next_step / stop），预设级 `wrap`（loop_preset / stop） |
| 顺序解析 | 每次调用按**当前**列表快照重算，增删/重排/替换视频都不留坏索引；缺失组自动跳过 |
| 随机 | 以 (预设名, 步骤 id, 遍号) 为随机种子 → 同一遍顺序稳定，next/previous 对得上且无需存顺序 |
| 游标 | `{"step","pass","pos"}` 普通 dict；同一首出现在多遍时靠它区分第几遍 |
| 对齐 | 游标与当前条目不符（手动双击/换列表）→ 重新对齐；条目不在预设范围则回落内置 |
| 预设存储 | `data/custom_playback/presets.json`（原子写，首次运行写入一份**带示例的骨架**）；激活的预设名存 `plugins.config.custom_playback.active` |
| 入口 | 菜单 `播放 → 自定义播放`：预设列表（单选勾选）/ 关闭预设 / 重新加载预设文件 |

M1 未做（后续阶段）：单曲重复次数、逐条自定义顺序、上一集历史栈、预设编辑 GUI（M3）、
OSD 常显指示。

验收：`tests/test_custom_playback.py` 19 条（引擎 / 存储 / 插件行为）+
`tests/test_playlist_order_provider.py` 19 条（钩子优先级、回落、快照）；pytest 119 passed。

### 内置插件 (7个)

| 插件 | 功能 | OSD |
|------|------|:---:|
| `system_time` | 视频左上角显示系统时间 | ASS |
| `play_timer` | 手动控制播放计时器，数据持久化 | ASS |
| `playback_speed` | 菜单 + `[` `]` `\` 键速度控制 | — |
| `screenshot` | F12 截图保存 | — |
| `subtitle_loader` | 自动查找外部字幕 | — |
| `osd_test` | OSD 样式测试套件 | ASS |
| `custom_playback` | 按组编排播放顺序与循环（预设，M1） | — |

---

## 四、目录结构

```
video_player_pro/
├── main.py                     # 应用入口
├── build.bat                   # Nuitka 打包脚本
├── requirements.txt            # pip 依赖
├── config.toml                 # 配置文件 (首次运行生成)
├── README.md                   # 用户手册
├── PLUGIN_DEV.md               # 插件开发文档
├── PROJECT_STATUS.md           # 本文档
│
├── core/
│   ├── logger.py               # 日志系统
│   ├── media_probe.py          # 时长探测（独立 libmpv 实例，替换视频用）
│   ├── bookmark_manager.py     # 书签 CRUD + 持久化
│   ├── player/
│   │   ├── mpv_player.py       # MPV 封装 (562行)
│   │   ├── mpv_osd_renderer.py # ASS OSD 渲染器
│   │   ├── osd_geometry.py     # OSD 几何（锚点/字号换算，纯函数、无 Qt 依赖）
│   │   ├── mpv_dll.py          # libmpv DLL 路径设置（不导入 Qt，探针复用）
│   │   └── playback_state.py   # PlaybackState + MediaInfo
│   ├── playlist/
│   │   ├── playlist_manager.py # 管理器 (单例)
│   │   └── playlist_model.py   # 数据模型
│   └── config/
│       ├── config_manager.py   # TOML 配置 (单例)
│       └── defaults.py         # 默认值
│
├── eventbus/
│   ├── event_bus.py            # 发布/订阅
│   └── event_types.py          # 25 种事件类型
│
├── plugins/
│   ├── plugin_base.py          # 基类 + PluginInfo
│   ├── plugin_api.py           # PlayerAPI 抽象接口
│   ├── plugin_manager.py       # 发现/加载/卸载
│   └── enable_policy.py        # 启用策略（默认启用，显式 false 才跳过）
│
├── ui/
│   ├── main_window.py          # 主窗口 (1500+行)
│   ├── widgets/
│   │   ├── video_widget.py     # 视频 embedding
│   │   ├── video_overlay.py    # 鼠标事件
│   │   ├── control_bar.py      # 播放控制
│   │   ├── playlist_view.py    # 播放列表
│   │   ├── progress_slider.py  # 进度条
│   │   ├── osd_preview.py      # OSD 模拟预览（设置页自绘，复用 osd_geometry）
│   │   ├── anchor_grid.py      # 3×3 锚点九宫格（阶段 D）
│   │   ├── no_wheel.py         # 滚轮守卫（滚动页面时别误改控件值）
│   │   └── drag_scroll.py      # 拖拽边缘滚动曲线（纯函数）
│   ├── dialogs/
│   │   ├── settings_dialog.py  # 设置 (4+1标签页)
│   │   ├── media_info_dialog.py
│   │   ├── audio_subtitle_dialog.py
│   │   ├── video_filter_dialog.py
│   │   ├── bookmark_dialog.py
│   │   └── plugin_manager_dialog.py
│   └── styles/
│       ├── theme.py            # 暗色 + 亮色 QSS + Palette 调色板
│       └── icons.py            # 内联 SVG 图标（主题着色 + LRU 缓存）
│
├── plugins_available/          # 7 个内置插件
├── tools/                      # 基线与交互检查（ui_baseline / baseline_compare / settings_layout_check / osd_style_event_check / playlist_drag_check / BASELINE.md）
├── tests/                      # pytest 单测（OSD 几何 / 图标 / UI emoji 闸门 / 配置 / 插件启用策略）
├── libs/mpv/libmpv-2.dll       # MPV 动态库
├── resources/app.ico           # 应用图标 (可选)
└── data/                       # 运行时数据
    ├── bookmarks/
    ├── play_timer/
    ├── plugins/
    └── thumbnails/
```

---

## 五、关键设计决策

| 决策 | 选择 | 理由 |
|------|------|------|
| 播放核心 | MPV | 格式广、性能好、OSD 完善 |
| 配置格式 | TOML | 可读性好、支持注释 |
| 插件发现 | `plugin.toml` 静态声明 | 不依赖插件是否加载 |
| OSD 方案 | ASS 叠加层 | 完全自定义样式 |
| 状态管理 | `play/pause` 手动 emit + `_on_state_changed` 去重 | 确保事件一定发送 |
| 音频容错 | `ao='wasapi,winmm,null'` | 多驱动自动降级 |
| 打包 | Nuitka standalone | 体积优于 PyInstaller |
| QTimer 安全 | 初始化后始终运行 | 避免跨线程操作 |
| OSD 坐标系 | 画布 = mpv `osd-dimensions` 设备像素，位置 = 锚点 + 偏移(CSS px) | 缩放窗口时字号/位置不跑偏，1 ASS 单位 = 1 物理像素 |
| OSD 字号策略 | `osd.style.font_scale_mode = fixed / window`（+ 参考高度） | 恒定清晰 vs 随窗口放大，交给用户选 |
| OSD 视口变化 | 轮询 + 80ms 节流重发全部叠加层 | mpv 没有 resize 回调，轮询最稳且开销可忽略 |
| UI 图标 | 内联 SVG → QIcon（`ui/styles/icons.py`） | 可随主题着色、HiDPI 清晰、零外部资源 |

---

## 六、已修复问题 (29项)

| # | 问题 | 修复方案 |
|---|------|----------|
| 1 | 视频结束无法自动播放下一个 | `end-file` 事件替代 `eof_observer` |
| 2-3 | end-file 类型/格式错误 | `event.as_dict()` + `reason == b'eof'` |
| 4 | QTimer 无法执行 | 直接 emit 事件 |
| 5 | seek 命令失败 | ENDED 状态 loadfile + 延迟 seek |
| 6 | 进度条拖动无法预览 | 释放时才发送 seek |
| 7 | 视频滤镜范围错误 | 修正为 -100~100 |
| 8 | 暂停功能失效 | 强制更新状态 |
| 9 | 自动播放跳过视频 | 移除 `_on_state_changed` 中的 `_on_next` |
| 10 | 音频驱动失败 | `ao='wasapi,winmm,null'` |
| 11 | 播放结束后 seek + 自动切换失效 | `keep_open='no'` + 双重容错 |
| 12 | 虚假 PLAYING + 卡 OPENING | `_content_loaded` 守卫 + 去重 |
| 13 | 加载播放列表后播放无效 | `_on_play()` 改用 `state` 判断 |
| 14 | 记住播放位置不生效 + 窗口闪烁 | showEvent 延迟恢复 + playlist 路径 |
| 15 | OSD 随窗口缩放变形（小窗口字糊、全屏字巨大） | 画布改用 `osd-dimensions` 设备像素，位置改「锚点 + 像素偏移」 |
| 16 | 右下/右上 OSD 被画面边缘裁掉 | 显式 `\an` 对齐 + 锚点钳制在画布内 |
| 17 | 两个插件 OSD 重叠（纵向偏移失效） | `get_osd_overlay_placement` 自动读 plugin.toml 默认值 + 旧 x/y 兼容折算 |
| 18 | 控制栏/对话框按钮内嵌 emoji 观感差 | 内联 SVG 图标 + 主题着色（20 个图标，P3/P4） |
| 19 | 设置页在最小窗下表单被压成一行、下拉框文字被裁 | 各页套 `QScrollArea` + 控件最小高度 + 继承态置灰 + 尺寸记忆（阶段 A） |
| 20 | 调 OSD 样式要先保存再回播放器看效果 | 设置页内置模拟预览 `ui/widgets/osd_preview.py`：复用 `osd_geometry` 实时自绘（阶段 B） |
| 21 | 设置页改完 OSD 样式后已显示的 OSD 不刷新 | `OSD_STYLE_CHANGED` 事件 + 插件订阅 + `update_ass_osd` 带样式参数（阶段 C） |
| 22 | 改 OSD 设置点保存时报 `NoneType is not TOML serializable`，改动全丢 | `set(key, None)` 改为"恢复默认/删键"，`save()` 兜底剔除 None（`tests/test_config_manager_none.py`） |
| 23 | 锚点用下拉框选，要展开列表、还容易被滚轮误改 | 3×3 九宫格按钮（`ui/widgets/anchor_grid.py`），文案统一为 左上/上中/…/右下（阶段 D） |
| 24 | 设置页滚动时鼠标滑过下拉框/数值框会顺手改值 | `ui/widgets/no_wheel.py` 滚轮守卫：普通滚轮一律转给滚动区（页面照常滚），`Ctrl+滚轮` 才改值；守卫覆盖全部子控件（含内部编辑框） |
| 25 | 插件启用/禁用状态丢失；刷新列表后选中跳回第一个，连点会作用到别的插件 | 默认启用（opt-out，`plugins/enable_policy.py`）+ 启用按钮不再要求已加载 + 刷新保持选中 + 保存失败弹窗 |
| 26 | 随机播放图标线条交叉、箭头没对齐线端且贴边被裁 | 重绘内联 SVG：箭头对齐线段端点，四周留出余量（`debug/baseline/icons/shuffle_compare.png` 有新旧对比） |
| 27 | 播放列表拖拽看不出在拖哪一行；跨长距离时列表"飞"得控制不了 | ① 滚动条 `ScrollPerItem` → `ScrollPerPixel` + 定帧曲线 6px/帧；② 被拖行抓成半透明虚影跟着鼠标，列表实时让位并显示虚线空位（`ui/widgets/playlist_view.py`、`drag_scroll.py`） |
| 28 | 重新构建会清空旧版本 `dist\main.dist\data`（构建失败时永久丢数据），并用仓库版 `config.toml` 覆盖用户设置 | 改为「Nuitka 只产 staging（`build_out\`）→ 镜像部署」：`tools/deploy_build.py` 保护 `data\`/`screenshots\`/`config.toml`/`*.log`，部署前备份到 `build_backup\`、部署后校验、失败自动回滚（`tests/test_deploy_build.py`） |
| 29 | 打包出的 `main.exe` 双击闪退（无窗口、任务管理器无进程、`player.log` 无新记录） | Nuitka 静态分析看不到 `core/player/__init__.py` 的 PEP 562 延迟导入 → `ModuleNotFoundError: core.player.mpv_player`；`build.bat` 加 `--include-module` + 新增 `main.exe --selftest` 导入自检门禁（失败即中止，`dist` 不动） |

---

## 七、已知问题

| 问题 | 状态 | 说明 |
|------|:---:|------|
| 音频 `AUDCLNT_E_UNSUPPORTED_FORMAT` | ⚠️ | 系统无音频输出时出现，不影响播放 |
| OSD 文案 emoji | 📌 | 按需求**保留**（🔇/⏩/🔄 等由 ASS 字体渲染），跨机字体回退可能不一致 |
| 多屏混合 DPI | 📌 | 窗口拖到不同 DPI 屏幕时，DPR 仅在设置变更时同步，`screenChanged` 钩子待接 |
| OSD 锚定基准 | 📌 | 当前贴「视频画布」（含黑边）；若要贴画面本身，需在锚点区域扣除 `ml/mr/mt/mb` |

---

## 八、构建 & 打包

### 开发运行

```bash
pip install -r requirements.txt
python main.py
```

### 打包为 EXE (Nuitka)

```bash
# 安装 Nuitka (首次)
pip install nuitka

# 增量更新：只替换程序文件，用户数据原样保留
build.bat

# 全量重装：先清空旧程序文件再镜像（data/ 与 config.toml 依旧不动）
build.bat clean
```

流程（**不会**先删 `dist`，构建失败也不会破坏现有安装）：

| 步骤 | 命令 | 说明 |
|------|------|------|
| 1 | `rmdir build_out\main.dist` | 只清 staging，`dist\main.dist` 完全不碰 |
| 2 | `python -m nuitka --output-dir=build_out ...` | 产物只落在 `build_out\main.dist` |
| 3 | `robocopy plugins_available → staging` | 补 `__init__.py`（Nuitka 不把它当数据文件） |
| 4 | `start /wait main.exe --selftest` | **门禁**：导入全部模块，失败就中止，`dist` 不动 |
| 5 | `python tools\deploy_build.py` | 备份用户数据 → 镜像部署 → 校验 → 失败自动回滚 |

> **延迟导入的坑**：`core/player/__init__.py` 用 PEP 562 `__getattr__` 延迟导入
> `MPVPlayer`，Nuitka 静态分析看不见，必须由 `--include-module=core.player.mpv_player`
> （及 `playback_state`）显式声明，否则 exe 双击直接闪退、任务管理器里也看不到进程。
> 同类新增模块要同步加进 `build.bat` 的 `--include-module` 与 `main.py` 的
> `SELFTEST_MODULES`，第 4 步会拦住漏声明的构建。

`tools/deploy_build.py` 的保护规则（既不覆盖也不删除）：

| 类型 | 内容 |
|------|------|
| 目录 | `data\`（播放列表/书签/缩略图/插件数据/日志）、`screenshots\`、`build_backup\` |
| 文件 | `config.toml`（用户设置）、`*.log`、`*.log.*`、`*.bak` |

* 部署前把上述内容复制到 `build_backup\<时间戳>\`（保留最近 3 份），部署后比对
  `(大小, mtime)` 确认一个字节都没变；任何异常都自动回滚并返回非 0
* 参数：`--dry-run`（只演练）、`--clean`（全量重装）、`--keep-backups N`、
  `--no-backup`、`--staging/--target` 自定义路径；退出码 0 成功 / 1 已回滚 / 2 参数环境问题
* `main.exe` 正在运行时拒绝部署（文件被锁会装出半成品）
* 需要彻底干净的 Nuitka 重建时手动删除 `build_out\`（下一次会全量编译）

### 发布

1. 将 `dist/main.dist/` 重命名为 `VideoPlayerPro`
2. 整体 ZIP 压缩
3. 用户解压后运行 `VideoPlayerPro/main.exe`

### 添加图标

将 `app.ico` 放入 `resources/` 目录，`build.bat` 自动嵌入。

---

## 九、版本历史

| 版本 | 日期 | 说明 |
|------|------|------|
| 0.1.0 | 2026-05-29 | 初始版本，使用 VLC |
| 0.2.0 | 2026-05-30 | 迁移到 MPV，修复右键菜单 |
| 0.3.0 | 2026-05-30 | 简化 OSD 系统，使用 MPV 原生 OSD |
| 0.4.0 | 2026-05-31 | 进度条优化，添加预览功能 |
| 0.5.0 | 2026-06-01 | ASS OSD 系统，系统时间/计时器插件 |
| 0.6.0 | 2026-06-02 | 高级播放功能：音轨/字幕/滤镜/AB循环/书签 |
| 0.7.0 | 2026-06-03 | 修复视频滤镜范围，修复自动播放下一个视频 |
| 0.8.0 | 2026-06-03 | 修复自动播放跳过问题，音频驱动优化 |
| 0.8.1 | 2026-06-03 | 修复播放结束后无法 seek + 虚假状态问题 |
| 0.8.2 | 2026-06-03 | 实现"记住上次播放位置"功能 |
| 0.9.0 | 2026-06-07 | 日志系统 / 快捷键自定义 / 主题切换 / 循环+随机 |
| 1.0.0 | 2026-06-07 | 倍速菜单 / play_timer / OSD可视化 / 插件面板 / 打包 / 文档 |
| 1.1.0 | 2026-11-10 | OSD 分辨率无关 + 字号缩放可配；插件/设置页迁到锚点语义；UI emoji → 内联 SVG 图标；新增基线工具与单测 |

---

## 十、快捷键参考 (可自定义)

| 快捷键 | 功能 | 配置路径 |
|--------|------|----------|
| `Space` | 播放/暂停 | `shortcuts.play_pause` |
| `S` | 停止 | `shortcuts.stop` |
| `N` / `P` | 下一个 / 上一个 | `shortcuts.next` / `previous` |
| `F` / `Escape` | 全屏 / 退出 | `shortcuts.fullscreen` / `fullscreen_exit` |
| `Right` / `Left` | 快进/快退 5s | `shortcuts.seek_forward` / `seek_backward` |
| `Ctrl+Right/Left` | 长快进/退 | `shortcuts.long_seek_*` |
| `Up` / `Down` | 音量±5% | `shortcuts.volume_up` / `volume_down` |
| `M` | 静音 | `shortcuts.mute` |
| `F12` | 截图 | `shortcuts.screenshot` |
| `Ctrl+Shift+T` | 计时器切换 | `shortcuts.play_timer_toggle` |
| `Ctrl+Alt+T` | 计时器重置 | `shortcuts.play_timer_reset` |

控制栏（P3 起全部为矢量图标）：`上一个 → 停止 → 播放/暂停 → 下一个 → 音量(静音/低/高) → 循环(4 档图标) → 随机 → 速度文本 ▼ → 全屏`

---

## 十一、文档索引

| 文档 | 内容 |
|------|------|
| `README.md` | 用户使用手册 + 安装 + 播放控制 |
| `PLUGIN_DEV.md` | 插件开发完整指南 + OSD 插件模板 |
| `tools/BASELINE.md` | UI/OSD 基线手册：采集与对比命令、测量口径、P0–P4 实测数据 |
| `tools/settings_layout_check.py` | 设置对话框布局验收：双尺寸断言控件不被压扁 + 滚动条生效 + 逐页截图 |
| `tools/osd_style_event_check.py` | OSD 实时刷新验收：渲染层 `update_style`/`repaint_all` + 三个插件订阅 `OSD_STYLE_CHANGED` 并即时重画 |
| `tests/` | pytest 单测（`python -m pytest tests -q` → 55 passed） |
| `PROJECT_STATUS.md` | 本文档 — 项目状态 + 架构 + 版本历史 |
