"""矢量图标（内联 SVG → QPixmap/QIcon）

设计取舍
--------
* **内联 SVH 源码**而不是 emoji / 图标字体 / PNG：可随主题着色、缩放不失真、
  不依赖系统字体回退，也不需要给 Nuitka 打包额外准备资源文件。
* 24×24 viewBox、2px 描边、`stroke-linecap/linejoin: round`，与现有 32/34px 按钮
  在视觉重量上对齐；渲染时按 `devicePixelRatio` 生成物理像素图，HiDPI 下清晰。
* 颜色用 `{c}` 占位，渲染时替换 → 同一份源码即可产出深色/浅色/激活/禁用多种变体。
* 结果按 `(name, color, size, dpr)` 做 LRU 缓存，按钮切换状态不会反复解析 SVG。

用法::

    from ui.styles.icons import make_icon
    from ui.styles.theme import get_palette, Theme

    palette = get_palette(Theme.DARK)
    btn.setIcon(make_icon("play", palette.icon_on_accent, 18))
"""

from __future__ import annotations

from functools import lru_cache

#: 图标名 → SVG 源码（`{c}` 为颜色占位符）
ICONS: dict[str, str] = {
    # —— 播放控制（实心） ——
    "play": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">'
            '<path d="M8.5 5.2v13.6L19 12z" fill="{c}"/></svg>',
    "pause": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">'
             '<rect x="7" y="5" width="3.6" height="14" rx="1.2" fill="{c}"/>'
             '<rect x="13.4" y="5" width="3.6" height="14" rx="1.2" fill="{c}"/></svg>',
    "stop": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">'
            '<rect x="6" y="6" width="12" height="12" rx="2.2" fill="{c}"/></svg>',
    "prev": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">'
            '<rect x="5" y="5.5" width="2.4" height="13" rx="1.2" fill="{c}"/>'
            '<path d="M19 5.4v13.2L9.2 12z" fill="{c}"/></svg>',
    "next": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">'
            '<rect x="16.6" y="5.5" width="2.4" height="13" rx="1.2" fill="{c}"/>'
            '<path d="M5 5.4v13.2L14.8 12z" fill="{c}"/></svg>',

    # —— 音量（喇叭实心 + 声波描边） ——
    "volume_high": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">'
                   '<path d="M4 9.4h3.1L11.6 6v12L7.1 14.6H4z" fill="{c}"/>'
                   '<path d="M14.6 9.2a4 4 0 0 1 0 5.6M17.2 6.6a7.6 7.6 0 0 1 0 10.8"'
                   ' fill="none" stroke="{c}" stroke-width="1.9" stroke-linecap="round"/></svg>',
    "volume_low": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">'
                  '<path d="M4 9.4h3.1L11.6 6v12L7.1 14.6H4z" fill="{c}"/>'
                  '<path d="M14.6 9.2a4 4 0 0 1 0 5.6" fill="none" stroke="{c}"'
                  ' stroke-width="1.9" stroke-linecap="round"/></svg>',
    "volume_mute": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">'
                   '<path d="M4 9.4h3.1L11.6 6v12L7.1 14.6H4z" fill="{c}"/>'
                   '<path d="M15.2 9.6l5 4.8M20.2 9.6l-5 4.8" fill="none" stroke="{c}"'
                   ' stroke-width="1.9" stroke-linecap="round"/></svg>',

    # —— 播放模式（描边） ——
    "shuffle": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none"'
               ' stroke="{c}" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">'
               '<path d="M4 7h3.2l9.6 10H20"/><path d="M4 17h3.2l9.6-10H20"/>'
               '<path d="M17.4 4.2 20 7l-2.6 2.8M17.4 17.2 20 20l-2.6 2.8"/></svg>',
    "repeat_all": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none"'
                  ' stroke="{c}" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">'
                  '<path d="M6 7h9.5a3 3 0 0 1 3 3v1"/><path d="M18 17H8.5a3 3 0 0 1-3-3v-1"/>'
                  '<path d="M6.9 4.4 4.2 7.1l2.7 2.7M17.1 19.6l2.7-2.7-2.7-2.7"/></svg>',
    "repeat_one": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none"'
                  ' stroke="{c}" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">'
                  '<path d="M6 7h9.5a3 3 0 0 1 3 3v1"/><path d="M18 17H8.5a3 3 0 0 1-3-3v-1"/>'
                  '<path d="M6.9 4.4 4.2 7.1l2.7 2.7M17.1 19.6l2.7-2.7-2.7-2.7"/>'
                  '<path d="M11.1 10.6 12.4 9.8v4.4"/></svg>',
    "repeat_off": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none"'
                  ' stroke="{c}" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">'
                  '<path d="M6 7h9.5a3 3 0 0 1 3 3v1"/><path d="M18 17H8.5a3 3 0 0 1-3-3v-1"/>'
                  '<path d="M6.9 4.4 4.2 7.1l2.7 2.7M17.1 19.6l2.7-2.7-2.7-2.7"/>'
                  '<path d="M4.6 19.4 19.4 4.6"/></svg>',
    "group": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none"'
             ' stroke="{c}" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">'
             '<circle cx="9" cy="8.4" r="2.9"/><path d="M3.6 19.2a5.4 5.4 0 0 1 10.8 0"/>'
             '<path d="M15.6 6.2a2.9 2.9 0 0 1 0 5.6"/><path d="M16.6 14.4a5.4 5.4 0 0 1 3.8 4.8"/></svg>',

    # —— 全屏（四角括号） ——
    "fullscreen_enter": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none"'
                        ' stroke="{c}" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">'
                        '<path d="M9 4H5.6A1.6 1.6 0 0 0 4 5.6V9M15 4h3.4A1.6 1.6 0 0 1 20 5.6V9"/>'
                        '<path d="M9 20H5.6A1.6 1.6 0 0 1 4 18.4V15M15 20h3.4a1.6 1.6 0 0 0 1.6-1.6V15"/></svg>',
    "fullscreen_exit": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none"'
                       ' stroke="{c}" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">'
                       '<path d="M4 8.6h4.6V4M20 8.6h-4.6V4M4 15.4h4.6V20M20 15.4h-4.6V20"/></svg>',

    # —— 其它（搜索 / 编辑 / 调色盘） ——
    "search": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none"'
              ' stroke="{c}" stroke-width="1.9" stroke-linecap="round">'
              '<circle cx="10.8" cy="10.8" r="5.6"/><path d="M15 15l4.4 4.4"/></svg>',
    "edit": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none"'
            ' stroke="{c}" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">'
            '<path d="M4.8 19.2h3.4L19 8.4a2.4 2.4 0 0 0-3.4-3.4L4.8 15.8z"/>'
            '<path d="M14.4 6.6l3 3"/></svg>',
    "palette": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none"'
               ' stroke="{c}" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">'
               '<path d="M12 3.6a8.4 8.4 0 1 0 3.6 16 2 2 0 0 0-.9-3.8h-1.4a1.8 1.8 0 0 1'
               ' 0-3.6h3.9A3.2 3.2 0 0 0 20.4 9c0-3-3.8-5.4-8.4-5.4z"/>'
               '<circle cx="8.4" cy="9.6" r="1.1" fill="{c}" stroke="none"/>'
               '<circle cx="12.4" cy="7.6" r="1.1" fill="{c}" stroke="none"/></svg>',

    # —— 列表排序（替代原来的 ↑ / ↓ 文本） ——
    "arrow_up": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none"'
                ' stroke="{c}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
                '<path d="M12 19V5.4"/><path d="M6.2 11.2 12 5.4l5.8 5.8"/></svg>',
    "arrow_down": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none"'
                  ' stroke="{c}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
                  '<path d="M12 5v13.6"/><path d="M6.2 12.8 12 18.6l5.8-5.8"/></svg>',

    # —— 状态圆点（插件管理器列表用，替代 ● ◐ ○ 文本） ——
    "dot": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">'
           '<circle cx="12" cy="12" r="6.4" fill="{c}"/></svg>',
    "dot_hollow": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none"'
                  ' stroke="{c}" stroke-width="2.2">'
                  '<circle cx="12" cy="12" r="5.6"/></svg>',
}

