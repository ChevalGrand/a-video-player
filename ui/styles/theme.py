"""主题管理"""

from dataclasses import dataclass
from enum import Enum, auto


class Theme(Enum):
    """主题类型"""
    DARK = auto()
    LIGHT = auto()


@dataclass(frozen=True)
class Palette:
    """主题调色板（图标着色与 QSS 共用同一份 token）"""

    name: str
    icon: str          # 图标默认色
    icon_muted: str    # 次要图标 / 未激活
    icon_on_accent: str  # 强调底色上的图标色
    accent: str        # 强调色（选中、激活）


PALETTES: dict["Theme", Palette] = {
    Theme.DARK: Palette(name="dark", icon="#e6e6e6", icon_muted="#9a9a9a",
                        icon_on_accent="#ffffff", accent="#0078d4"),
    Theme.LIGHT: Palette(name="light", icon="#333333", icon_muted="#777777",
                         icon_on_accent="#ffffff", accent="#0078d4"),
}


def get_palette(theme: "Theme") -> Palette:
    """获取主题调色板（非法值回退深色）"""
    return PALETTES.get(theme, PALETTES[Theme.DARK])


DARK_STYLE = """
QMainWindow {
    background-color: #1e1e1e;
}

QWidget {
    background-color: #2d2d2d;
    color: #ffffff;
    font-family: "Segoe UI", "Microsoft YaHei", sans-serif;
    font-size: 13px;
}

QPushButton {
    background-color: #3d3d3d;
    border: 1px solid #555555;
    border-radius: 4px;
    padding: 5px 10px;
}

QPushButton:hover {
    background-color: #4d4d4d;
    border-color: #0078d4;
}

QPushButton:pressed {
    background-color: #0078d4;
}

QPushButton:checked {
    background-color: #0078d4;
    border-color: #0078d4;
}

QSlider::groove:horizontal {
    border: none;
    height: 4px;
    background: #555555;
    border-radius: 2px;
}

QSlider::handle:horizontal {
    background: #0078d4;
    border: none;
    width: 14px;
    height: 14px;
    margin: -5px 0;
    border-radius: 7px;
}

QSlider::handle:horizontal:hover {
    background: #1a8cff;
}

QSlider::sub-page:horizontal {
    background: #0078d4;
    border-radius: 2px;
}

QListWidget {
    background-color: #252525;
    border: 1px solid #3d3d3d;
    border-radius: 4px;
    padding: 4px;
}

QListWidget::item {
    padding: 6px 8px;
    border-radius: 4px;
}

QListWidget::item:alternate {
    background-color: #2a2a2a;
}

QListWidget::item:selected {
    background-color: #0078d4;
}

QListWidget::item:hover {
    background-color: #3d3d3d;
}

QLabel {
    color: #ffffff;
}

QSplitter::handle {
    background-color: #3d3d3d;
    width: 2px;
}

QMenuBar {
    background-color: #2d2d2d;
    border-bottom: 1px solid #3d3d3d;
}

QMenuBar::item:selected {
    background-color: #3d3d3d;
}

QMenu {
    background-color: #2d2d2d;
    border: 1px solid #3d3d3d;
}

QMenu::item:selected {
    background-color: #0078d4;
}

QStatusBar {
    background-color: #252525;
    border-top: 1px solid #3d3d3d;
}

QDialog {
    background-color: #2d2d2d;
}

QLineEdit, QSpinBox, QComboBox {
    background-color: #3d3d3d;
    border: 1px solid #555555;
    border-radius: 4px;
    padding: 4px 8px;
}

QLineEdit:focus, QSpinBox:focus, QComboBox:focus {
    border-color: #0078d4;
}

QGroupBox {
    border: 1px solid #3d3d3d;
    border-radius: 4px;
    margin-top: 8px;
    padding-top: 16px;
}

QGroupBox::title {
    subcontrol-origin: margin;
    padding: 0 8px;
    color: #cccccc;
    font-weight: bold;
}

QTabWidget::pane {
    border: 1px solid #3d3d3d;
    background-color: #2d2d2d;
}

QTabBar::tab {
    background-color: #353535;
    border: 1px solid #3d3d3d;
    border-bottom: none;
    padding: 6px 16px;
    margin-right: 2px;
    border-top-left-radius: 4px;
    border-top-right-radius: 4px;
    color: #aaaaaa;
}

QTabBar::tab:selected {
    background-color: #2d2d2d;
    color: #ffffff;
}

QTabBar::tab:hover:!selected {
    background-color: #404040;
}

QTableWidget {
    background-color: #252525;
    border: 1px solid #3d3d3d;
    border-radius: 4px;
    gridline-color: #3d3d3d;
}

QTableWidget::item {
    padding: 4px 8px;
}

QTableWidget::item:selected {
    background-color: #0078d4;
}

QHeaderView::section {
    background-color: #353535;
    border: 1px solid #3d3d3d;
    padding: 4px 8px;
    font-weight: bold;
}

QScrollBar:horizontal {
    background: #2d2d2d;
    height: 10px;
    border-radius: 5px;
}

QScrollBar::handle:horizontal {
    background: #555555;
    border-radius: 5px;
    min-width: 30px;
}

QScrollBar:vertical {
    background: #2d2d2d;
    width: 10px;
    border-radius: 5px;
}

QScrollBar::handle:vertical {
    background: #555555;
    border-radius: 5px;
    min-height: 30px;
}

QScrollBar::add-line, QScrollBar::sub-line {
    height: 0px;
}

QCheckBox::indicator {
    width: 16px;
    height: 16px;
    border: 1px solid #555555;
    border-radius: 3px;
    background-color: #3d3d3d;
}

QCheckBox::indicator:checked {
    background-color: #0078d4;
    border-color: #0078d4;
}

QToolButton {
    background-color: #3d3d3d;
    border: 1px solid #505050;
    border-radius: 4px;
    padding: 4px 8px;
    color: #e0e0e0;
}

QToolButton:hover {
    background-color: #4d4d4d;
    border-color: #0078d4;
}

QToolButton::menu-indicator {
    image: none;
}
"""


