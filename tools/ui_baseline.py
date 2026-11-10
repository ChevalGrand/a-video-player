"""P0 · UI / OSD 基线采集

在真实 mpv（wid 嵌入原生窗口）+ 真实 Qt 窗口下采集两类基线：

1) OSD 几何基线
   当前实现把 ASS 画布固定为 1920x1080（mpv_osd_renderer._show_overlay），
   由 mpv 整块缩放到视频区。本脚本在 681x326 / 1280x720 / 1440x810 三档窗口、
   16:9 与 4:3 两种视频、以及全屏下，量化：
     - OSD 画布尺寸 osd-dimensions（含黑边 ml/mr/mt/mb）
     - 探针文字（font_size=18，与 play_timer 默认一致）渲染后的像素高度与高度占比
     - 四角标记相对 1920x1080 参考系的理论位置漂移
   截图走 mpv 自己的 screenshot（includes=window），因此能包含嵌入的原生视频层。

2) UI 基线
   控制栏（ui/widgets/control_bar.py）当前用 emoji 当图标。本脚本在深/浅主题下
   抓取控制栏截图，并记录每个按钮的文本、有无 QIcon、几何尺寸、字号，以及
   全项目 emoji 分布（P4 的"无 emoji 残留"判定复用这份数据）。

依赖：ffmpeg（素材缺失时自动生成）、Pillow、numpy、PyQt6、libs/mpv/libmpv-2.dll

用法：
  python tools/ui_baseline.py                  # 按系统 DPI 采一轮，tag=p0
  python tools/ui_baseline.py --dpr 1.0        # 指定目标设备像素比
  python tools/ui_baseline.py --matrix         # DPR 1.0 / 1.25 / 1.5 各起子进程采集并汇总
  python tools/ui_baseline.py --tag p0 --scenes osd
  python tools/ui_baseline.py --tag p0 --scenes ui

产出：debug/baseline/<tag>/dpr<目标DPR>/
  baseline.json           本轮全部指标
  osd_*.png               各场景 OSD 截图（mpv 截图，物理像素）
  ui_control_bar_*.png    控制栏截图
matrix 模式额外产出 debug/baseline/<tag>/summary.json（跨 DPI 汇总 + 结论）
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASELINE_DIR = ROOT / "debug" / "baseline"
ASSET_DIR = BASELINE_DIR / "assets"
ASSETS = {"16x9": ASSET_DIR / "bg_16x9.mp4", "4x3": ASSET_DIR / "bg_4x3.mp4"}
ASSET_SPECS = {"16x9": "1280x720", "4x3": "960x720"}

REF_CANVAS = (1920, 1080)  # 当前 OSD 渲染器的硬编码参考画布

# 探针 OSD：位置/字号与 play_timer 插件默认一致（x=100 y=56 font_size=18），
# 颜色用青色，与红/黄角标完全分离，便于按颜色独立度量
RULER = {"text": "00:00:00 计时", "x": 100, "y": 56, "font_size": 18, "color": "#00FFFF"}
MARKERS = (("TL", 50, 30, "#FF0000"), ("BR", 1870, 1050, "#FFFF00"))
MARKER_MASKS = {
    "TL": lambda a: (a[..., 0] > 140) & (a[..., 1] < 110) & (a[..., 2] < 110),
    "BR": lambda a: (a[..., 0] > 140) & (a[..., 1] > 140) & (a[..., 2] < 110),
    "RULER": lambda a: (a[..., 0] < 120) & (a[..., 1] > 140) & (a[..., 2] > 140),
}

#: 扫描"被当图标用的 emoji/符号"。
#: 注意：不包含 2190-21FF（←→↑↓）——这些箭头在中文注释与排版里是正常文本，
#: 纳入判定会大量误报；真正的箭头按钮已迁移为矢量图标。
EMOJI_RE = re.compile(
    "["
    "\u2300-\u23FF"      # 媒体控制符号（⏮ ⏹ ⏭ ⏸ 等）
    "\u25A0-\u25FF"      # 几何图形（▶ ◀ ■ ● 等）
    "\u2600-\u27BF"      # 杂项符号与装饰符（⛶ ✏ 🔍 等）
    "\u2B00-\u2BFF"
    "\U0001F000-\U0001FAFF"  # emoji 主体
    "\uFE0F"             # 变体选择符
    "]"
)

HARD_TIMEOUT_MS = 180_000


# --------------------------------------------------------------------------- #
# 素材
# --------------------------------------------------------------------------- #

def ensure_assets() -> None:
    """缺失时用 ffmpeg 生成暗色测试视频（暗底便于白色 OSD 阈值分割）。"""
    missing = [k for k, p in ASSETS.items() if not p.exists()]
    if not missing:
        return
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise SystemExit(
            f"缺少测试素材 {missing}，且 PATH 中找不到 ffmpeg。"
            f"请安装 ffmpeg 或手工放置 {ASSET_DIR / 'bg_16x9.mp4'} 与 bg_4x3.mp4"
        )
    ASSET_DIR.mkdir(parents=True, exist_ok=True)
    for key in missing:
        size = ASSET_SPECS[key]
        out = ASSETS[key]
        print(f"[assets] ffmpeg -> {out.relative_to(ROOT)} ({size})")
        subprocess.run(
            [ffmpeg, "-y", "-loglevel", "error", "-f", "lavfi",
             "-i", f"color=c=0x141414:s={size}:r=25:d=6",
             "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(out)],
            check=True,
        )


# --------------------------------------------------------------------------- #
# 场景表
# --------------------------------------------------------------------------- #

def build_scenes(screen_w: int, screen_h: int) -> list[dict]:
    """窗口尺寸 x 画面比例 + 全屏。窗口尺寸按屏幕可用区收缩并记录 snapshot。"""
    scenes: list[dict] = []
    wanted = [(681, 326), (1280, 720), (1440, 810)]
    n = 0
    for w, h in wanted:
        cw = max(320, min(w, screen_w - 40))
        ch = max(240, min(h, screen_h - 80))
        for aspect in ("16x9", "4x3"):
            n += 1
            scenes.append({
                "id": f"S{n}", "aspect": aspect, "fullscreen": False,
                "want": [w, h], "size": [cw, ch],
                "clamped": [cw, ch] != [w, h],
            })
    n += 1
    scenes.append({
        "id": f"S{n}", "aspect": "16x9", "fullscreen": True,
        "want": [screen_w, screen_h], "size": [screen_w, screen_h], "clamped": False,
    })
    return scenes


# --------------------------------------------------------------------------- #
# 图像度量
# --------------------------------------------------------------------------- #

def _bbox(mask) -> list[int] | None:
    import numpy as np
    ys, xs = np.nonzero(mask)
    if len(xs) == 0:
        return None
    return [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())]



def analyze_icon_region(pixels, rect, scale: float = 1.0) -> dict:
    """统计按钮矩形内的颜色分布，用来区分"彩色 emoji"与"单色矢量图标"。

    矢量图标由单一颜色渲染，色相分箱只有 1-2 个、颜色种类少；
    emoji 是彩色位图字形，色相分箱多、颜色种类多。
    """
    import numpy as np

    x, y, w, h = [int(round(v * scale)) for v in rect]
    img_h, img_w = pixels.shape[:2]
    x0, y0 = max(0, x), max(0, y)
    x1, y1 = min(img_w, x + w), min(img_h, y + h)
    if x1 <= x0 or y1 <= y0:
        return {"unique_colors": 0, "colored_ratio": 0.0, "hue_bins": 0}

    crop = pixels[y0:y1, x0:x1].reshape(-1, 3).astype(float)
    unique_colors = int(len(np.unique(crop, axis=0)))

    mx, mn = crop.max(axis=1), crop.min(axis=1)
    sat = (mx - mn) / np.maximum(mx, 1.0)
    colored = sat > 0.35
    hue_bins = 0
    if colored.any():
        rc, gc, bc = crop[colored, 0], crop[colored, 1], crop[colored, 2]
        cmax = np.maximum(np.maximum(rc, gc), bc)
        cmin = np.minimum(np.minimum(rc, gc), bc)
        delta = cmax - cmin
        hue = np.zeros_like(delta)
        mask = delta > 0
        idx = (cmax == rc) & mask
        hue[idx] = ((gc[idx] - bc[idx]) / delta[idx]) % 6
        idx = (cmax == gc) & mask
        hue[idx] = ((bc[idx] - rc[idx]) / delta[idx]) + 2
        idx = (cmax == bc) & mask
        hue[idx] = ((rc[idx] - gc[idx]) / delta[idx]) + 4
        hue_bins = len({int(v * 60) // 30 for v in hue[mask]})

    return {
        "unique_colors": unique_colors,
        "colored_ratio": round(float(colored.mean()), 3),
        "hue_bins": int(hue_bins),
    }

def analyze_shot(path: Path, ow: int, oh: int, margins: list[int], dpr: float = 1.0) -> dict:
    """度量一张 OSD 截图：文字像素高度/占比、标记漂移。"""
    import numpy as np
    from PIL import Image

    a = np.asarray(Image.open(path).convert("RGB"))
    h_img, w_img = a.shape[:2]
    ml, mr, mt, mb = margins

    # 青色探针文字：与红/黄角标按颜色分离，无需 ROI 也能单独度量
    ruler_mask = MARKER_MASKS["RULER"](a)
    ruler_bbox = _bbox(ruler_mask)
    exp_x = RULER["x"] / REF_CANVAS[0] * ow
    exp_y = RULER["y"] / REF_CANVAS[1] * oh
    white_pixels = int(((a[..., 0] > 200) & (a[..., 1] > 200) & (a[..., 2] > 200)).sum())
    ruler = {
        "found": ruler_bbox is not None,
        "bbox_px": ruler_bbox,
        "probe_color": RULER["color"],
        "probe_pixels": int(ruler_mask.sum()),
        "white_pixels": white_pixels,
    }
    if ruler_bbox:
        x0, y0, x1, y1 = ruler_bbox
        h_px = y1 - y0 + 1
        w_px = x1 - x0 + 1
        ruler.update({
            "text_h_px": h_px,
            "text_w_px": w_px,
            "text_h_css_px": round(h_px / (dpr or 1.0), 2),
            "text_h_over_osd_h": round(h_px / oh, 5) if oh else None,
            "expected_pos": [round(exp_x, 1), round(exp_y, 1)],
            "offset_px": [round(x0 - exp_x, 1), round(y0 - exp_y, 1)],
            "note": "expected_pos 为改造前的 1920 比例映射参考；P1 起位置按锚点计算",
        })
    else:
        ruler.update({"text_h_px": None, "text_h_css_px": None, "text_h_over_osd_h": None})

    markers = {}
    for name, mx, my, _color in MARKERS:
        mask = MARKER_MASKS[name](a)
        bb = _bbox(mask)
        if bb is None:
            markers[name] = {"found": False, "ass_xy": [mx, my]}
            continue
        ys, xs = np.nonzero(mask)
        cx, cy = float(xs.mean()), float(ys.mean())
        exp_full = [mx / REF_CANVAS[0] * ow, my / REF_CANVAS[1] * oh]
        exp_video = [ml + mx / REF_CANVAS[0] * (ow - ml - mr),
                     mt + my / REF_CANVAS[1] * (oh - mt - mb)]
        markers[name] = {
            "found": True,
            "ass_xy": [mx, my],
            "centroid_px": [round(cx, 1), round(cy, 1)],
            "bbox_px": bb,
            "drift_vs_osd_canvas": [round(cx - exp_full[0], 1), round(cy - exp_full[1], 1)],
            "drift_vs_video_area": [round(cx - exp_video[0], 1), round(cy - exp_video[1], 1)],
            "fully_inside": bool(bb[0] > 0 and bb[1] > 0
                                 and bb[2] < w_img - 1 and bb[3] < h_img - 1),
        }

    return {
        "screenshot_shape": [int(w_img), int(h_img)],
        "ruler": ruler,
        "markers": markers,
    }


# --------------------------------------------------------------------------- #
# OSD 采集
# --------------------------------------------------------------------------- #

def run_osd(app, out_dir: Path, scenes: list[dict], result: dict,
            font_scale_mode: str = "fixed") -> None:
    from PyQt6.QtCore import QTimer
    from PyQt6.QtWidgets import QWidget

    from core.player.mpv_osd_renderer import MPVOSDRenderer
    from core.player.mpv_player import MPVPlayer

    out_dir.mkdir(parents=True, exist_ok=True)

    holder = QWidget()
    holder.setWindowTitle("UI baseline (OSD)")
    holder.resize(*scenes[0]["size"])
    holder.show()

    player = MPVPlayer()
    player.set_hwnd(int(holder.winId()))
    renderer = MPVOSDRenderer(player._player, "Microsoft YaHei",
                              font_scale_mode=font_scale_mode)

    state = {"idx": 0, "done": False}

    def mpv_prop(name):
        try:
            v = getattr(player._player, name.replace("-", "_"))
            return v if isinstance(v, (int, float, str, dict, list)) else str(v)
        except Exception as exc:  # pragma: no cover - 运行时依赖 mpv
            return f"ERR {exc}"[:120]

    def osd_dims() -> dict:
        dim = mpv_prop("osd-dimensions")
        return dim if isinstance(dim, dict) else {}

    def capture(scene: dict, retry: int = 0) -> bool:
        dim = osd_dims()
        ow, oh = int(dim.get("w", 0)), int(dim.get("h", 0))
        if ow == 0 or oh == 0:
            if retry < 5:
                print(f"[osd] {scene['id']} VO 未就绪，重试 {retry + 1}")
                QTimer.singleShot(500, lambda: capture(scene, retry + 1))
            else:
                print(f"[osd] {scene['id']} VO 持续无效，跳过")
                result["scenarios"].append({"id": scene["id"], "skipped": "VO unavailable"})
                next_scene()
            return False

        shot = out_dir / f"osd_{scene['id']}_{scene['want'][0]}x{scene['want'][1]}_{scene['aspect']}.png"
        img = None
        for attempt in range(3):
            try:
                player._player.screenshot_to_file(str(shot), includes="window")
                break
            except Exception as exc:  # pragma: no cover
                print(f"[osd] {scene['id']} 截图失败 {attempt + 1}: {exc}")
                time.sleep(0.4)
                app.processEvents()
        if not shot.exists():
            img = None

        margins = [int(dim.get(k, 0)) for k in ("ml", "mr", "mt", "mb")]
        dpr = holder.devicePixelRatioF()
        metrics = (analyze_shot(shot, ow, oh, margins, dpr) if shot.exists()
                   else {"ruler": {"found": False}})

        entry = {
            "id": scene["id"],
            "aspect": scene["aspect"],
            "fullscreen": scene["fullscreen"],
            "window_want": scene["want"],
            "window_size": [holder.width(), holder.height()],
            "clamped": scene["clamped"],
            "device_pixel_ratio": dpr,
            "osd_dimensions": dim,
            "osd_width": mpv_prop("osd-width"),
            "osd_height": mpv_prop("osd-height"),
            "screenshot": str(shot.relative_to(ROOT)).replace("\\", "/") if shot.exists() else None,
            **metrics,
        }
        result["scenarios"].append(entry)
        ruler = entry.get("ruler") or {}
        print(f"[osd] {entry['id']} osd={ow}x{oh} margins={margins} "
              f"text_h={ruler.get('text_h_px')}px css={ruler.get('text_h_css_px')} "
              f"ratio={ruler.get('text_h_over_osd_h')}")
        next_scene()
        return True

    def draw(scene: dict, tries: int = 0) -> None:
        if osd_dims().get("w", 0) <= 0:
            if tries < 10:
                QTimer.singleShot(300, lambda: draw(scene, tries + 1))
                return
            print(f"[osd] {scene['id']} 等待 VO 超时")
        renderer.clear_all()
        renderer.show_text(RULER["text"], x=RULER["x"], y=RULER["y"],
                           font_size=RULER["font_size"], color=RULER["color"],
                           bold=True, duration=0)
        for name, mx, my, color in MARKERS:
            renderer.show_text(name, x=mx, y=my, font_size=40, color=color,
                               bold=True, duration=0)
        QTimer.singleShot(450, lambda: capture(scene))

    def next_scene() -> None:
        idx = state["idx"]
        if idx >= len(scenes):
            finish()
            return
        scene = scenes[idx]
        state["idx"] = idx + 1
        if scene["fullscreen"]:
            holder.showFullScreen()
        else:
            holder.showNormal()
            holder.resize(*scene["size"])
        # 先让 Qt 真正完成 resize（否则 VO 仍按上一档尺寸重建，会出现整档滞后）
        app.processEvents()
        time.sleep(0.25)
        app.processEvents()

        # 每场景重新 loadfile：让 VO 按当前窗口尺寸重建，避免连续 resize 后 VO 失效
        player.open(str(ASSETS[scene["aspect"]]))
        QTimer.singleShot(900, lambda: draw(scene))

    def finish() -> None:
        if state["done"]:
            return
        state["done"] = True
        renderer.clear_all()
        try:
            player.release()
        except Exception:
            pass
        holder.close()
        app.quit()

    result["probe"] = {
        "reference_canvas": list(REF_CANVAS),
        "ruler": RULER,
        "markers": [{"name": n, "x": x, "y": y, "color": c} for n, x, y, c in MARKERS],
    }
    QTimer.singleShot(400, next_scene)
    QTimer.singleShot(HARD_TIMEOUT_MS, finish)
    app.exec()
    state.setdefault("done", True)


# --------------------------------------------------------------------------- #
# UI 采集
# --------------------------------------------------------------------------- #

BUTTON_ATTRS = [
    "_btn_previous", "_btn_stop", "_btn_play", "_btn_next",
    "_btn_mute", "_btn_loop", "_btn_shuffle", "_btn_speed", "_btn_fullscreen",
]


def scan_emoji() -> dict:
    """全项目 emoji 分布（ui/ 与 plugins_available/），供 P4 兜底判定。"""
    hits: dict[str, list[int]] = {}
    for base in ("ui", "plugins_available"):
        for path in sorted((ROOT / base).rglob("*.py")):
            text = path.read_text(encoding="utf-8", errors="replace")
            lines = [i + 1 for i, line in enumerate(text.splitlines()) if EMOJI_RE.search(line)]
            if lines:
                hits[str(path.relative_to(ROOT)).replace("\\", "/")] = lines
    return {"files": hits, "total_lines": sum(len(v) for v in hits.values())}


#: Qt 控件文本相关的调用形态（只在这些位置找 emoji 才算"UI 图标"）
UI_TEXT_CALL_RE = re.compile(
    r"(setText|setPlaceholderText|setToolTip|setWindowTitle|setStatusTip|"
    r"QPushButton|QToolButton|QLabel|QAction|QCheckBox|QRadioButton|QGroupBox|"
    r"QListWidgetItem|QTableWidgetItem|addItem|addTab)\s*\(")


def scan_ui_emoji() -> dict:
    """只统计 **UI 控件文本** 里的 emoji。

    mpv OSD 文案（`show_osd(...)` / `show_ass_osd(...)`）按需求保留 emoji，
    不计入 UI 残留；它属于 OSD 字体渲染范畴，由单独议题处理。
    """
    hits: dict[str, list[int]] = {}
    for base in ("ui", "plugins_available"):
        for path in sorted((ROOT / base).rglob("*.py")):
            text = path.read_text(encoding="utf-8", errors="replace")
            lines = [i + 1 for i, line in enumerate(text.splitlines())
                     if EMOJI_RE.search(line) and UI_TEXT_CALL_RE.search(line)]
            if lines:
                hits[str(path.relative_to(ROOT)).replace("\\", "/")] = lines
    return {"files": hits, "total_lines": sum(len(v) for v in hits.values())}


def run_ui(app, out_dir: Path, result: dict) -> None:
    import numpy as np
    from PyQt6.QtWidgets import QVBoxLayout, QWidget

    from ui.styles.theme import Theme, get_theme_style
    from ui.widgets.control_bar import ControlBar

    out_dir.mkdir(parents=True, exist_ok=True)
    result["ui"] = {"themes": {}, "emoji_scan": scan_emoji(),
                    "ui_emoji": scan_ui_emoji()}

    for theme in (Theme.DARK, Theme.LIGHT):
        name = theme.name.lower()
        holder = QWidget()
        holder.setStyleSheet(get_theme_style(theme))
        holder.setWindowTitle(f"UI baseline ({name})")
        layout = QVBoxLayout(holder)
        layout.setContentsMargins(0, 0, 0, 0)
        bar = ControlBar()
        layout.addWidget(bar)
        holder.adjustSize()
        holder.show()
        app.processEvents()
        time.sleep(0.15)
        app.processEvents()

        shot = out_dir / f"ui_control_bar_{name}.png"
        pixmap = bar.grab()
        pixmap.save(str(shot))

        # 按钮区域像素统计：区分"彩色 emoji"与"单色矢量图标"
        import io

        from PIL import Image
        from PyQt6.QtCore import QBuffer

        buffer = QBuffer()
        buffer.open(QBuffer.OpenModeFlag.WriteOnly)
        pixmap.save(buffer, "PNG")
        pixels = np.asarray(Image.open(io.BytesIO(bytes(buffer.data()))).convert("RGB"))
        scale = (pixmap.width() / bar.width()) if bar.width() else 1.0
        buttons = []
        for attr in BUTTON_ATTRS:
            btn = getattr(bar, attr, None)
            if btn is None:
                continue
            text = btn.text()
            rect = [btn.x(), btn.y(), btn.width(), btn.height()]
            icon_stats = analyze_icon_region(pixels, rect, scale)
            buttons.append({
                "attr": attr,
                "text": text,
                "has_icon": not btn.icon().isNull(),
                "emoji": bool(EMOJI_RE.search(text)),
                "size_logical": [btn.width(), btn.height()],
                "geom_logical": rect,
                "font_px": btn.font().pixelSize() if btn.font().pixelSize() > 0 else None,
                "icon_pixels": icon_stats,
            })

        # 图标是否真的画出来了：裁剪区域颜色数 >= 10 说明有字形笔画（空按钮只有背景）
        icon_drawn = sum(1 for b in buttons
                         if b["has_icon"] and b["icon_pixels"]["unique_colors"] >= 10)
        result["ui"]["themes"][name] = {
            "control_bar_size_logical": [bar.width(), bar.height()],
            "screenshot": str(shot.relative_to(ROOT)).replace("\\", "/"),
            "screenshot_shape": [pixmap.width(), pixmap.height()],
            "device_pixel_ratio": bar.devicePixelRatioF(),
            "buttons": buttons,
            "emoji_buttons": sum(1 for b in buttons if b["emoji"]),
            "icon_buttons": sum(1 for b in buttons if b["has_icon"]),
            "icon_drawn_buttons": icon_drawn,
        }
        print(f"[ui] {name}: {bar.width()}x{bar.height()} "
              f"emoji={result['ui']['themes'][name]['emoji_buttons']} "
              f"icon={result['ui']['themes'][name]['icon_buttons']} "
              f"drawn={icon_drawn}")
        holder.close()

    ui_emoji = result["ui"]["ui_emoji"]
    print(f"[ui] UI 控件文本 emoji: {ui_emoji['total_lines']} 行 / "
          f"{len(ui_emoji['files'])} 文件 {ui_emoji['files']}")
    print(f"[ui] 全量 emoji/符号（含 OSD 文案，仅供参考）: "
          f"{result['ui']['emoji_scan']['total_lines']} 行 / "
          f"{len(result['ui']['emoji_scan']['files'])} 文件")


# --------------------------------------------------------------------------- #
# 单轮采集
# --------------------------------------------------------------------------- #

_SYSTEM_DPR: float | None = None


def system_dpr() -> float:
    """系统 DPI 缩放（用 Qt 子进程探测，比 ctypes.GetDpiForSystem 可靠：
    非 DPI 感知进程里 GetDpiForSystem 只会返回 96）。"""
    global _SYSTEM_DPR
    if _SYSTEM_DPR is not None:
        return _SYSTEM_DPR
    code = ("from PyQt6.QtWidgets import QApplication;"
            "a=QApplication([]);"
            "print(QApplication.primaryScreen().devicePixelRatio())")
    env = {k: v for k, v in os.environ.items()
           if k not in ("QT_SCALE_FACTOR", "QT_SCREEN_SCALE_FACTORS")}
    env["PYTHONIOENCODING"] = "utf-8"
    try:
        out = subprocess.run([sys.executable, "-c", code], capture_output=True,
                             text=True, env=env, timeout=90)
        value = float(out.stdout.strip().splitlines()[-1])
        if value > 0:
            _SYSTEM_DPR = value
            return value
    except Exception as exc:
        print(f"[warn] 系统 DPR 探测失败（按 1.0 处理）: {exc}")
    _SYSTEM_DPR = 1.0
    return _SYSTEM_DPR


def run_round(dpr_target: str, tag: str, scenes_wanted: set[str],
              font_scale_mode: str = "fixed") -> Path:
    """按目标设备像素比采一轮。QT_SCALE_FACTOR = 目标 DPR / 系统 DPR。"""
    sys.path.insert(0, str(ROOT))
    base = system_dpr()
    try:
        factor = float(dpr_target) / base
    except ValueError:
        factor = 1.0
    os.environ["QT_SCALE_FACTOR"] = f"{factor:.4f}"
    os.environ["QT_ENABLE_HIGHDPI_SCALING"] = "1"
    mpv_dir = ROOT / "libs" / "mpv"
    if mpv_dir.exists():
        os.environ["PATH"] = str(mpv_dir) + os.pathsep + os.environ.get("PATH", "")

    from PyQt6.QtCore import Qt
    from PyQt6.QtWidgets import QApplication, QWidget

    app = QApplication(sys.argv[:1])
    try:
        app.setHighDpiScaleFactorRoundingPolicy(
            Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)  # 与 main.py 一致
    except Exception:
        pass

    suffix = "" if font_scale_mode == "fixed" else "-winfont"
    out_dir = BASELINE_DIR / tag / f"dpr{float(dpr_target):.2f}{suffix}"
    out_dir.mkdir(parents=True, exist_ok=True)
    screen = app.primaryScreen()
    geo = screen.availableGeometry()

    result: dict = {
        "tag": tag,
        "dpr_target": dpr_target,
        "system_dpr": base,
        "osd_font_scale_mode": font_scale_mode,
        "qt_scale_factor": round(factor, 4),
        "device_pixel_ratio": screen.devicePixelRatio(),
        "screen_logical": [geo.width(), geo.height()],
        "screen_physical": [round(geo.width() * screen.devicePixelRatio()),
                            round(geo.height() * screen.devicePixelRatio())],
        "scenarios": [],
    }
    print(f"\n=== round dpr={dpr_target} system={base} factor={factor:.3f} "
          f"screen={geo.width()}x{geo.height()} dpr={screen.devicePixelRatio()} ===")

    if "osd" in scenes_wanted:
        run_osd(app, out_dir, build_scenes(geo.width(), geo.height()), result,
                font_scale_mode=font_scale_mode)
    if "ui" in scenes_wanted:
        run_ui(app, out_dir, result)

    with open(out_dir / "baseline.json", "w", encoding="utf-8") as fh:
        json.dump(result, fh, ensure_ascii=False, indent=2)
    print(f"[save] {out_dir / 'baseline.json'}")
    return out_dir / "baseline.json"


# --------------------------------------------------------------------------- #
# 汇总 & 入口
# --------------------------------------------------------------------------- #

def summarize(tag: str) -> None:
    """把各 DPI 的 baseline.json 汇总成 summary.json，并给出 P0 结论表。"""
    tag_dir = BASELINE_DIR / tag
    rounds = []
    for path in sorted(tag_dir.glob("dpr*/baseline.json")):
        rounds.append(json.loads(path.read_text(encoding="utf-8")))

    rows = []
    for rnd in rounds:
        for scene in rnd.get("scenarios", []):
            if scene.get("skipped"):
                continue
            ruler = scene.get("ruler") or {}
            markers = scene.get("markers") or {}
            rows.append({
                "dpr": rnd.get("dpr_target", "1.0"),
                "id": scene["id"],
                "aspect": scene["aspect"],
                "window": scene["window_size"],
                "osd": [scene["osd_dimensions"].get("w"), scene["osd_dimensions"].get("h")],
                "text_h_px": ruler.get("text_h_px"),
                "text_h_css": ruler.get("text_h_css_px"),
                "text_h_ratio": ruler.get("text_h_over_osd_h"),
                "text_offset_px": ruler.get("offset_px"),
                "tl_inside": markers.get("TL", {}).get("fully_inside"),
                "br_inside": markers.get("BR", {}).get("fully_inside"),
            })

    heights = [r["text_h_css"] for r in rows if r["text_h_css"]]
    findings = {
        "text_h_css_min": min(heights) if heights else None,
        "text_h_css_max": max(heights) if heights else None,
        "text_h_css_spread": round(max(heights) - min(heights), 2) if heights else None,
        "text_h_css_spread_x": round(max(heights) / min(heights), 2) if heights and min(heights) else None,
        "scenes": len(rows),
    }
    findings["markers_outside"] = sum(1 for r in rows
                                      if r["tl_inside"] is False or r["br_inside"] is False)

    summary = {"tag": tag, "findings": findings, "rows": rows,
               "ui": [{"dpr": r.get("dpr_target", "1.0"),
                       "themes": r.get("ui", {}).get("themes", {}),
                       "emoji_scan": r.get("ui", {}).get("emoji_scan", {})}
                      for r in rounds]}
    out = tag_dir / "summary.json"
    out.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    print("\n=== 汇总 ===")
    for row in rows:
        print(f"dpr={row['dpr']:>5} {row['id']:>3} {row['aspect']:>5} "
              f"win={row['window']} osd={row['osd']} text_h={row['text_h_px']}px "
              f"css={row['text_h_css']} inside={row['tl_inside']}/{row['br_inside']}")
    print(f"CSS 文字高度区间: {findings['text_h_css_min']}–{findings['text_h_css_max']}px "
          f"(跨度 {findings['text_h_css_spread']}px / {findings['text_h_css_spread_x']}x)")
    print(f"[save] {out}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="P0 UI/OSD 基线采集")
    parser.add_argument("--dpr", default="1.25",
                        help="目标设备像素比（90% 显示器多为 1.0 / 1.25 / 1.5）")
    parser.add_argument("--tag", default="p0", help="基线标签，落到 debug/baseline/<tag>/")
    parser.add_argument("--scenes", default="osd,ui", help="要采集的场景，逗号分隔：osd,ui")
    parser.add_argument("--osd-font-scale", choices=("fixed", "window"), default="fixed",
                        help="OSD 字号缩放策略：fixed=恒定（默认）/ window=随窗口高度缩放")
    parser.add_argument("--matrix", action="store_true",
                        help="依次用 DPR 1.0 / 1.25 / 1.5 各起一个子进程采集并汇总")
    args = parser.parse_args(argv)

    scenes_wanted = {s.strip() for s in args.scenes.split(",") if s.strip()}
    ensure_assets()

    if not args.matrix:
        run_round(args.dpr, args.tag, scenes_wanted, args.osd_font_scale)
        if len(list((BASELINE_DIR / args.tag).glob("dpr*/baseline.json"))) > 1:
            summarize(args.tag)
        return 0

    env = dict(os.environ)
    for dpr in ("1.0", "1.25", "1.5"):
        cmd = [sys.executable, str(Path(__file__).resolve()),
               "--dpr", dpr, "--tag", args.tag, "--scenes", args.scenes,
               "--osd-font-scale", args.osd_font_scale]
        print(f"\n>>> dpr={dpr}: {' '.join(cmd)}")
        subprocess.run(cmd, env=env, check=False)
    summarize(args.tag)
    return 0


if __name__ == "__main__":
    sys.exit(main())
