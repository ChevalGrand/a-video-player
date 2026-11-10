"""P3/P4 · 图标体系与 UI emoji 清零的单元测试（纯文本/纯函数，不加载 PyQt6）

覆盖：
- 每个内联 SVG 都是合法 `<svg>` + 24×24 viewBox + 有几何元素、无位图引用
- 颜色占位符 `{c}` 会被替换干净、别名解析与未知图标回退
- 主题调色板结构
- **UI 控件文本**里不再有 emoji（回归闸门）
- OSD 文案里的 emoji 按需求保留（ASS 渲染，不属于 UI 图标）
"""

import os
import pathlib
import re

from ui.styles.icons import (
    has_icon,
    icon_names,
    make_icon,
    make_pixmap,
    svg_source,
)
from ui.styles.theme import PALETTES, Theme, get_palette

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

#: 注意：不含 2190-21FF（←→↑↓）——箭头在注释/排版里是正常文本，纳入会误报
EMOJI_RE = re.compile(
    "[\u2300-\u23FF\u25A0-\u25FF\u2600-\u27BF\u2B00-\u2BFF"
    "\U0001F000-\U0001FAFF\uFE0F]"
)

#: 只有这些"控件文本"位置出现 emoji 才算 UI 图标残留
UI_TEXT_CALL_RE = re.compile(
    r"(setText|setPlaceholderText|setToolTip|setWindowTitle|setStatusTip|"
    r"QPushButton|QToolButton|QLabel|QAction|QCheckBox|QRadioButton|QGroupBox|"
    r"QListWidgetItem|QTableWidgetItem|addItem|addTab)\s*\("
)


def _read(rel: str) -> str:
    with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
        return fh.read()


# --------------------------------------------------------------------------- #
# 图标体系
# --------------------------------------------------------------------------- #

def test_icon_set_covers_control_bar():
    required = {
        "play", "pause", "stop", "prev", "next",
        "volume_high", "volume_low", "volume_mute",
        "shuffle", "repeat_off", "repeat_one", "repeat_all", "group",
        "fullscreen_enter", "fullscreen_exit",
        "arrow_up", "arrow_down", "dot", "dot_hollow",
        "edit", "palette", "search",
    }
    assert required <= set(icon_names())


def test_every_icon_is_valid_svg():
    for name in icon_names():
        src = svg_source(name, "#123456")
        assert src.startswith("<svg"), name
        assert 'viewBox="0 0 24 24"' in src, name
        assert src.rstrip().endswith("</svg>"), name
        assert "<image" not in src and "xlink:href" not in src, f"{name} 引用了位图"
        assert any(tag in src for tag in ("<path", "<rect", "<circle")), name
        assert "{c}" not in src, f"{name} 颜色占位符未被替换"
        assert "#123456" in src, name


def test_aliases_and_unknown_fallback():
    assert has_icon("mute") and has_icon("volume_mute")
    assert has_icon("fullscreen") and has_icon("fullscreen_enter")
    assert not has_icon("no-such-icon")
    # 未知图标回退成 edit，保证不会画出空白按钮
    assert svg_source("no-such-icon", "#abcdef") == svg_source("edit", "#abcdef")


def test_render_helpers_are_cached():
    assert make_pixmap.cache_info().maxsize == 1024
    assert make_icon.cache_info().maxsize == 1024


def test_palettes_defined_for_both_themes():
    for theme in (Theme.DARK, Theme.LIGHT):
        palette = get_palette(theme)
        assert re.fullmatch(r"#[0-9a-fA-F]{6}", palette.icon)
        assert re.fullmatch(r"#[0-9a-fA-F]{6}", palette.accent)
        assert re.fullmatch(r"#[0-9a-fA-F]{6}", palette.icon_on_accent)
    assert get_palette(Theme.DARK).icon != get_palette(Theme.LIGHT).icon
    assert get_palette("not-a-theme") is PALETTES[Theme.DARK]


# --------------------------------------------------------------------------- #
# UI emoji 清零闸门
# --------------------------------------------------------------------------- #

def _ui_emoji_hits() -> dict[str, list[int]]:
    hits: dict[str, list[int]] = {}
    for base in ("ui", "plugins_available"):
        root = pathlib.Path(ROOT, base)
        for path in sorted(root.rglob("*.py")):
            for idx, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                if EMOJI_RE.search(line) and UI_TEXT_CALL_RE.search(line):
                    hits.setdefault(str(path.relative_to(ROOT)), []).append(idx)
    return hits


def test_no_emoji_left_in_ui_widget_text():
    assert _ui_emoji_hits() == {}


def test_control_bar_has_no_emoji_left():
    text = _read(os.path.join("ui", "widgets", "control_bar.py"))
    assert [l.strip() for l in text.splitlines() if EMOJI_RE.search(l)] == []


def test_group_manager_dialog_has_no_emoji_left():
    text = _read(os.path.join("ui", "dialogs", "group_manager_dialog.py"))
    assert [l for l in text.splitlines() if EMOJI_RE.search(l)] == []


def test_playlist_view_has_no_emoji_left():
    text = _read(os.path.join("ui", "widgets", "playlist_view.py"))
    assert 'setPlaceholderText("搜索播放列表…")' in text
    assert [l for l in text.splitlines() if EMOJI_RE.search(l)] == []


def test_plugin_manager_uses_status_icons():
    text = _read(os.path.join("ui", "dialogs", "plugin_manager_dialog.py"))
    for glyph in ("●", "◐", "○"):
        assert glyph not in text, f"插件管理器仍有 {glyph}"
    assert "_status_icon(" in text and "setIcon(" in text


def test_osd_text_emoji_kept_on_purpose():
    """OSD 文案走 mpv/ASS 渲染，按需求保留 emoji，不属于 UI 图标残留。"""
    text = _read(os.path.join("ui", "main_window.py"))
    osd_lines = [l for l in text.splitlines() if "show_osd(" in l and EMOJI_RE.search(l)]
    assert osd_lines, "OSD 文案里的 emoji 应保持不动"
    assert all(not UI_TEXT_CALL_RE.search(l) for l in osd_lines)