LIGHT_STYLE = """
QMainWindow {
    background-color: #f0f0f0;
}

QWidget {
    background-color: #ffffff;
    color: #1a1a1a;
    font-family: "Segoe UI", "Microsoft YaHei", sans-serif;
    font-size: 13px;
}

QPushButton {
    background-color: #e0e0e0;
    border: 1px solid #c0c0c0;
    border-radius: 4px;
    padding: 5px 10px;
    color: #1a1a1a;
}

QPushButton:hover {
    background-color: #d0d0d0;
    border-color: #0078d4;
}

QPushButton:pressed {
    background-color: #0078d4;
    color: #ffffff;
}

QPushButton:checked {
    background-color: #0078d4;
    border-color: #0078d4;
    color: #ffffff;
}

QSlider::groove:horizontal {
    border: none;
    height: 4px;
    background: #c0c0c0;
    border-radius: 2px;
}

QSlider::handle:horizontal {
    background: #0078d4;
    border: none;
    width: 14px;
    height: 14px;
    margin: -5px 0;
    border-radius: 7px;
}

QSlider::handle:horizontal:hover {
    background: #005a9e;
}

QSlider::sub-page:horizontal {
    background: #0078d4;
    border-radius: 2px;
}

QListWidget {
    background-color: #fafafa;
    border: 1px solid #c0c0c0;
    border-radius: 4px;
    padding: 4px;
    color: #1a1a1a;
}

QListWidget::item {
    padding: 6px 8px;
    border-radius: 4px;
}

QListWidget::item:alternate {
    background-color: #f5f5f5;
}

QListWidget::item:selected {
    background-color: #0078d4;
    color: #ffffff;
}

QListWidget::item:hover {
    background-color: #e8e8e8;
}

QLabel {
    color: #1a1a1a;
}

QSplitter::handle {
    background-color: #c0c0c0;
    width: 2px;
}

QMenuBar {
    background-color: #f0f0f0;
    border-bottom: 1px solid #c0c0c0;
    color: #1a1a1a;
}

QMenuBar::item:selected {
    background-color: #e0e0e0;
}

QMenu {
    background-color: #ffffff;
    border: 1px solid #c0c0c0;
    color: #1a1a1a;
}

QMenu::item:selected {
    background-color: #0078d4;
    color: #ffffff;
}

QStatusBar {
    background-color: #f0f0f0;
    border-top: 1px solid #c0c0c0;
    color: #666666;
}

QDialog {
    background-color: #ffffff;
}

QLineEdit, QSpinBox, QComboBox {
    background-color: #ffffff;
    border: 1px solid #c0c0c0;
    border-radius: 4px;
    padding: 4px 8px;
    color: #1a1a1a;
}

QLineEdit:focus, QSpinBox:focus, QComboBox:focus {
    border-color: #0078d4;
}

QGroupBox {
    border: 1px solid #d0d0d0;
    border-radius: 4px;
    margin-top: 8px;
    padding-top: 16px;
    color: #1a1a1a;
}

QGroupBox::title {
    subcontrol-origin: margin;
    padding: 0 8px;
    color: #333333;
    font-weight: bold;
}

QTabWidget::pane {
    border: 1px solid #c0c0c0;
    background-color: #ffffff;
}

QTabBar::tab {
    background-color: #e8e8e8;
    border: 1px solid #c0c0c0;
    border-bottom: none;
    padding: 6px 16px;
    margin-right: 2px;
    border-top-left-radius: 4px;
    border-top-right-radius: 4px;
    color: #666666;
}

QTabBar::tab:selected {
    background-color: #ffffff;
    color: #1a1a1a;
}

QTabBar::tab:hover:!selected {
    background-color: #d0d0d0;
}

QTableWidget {
    background-color: #fafafa;
    border: 1px solid #c0c0c0;
    border-radius: 4px;
    gridline-color: #e0e0e0;
    color: #1a1a1a;
}

QTableWidget::item {
    padding: 4px 8px;
}

QTableWidget::item:selected {
    background-color: #0078d4;
    color: #ffffff;
}

QHeaderView::section {
    background-color: #e8e8e8;
    border: 1px solid #c0c0c0;
    padding: 4px 8px;
    font-weight: bold;
    color: #1a1a1a;
}

QScrollBar:horizontal {
    background: #f0f0f0;
    height: 10px;
    border-radius: 5px;
}

QScrollBar::handle:horizontal {
    background: #c0c0c0;
    border-radius: 5px;
    min-width: 30px;
}

QScrollBar::handle:horizontal:hover {
    background: #a0a0a0;
}

QScrollBar:vertical {
    background: #f0f0f0;
    width: 10px;
    border-radius: 5px;
}

QScrollBar::handle:vertical {
    background: #c0c0c0;
    border-radius: 5px;
    min-height: 30px;
}

QScrollBar::handle:vertical:hover {
    background: #a0a0a0;
}

QScrollBar::add-line, QScrollBar::sub-line {
    height: 0px;
}

QCheckBox::indicator {
    width: 16px;
    height: 16px;
    border: 1px solid #c0c0c0;
    border-radius: 3px;
    background-color: #ffffff;
}

QCheckBox::indicator:checked {
    background-color: #0078d4;
    border-color: #0078d4;
}

QToolButton {
    background-color: #e0e0e0;
    border: 1px solid #c0c0c0;
    border-radius: 4px;
    padding: 4px 8px;
    color: #1a1a1a;
}

QToolButton:hover {
    background-color: #d0d0d0;
    border-color: #0078d4;
}
"""


def get_theme_style(theme: Theme) -> str:
    """获取主题样式"""
    if theme == Theme.DARK:
        return DARK_STYLE
    return LIGHT_STYLE