#: 简写别名（避免调用方记错名字）
_ALIASES = {
    "volume": "volume_high",
    "speaker": "volume_high",
    "mute": "volume_mute",
    "repeat": "repeat_all",
    "fullscreen": "fullscreen_enter",
    "pencil": "edit",
    "settings": "palette",
}

#: 深色/浅色主题下"激活态"复用同一批图标，只是换颜色
ACTIVE_STATE_ICONS = {
    "shuffle": "shuffle",
    "loop_none": "repeat_off",
    "loop_single": "repeat_one",
    "loop_all": "repeat_all",
    "loop_group": "group",
}


def icon_names() -> list[str]:
    """所有可用图标名（不含别名）"""
    return sorted(ICONS)


def has_icon(name: str) -> bool:
    return _resolve(name) in ICONS


def _resolve(name: str) -> str:
    return _ALIASES.get(name, name)


def svg_source(name: str, color: str) -> str:
    """取替换过颜色的 SVG 源码（未知图标回退为 edit，便于发现漏配）"""
    key = _resolve(name)
    template = ICONS.get(key) or ICONS["edit"]
    return template.replace("{c}", color)


@lru_cache(maxsize=1024)
def make_pixmap(name: str, color: str, size: int = 18, dpr: float = 1.0):
    """把图标渲染成 QPixmap（按 DPR 渲染物理像素，HiDPI 下不糊）"""
    from PyQt6.QtCore import QByteArray, QRectF, Qt
    from PyQt6.QtGui import QPainter, QPixmap
    from PyQt6.QtSvg import QSvgRenderer

    dpr = float(dpr) if dpr and dpr > 0 else 1.0
    px = max(1, int(round(size * dpr)))
    pixmap = QPixmap(px, px)
    pixmap.fill(Qt.GlobalColor.transparent)

    renderer = QSvgRenderer(QByteArray(svg_source(name, color).encode("utf-8")))
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
    renderer.render(painter, QRectF(0, 0, px, px))
    painter.end()

    pixmap.setDevicePixelRatio(dpr)
    return pixmap


@lru_cache(maxsize=1024)
def make_icon(name: str, color: str, size: int = 18, dpr: float = 1.0):
    """由内联 SVG 生成 QIcon（自动带 Disabled 半透明变体）"""
    from PyQt6.QtGui import QIcon, QPixmap, QPainter

    icon = QIcon()
    icon.addPixmap(make_pixmap(name, color, size, dpr), QIcon.Mode.Normal, QIcon.State.Off)

    # 禁用态：同一颜色降低不透明度，避免浅色主题下看起来"还能点"
    disabled = QPixmap(make_pixmap(name, color, size, dpr))
    painter = QPainter(disabled)
    painter.setOpacity(0.35)
    painter.drawPixmap(0, 0, disabled)
    painter.end()
    disabled.setDevicePixelRatio(dpr)
    icon.addPixmap(disabled, QIcon.Mode.Disabled, QIcon.State.Off)
    return icon


def clear_cache() -> None:
    """清空渲染缓存（主题切换若需要强制重建时调用）"""
    make_pixmap.cache_clear()
    make_icon.cache_clear()
