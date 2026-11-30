# Video Player Pro

基于 PyQt6 + python-mpv 的本地视频播放器，支持完整播放功能、插件系统、ASS OSD 显示。

## 安装

### 环境要求

- Windows 10+
- Python 3.11+
- MPV 动态库 `libs/mpv/libmpv-2.dll`（**仓库不包含，需自行下载**，见下）

> **下载 libmpv**：从 <https://sourceforge.net/projects/mpv-player-windows/files/libmpv/>
> （或 <https://github.com/shinchiro/mpv-winbuild-cmake/releases>）下载 64 位
> `libmpv-2.dll`，放到 `libs/mpv/libmpv-2.dll`。缺这个文件时播放器会提示无法加载
> libmpv，`build.bat` 也会在第一步直接报错并给出下载地址。

### 安装

```bash
pip install -r requirements.txt
```

### 运行

```bash
python main.py                    # 启动播放器
python main.py "video.mp4"        # 启动并加载视频
```

### 打包 & 更新（不丢数据）

```bash
pip install nuitka      # 首次
build.bat              # 增量更新 dist\main.dist，data\ 与 config.toml 原样保留
build.bat clean        # 全量重装程序文件（用户数据依旧保留）
```

构建只会写 `build_out\`（staging），部署由 `tools\deploy_build.py` 完成：部署前把
`data\`、`screenshots\`、`config.toml`、`*.log` 备份到 `build_backup\<时间戳>\`，
部署后校验这些文件一个字节都没变，失败自动回滚。**升级不再需要手动备份 data 目录。**

## 播放控制

### 键盘快捷键

| 按键 | 功能 | 说明 |
|------|------|------|
| `Space` | 播放 / 暂停 | 可自定义 |
| `S` | 停止 | |
| `Left / Right` | 快退 / 快进 | 默认 5s |
| `Ctrl+Left / Ctrl+Right` | 长快退 / 长快进 | 默认 15s |
| `Up / Down` | 音量增加 / 减少 | 步长 5% |
| `M` | 静音 | |
| `N` | 下一个 | 播放列表中下一项 |
| `P` | 上一个 | 播放列表中上一项 |
| `F` | 全屏 | |
| `Esc` | 退出全屏 | |
| `F12` | 截图 | 保存到 `screenshots/` |

### 控制栏按钮

```
⏮ - 上一个   ⏹ - 停止   ▶/⏸ - 播放/暂停   ⏭ - 下一个
🔊 音量滑块 - 1.0x 速度切换 - ⛶ 全屏
```

### 播放列表现已支持

- 拖放文件添加到列表
- 拖拽调整顺序：落到条目上半部分=插到其前，下半部分=插到其后，列表底部空白区=追加到末尾（内部拖放 + ↑↓ 按钮，均可拖到任意位置）
- 保存/加载播放列表 (JSON)
- 自动播放下一个（循环模式: 无/单曲/全部）
- 右键 **替换视频…**：用新视频替换该条目的文件，组与视频快捷键跟着条目走；新旧**时长相同**时自动继承书签（不同会提示后由你确认）

### 进度条

- **单击**：跳转到点击位置
- **拖动**：释放鼠标后跳转，拖动中预览时间
- 视频播放结束后，拖动进度条可回放（自动重新加载）

### 右键菜单（视频区域）

- 音轨 / 字幕选择
- 视频滤镜调整（亮度/对比度/饱和度/色相）
- AB 循环播放
- 书签管理

## 配置

配置文件 `config.toml`（首次运行自动生成）。

### 常用配置项

```toml
[general]
theme = "dark"              # 暗色主题
restore_position = true     # 记住上次播放位置

[player]
default_volume = 80
seek_step_ms = 5000         # 快进/快退 5 秒
volume_step = 5

[playlist]
auto_play_next = true       # 自动播放下一个
loop_mode = "none"          # none / single / all
shuffle = false

[shortcuts]
play_pause = "Space"        # 可自定义所有快捷键
```

### OSD 设置

`设置 → OSD` 标签页可配置：
- 全局默认：字体、字号、**字号缩放策略**（固定像素 / 随窗口缩放 + 参考高度）、文字颜色、背景颜色、粗体
- 各插件独立设置：**锚点（9 宫格）+ 水平/垂直偏移(px)**、字号、文字/背景颜色、粗体，可"继承全局"

OSD 位置默认以视频区（mpv 窗口，含黑边）为基准、用"离对应边固定像素"定位，
缩放窗口时位置不跑偏；字号默认恒定，需要"大字大窗口、小字小窗口"时把
**字号缩放**改成"随窗口缩放"即可（参考高度决定基准：窗口高=参考高度时字号即设定值）。

## 插件

### 内置插件

| 插件 | 功能 |
|------|------|
| `system_time` | 视频左上角显示系统时间 |
| `play_timer` | 播放计时器（累计时长持久化） |
| `playback_speed` | 播放速度控制 |
| `screenshot` | 截图（F12） |
| `subtitle_loader` | 自动查找并加载外部字幕 |
| `osd_test` | OSD 样式测试 |
| `segment_player` | 视频片段管理（支持片段播放、快捷键） |
| `custom_playback` | 自定义播放控制（按组编排顺序与循环，预设存 `data/custom_playback/presets.json`） |

管理入口：`插件 → 插件管理`

### 第三方插件

将插件目录放入 `data/plugins/`，在插件管理中启用。

详见 [PLUGIN_DEV.md](PLUGIN_DEV.md)。

## 目录结构

```
video_player_pro/
├── main.py                  # 入口
├── config.toml              # 配置文件
├── core/                    # 核心层
│   ├── player/              # MPV 播放器封装
│   ├── config/              # 配置管理
│   ├── playlist/            # 播放列表
│   └── bookmark_manager.py  # 书签
├── eventbus/                # 事件总线
├── plugins/                 # 插件框架
├── plugins_available/       # 内置插件
├── ui/                      # 界面层
│   ├── main_window.py       # 主窗口
│   ├── widgets/             # 控件
│   ├── dialogs/             # 对话框
│   └── styles/              # 主题
├── libs/mpv/                # MPV 动态库
└── data/                    # 运行时数据
```

## 常见问题

### 音频错误 `AUDCLNT_E_UNSUPPORTED_FORMAT`

系统无音频输出设备时出现，不影响视频播放。已配置多音频驱动自动降级（wasapi → winmm → null）。

### 全屏控制栏

全屏模式下，鼠标移动到窗口顶部自动显示控制栏，3 秒后自动隐藏。

### 视频播放结束后无法操作

进度条拖动或点击播放按钮自动重新加载视频文件，正常继续使用。
