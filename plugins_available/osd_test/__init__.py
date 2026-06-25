"""OSD 样式测试插件 - 测试 ASS OSD 的各种样式"""

import logging
from PyQt6.QtCore import QTimer

from plugins.plugin_base import PluginBase, PluginInfo
from plugins.plugin_api import PlayerAPI

_log = logging.getLogger("plugin.osd_test")


class Plugin(PluginBase):
    """OSD 样式测试插件"""
    
    @property
    def info(self) -> PluginInfo:
        return PluginInfo(
            name="osd_test",
            version="1.0.0",
            author="VideoPlayerPro",
            description="OSD 样式测试插件 - 测试 ASS OSD 的各种样式",
        )
    
    def on_load(self, api: PlayerAPI) -> bool:
        """插件加载时调用"""
        self._api = api
        self._overlay_ids = []
        
        # 添加菜单项
        act = api.add_menu_item("tools", "OSD 样式测试", self._run_tests)
        self.register_action(act)
        act2 = api.add_menu_item("tools", "清除测试 OSD", self._clear_all_osd)
        self.register_action(act2)
        
        _log.info("plugin loaded")
        return True
    
    def on_unload(self):
        """插件卸载时调用"""
        self._clear_all_osd()
    
    def _clear_all_osd(self):
        """清除所有 OSD"""
        for oid in self._overlay_ids:
            try:
                self._api.remove_ass_osd(oid)
            except Exception:
                pass
        self._overlay_ids = []
    
    def _add_osd(self, text: str, x: int, y: int, 
                 font_size: int = 20, color: str = "#FFFFFF",
                 duration: int = 3000) -> int:
        """添加 OSD 并记录 ID"""
        oid = self._api.show_ass_osd(
            text=text, x=x, y=y,
            font_size=font_size, color=color,
            duration=duration
        )
        if oid:
            self._overlay_ids.append(oid)
        return oid
    
    def _run_tests(self):
        """运行所有测试"""
        self._clear_all_osd()
        
        _log.info("starting tests...")
        
        # 测试 1: 基础样式
        self._test_basic_styles()
        
        # 测试 2: 高级样式
        self._test_advanced_styles()
        
        # 测试 3: 位置测试
        self._test_positions()
        
        # 测试 4: 多行文本
        self._test_multiline()
        
        _log.info("tests completed")
    
    def _test_basic_styles(self):
        """测试基础样式"""
        _log.info("testing basic styles...")
        
        # 1.1 字体测试 - Arial
        self._add_osd(
            "Arial 字体测试",
            x=50, y=30, font_size=20, color="#FFFFFF",
            duration=5000
        )
        
        # 1.2 字体大小测试
        self._add_osd(
            "小字 (12px)",
            x=50, y=70, font_size=12, color="#FFFFFF",
            duration=5000
        )
        self._add_osd(
            "中字 (20px)",
            x=50, y=100, font_size=20, color="#FFFFFF",
            duration=5000
        )
        self._add_osd(
            "大字 (32px)",
            x=50, y=140, font_size=32, color="#FFFFFF",
            duration=5000
        )
        
        # 1.3 颜色测试
        self._add_osd(
            "白色文字",
            x=50, y=200, font_size=20, color="#FFFFFF",
            duration=5000
        )
        self._add_osd(
            "红色文字",
            x=50, y=230, font_size=20, color="#FF0000",
            duration=5000
        )
        self._add_osd(
            "蓝色文字",
            x=50, y=260, font_size=20, color="#0000FF",
            duration=5000
        )
        self._add_osd(
            "黄色文字",
            x=50, y=290, font_size=20, color="#FFFF00",
            duration=5000
        )
    
    def _test_advanced_styles(self):
        """测试高级样式"""
        _log.info("testing advanced styles...")
        
        # 注意：当前 API 不支持所有 ASS 样式
        # 这里测试基本的颜色和大小
        
        # 2.1 不同颜色组合
        self._add_osd(
            "青色文字",
            x=400, y=30, font_size=20, color="#00FFFF",
            duration=5000
        )
        self._add_osd(
            "品红文字",
            x=400, y=60, font_size=20, color="#FF00FF",
            duration=5000
        )
        self._add_osd(
            "橙色文字",
            x=400, y=90, font_size=20, color="#FFA500",
            duration=5000
        )
        
        # 2.2 大小组合
        self._add_osd(
            "超大字 (48px)",
            x=400, y=140, font_size=48, color="#FFFFFF",
            duration=5000
        )
        self._add_osd(
            "超小字 (10px)",
            x=400, y=200, font_size=10, color="#FFFFFF",
            duration=5000
        )
    
    def _test_positions(self):
        """测试位置"""
        _log.info("testing positions...")
        
        # 3.1 四个角落
        self._add_osd(
            "左上角 (50, 30)",
            x=50, y=30, font_size=16, color="#FFFFFF",
            duration=8000
        )
        self._add_osd(
            "右上角 (1870, 30)",
            x=1870, y=30, font_size=16, color="#FFFFFF",
            duration=8000
        )
        self._add_osd(
            "左下角 (50, 1050)",
            x=50, y=1050, font_size=16, color="#FFFFFF",
            duration=8000
        )
        self._add_osd(
            "右下角 (1870, 1050)",
            x=1870, y=1050, font_size=16, color="#FFFFFF",
            duration=8000
        )
        
        # 3.2 中央
        self._add_osd(
            "正中央 (960, 540)",
            x=960, y=540, font_size=24, color="#FFFF00",
            duration=8000
        )
    
    def _test_multiline(self):
        """测试多行文本"""
        _log.info("testing multiline...")
        
        # 4.1 多行文本
        self._add_osd(
            "第一行\\N第二行\\N第三行",
            x=50, y=300, font_size=20, color="#FFFFFF",
            duration=5000
        )
        
        # 4.2 长文本
        self._add_osd(
            "这是一段很长的文本，用于测试 OSD 显示长文本的效果",
            x=50, y=380, font_size=16, color="#FFFFFF",
            duration=5000
        )
        
        # 4.3 特殊字符
        self._add_osd(
            "特殊字符: !@#$%^&*()_+-=[]{}|;':\",./<>?",
            x=50, y=420, font_size=16, color="#FFFFFF",
            duration=5000
        )
