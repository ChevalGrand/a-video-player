"""主题管理"""

from enum import Enum, auto


class Theme(Enum):
    """主题类型"""
    DARK = auto()
    LIGHT = auto()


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
    padding: 8px;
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
"""


def get_theme_style(theme: Theme) -> str:
    """获取主题样式"""
    if theme == Theme.DARK:
        return DARK_STYLE
    return ""
