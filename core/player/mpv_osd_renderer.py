"""MPV OSD 渲染器 - 使用 ASS 叠加层实现自定义 OSD"""

import re
import time
import logging
from PyQt6.QtCore import QTimer

_log = logging.getLogger("vpp.osd_renderer")


class MPVOSDRenderer:
    """MPV OSD 渲染器
    
    使用 MPV 的 ASS 叠加层功能在视频上显示自定义 OSD，
    支持多个独立 OSD、自定义位置、字体、颜色。
    """
    
    def __init__(self, mpv_player, font_family: str = "Microsoft YaHei"):
        """初始化
        
        Args:
            mpv_player: MPV MediaPlayer 实例
            font_family: ASS 字体族名称
        """
        self._player = mpv_player
        self._font_family = font_family
        self._overlays: dict[int, dict] = {}  # overlay_id -> config
        self._expire_times: dict[int, float] = {}  # overlay_id -> expire_time
        self._next_id = 1
        
        # 清理定时器
        self._cleanup_timer = QTimer()
        self._cleanup_timer.timeout.connect(self._cleanup_expired)
        self._cleanup_timer.start(100)  # 每100ms检查一次
    
    def show_text(self, text: str,
                  x: int = 10, y: int = 10,
                  font_size: int = 24,
                  color: str = "#FFFFFF",
                  bg_color: str = "rgba(0, 0, 0, 150)",
                  bold: bool = True,
                  duration: int = 2000) -> int:
        """显示文本 OSD
        
        Args:
            text: 显示文本
            x: x 坐标（像素）
            y: y 坐标（像素）
            font_size: 字体大小
            color: 文字颜色（十六进制）
            bg_color: 背景颜色（十六进制或 rgba）
            duration: 显示时长（毫秒），0 表示永久显示
        
        Returns:
            overlay ID
        """
        overlay_id = self._next_id
        self._next_id += 1
        
        # 构建 ASS 数据
        ass_data = self._build_ass_data(text, x, y, font_size, color, bg_color, bold)
        
        # 显示叠加层
        self._show_overlay(overlay_id, ass_data)
        
        # 保存配置
        self._overlays[overlay_id] = {
            'text': text,
            'x': x, 'y': y,
            'font_size': font_size,
            'color': color,
            'bg_color': bg_color,
            'bold': bold,
            'ass_data': ass_data
        }
        
        # 设置过期时间
        if duration > 0:
            self._expire_times[overlay_id] = time.time() + duration / 1000.0
        
        return overlay_id
    
    def update_text(self, overlay_id: int, text: str):
        """更新 OSD 文本"""
        if overlay_id not in self._overlays:
            return
        
        config = self._overlays[overlay_id]
        config['text'] = text
        
        # 重新构建 ASS 数据
        ass_data = self._build_ass_data(
            text, config['x'], config['y'],
            config['font_size'], config['color'],
            config.get('bg_color', ''),
            config.get('bold', True)
        )

        # 更新叠加层
        self._show_overlay(overlay_id, ass_data)
        config['ass_data'] = ass_data
    
    def remove_overlay(self, overlay_id: int):
        """移除叠加层"""
        if overlay_id in self._overlays:
            try:
                self._player.command('osd_overlay', 
                                    id=overlay_id, 
                                    data='', 
                                    format='ass-events')
            except Exception as e:
                _log.error("MPV osd_overlay remove error: %s", e)
            
            del self._overlays[overlay_id]
            if overlay_id in self._expire_times:
                del self._expire_times[overlay_id]
    
    def clear_all(self):
        """清除所有叠加层"""
        for overlay_id in list(self._overlays.keys()):
            self.remove_overlay(overlay_id)
    
    def _show_overlay(self, overlay_id: int, ass_data: str):
        """显示叠加层"""
        try:
            self._player.command('osd_overlay', 
                                id=overlay_id, 
                                data=ass_data, 
                                res_x=1920, 
                                res_y=1080, 
                                z=0, 
                                format='ass-events')
        except Exception as e:
            _log.error("MPV osd_overlay error: %s", e)
    
    def _build_ass_data(self, text: str, x: int, y: int,
                        font_size: int, color: str, bg_color: str = "",
                        bold: bool = True) -> str:
        """构建 ASS 事件内容
        
        MPV osd_overlay 命令使用 format='ass-events' 时，
        期望的是纯 ASS 事件内容（样式+文本），不需要 Dialogue 前缀。
        
        对 ASS 控制序列（\\N \\n \\h）做白名单保护，避免被转义破坏。
        """
        # 转换颜色格式
        ass_color = self._convert_color(color)
        
        # 保护 ASS 控制序列（\N 硬换行、\n 软换行、\h 硬空格）
        # 用 null 占位符替换，转义后再还原
        ass_seqs = ['\\N', '\\n', '\\h']
        placeholders = {}
        for i, seq in enumerate(ass_seqs):
            ph = f'\x00A{i}\x00'
            placeholders[ph] = seq
            text = text.replace(seq, ph)
        
        # 转义文本内容中的特殊字符
        escaped_text = text.replace('\\', '\\\\')
        escaped_text = escaped_text.replace('{', '\\{')
        escaped_text = escaped_text.replace('}', '\\}')
        
        # 还原 ASS 控制序列（占位符不含反斜杠，不会被上面的转义影响）
        for ph, seq in placeholders.items():
            escaped_text = escaped_text.replace(ph, seq)
        
        # 粗体控制
        bold_tag = "\\b1" if bold else "\\b0"
        
        # 背景控制（border 模拟描边背景）
        bg_tag = ""
        if bg_color:
            ass_bg = self._convert_color(bg_color)
            bg_tag = f"\\bord2\\shad0\\3c{ass_bg}"
        
        # 构建 ASS 事件内容
        return f"{{\\pos({x},{y})\\fn{self._font_family}\\fs{font_size}\\c{ass_color}{bold_tag}{bg_tag}}}{escaped_text}"
    
    def _convert_color(self, hex_color: str) -> str:
        """转换颜色格式为 ASS 格式
        
        ASS 颜色格式: &HAABBGGRR (Alpha, Blue, Green, Red)
        
        支持:
        - 6 位十六进制 #RRGGBB
        - 8 位十六进制 #AARRGGBB
        - rgba(r, g, b, a) 其中 a 为 0-255 或 0.0-1.0
        - 常见命名颜色（white/black 等）
        """
        if not hex_color:
            return "&H00FFFFFF"
        
        s = hex_color.strip()
        
        # rgba(r, g, b, a) 格式
        m = re.match(r'rgba\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*([\d.]+)\s*\)', s)
        if m:
            r, g, b = int(m.group(1)), int(m.group(2)), int(m.group(3))
            a_f = float(m.group(4))
            # a 可能是 0-255 或 0.0-1.0，归一化到 0-255
            a = int(a_f) if a_f > 1 else int(a_f * 255)
            return f"&H{a:02X}{b:02X}{g:02X}{r:02X}"
        
        # rgb(r, g, b) 格式（不透明）
        m = re.match(r'rgb\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\)', s)
        if m:
            r, g, b = int(m.group(1)), int(m.group(2)), int(m.group(3))
            return f"&H00{b:02X}{g:02X}{r:02X}"
        
        # 命名颜色 fallback
        named = {
            "white": "&H00FFFFFF",
            "black": "&H00000000",
            "red": "&H000000FF",
            "green": "&H0000FF00",
            "blue": "&H00FF0000",
            "yellow": "&H0000FFFF",
            "cyan": "&H00FFFF00",
            "magenta": "&H00FF00FF",
        }
        if s.lower() in named:
            return named[s.lower()]
        
        # 十六进制格式
        s = s.lstrip('#')
        if len(s) == 6:
            r = s[0:2]
            g = s[2:4]
            b = s[4:6]
            return f"&H00{b}{g}{r}"
        elif len(s) == 8:
            a = s[0:2]
            r = s[2:4]
            g = s[4:6]
            b = s[6:8]
            return f"&H{a}{b}{g}{r}"
        return "&H00FFFFFF"
    
    def _cleanup_expired(self):
        """清理过期的叠加层"""
        current_time = time.time()
        expired = [
            oid for oid, expire_time in self._expire_times.items()
            if current_time >= expire_time
        ]
        for oid in expired:
            self.remove_overlay(oid)
