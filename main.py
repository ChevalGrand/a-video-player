"""Video Player Pro - 应用入口"""

import sys
import os
from pathlib import Path

# 添加项目根目录到路径
if getattr(sys, 'frozen', False):
    project_root = Path(sys.executable).parent
else:
    project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

from PyQt6.QtWidgets import QApplication
from PyQt6.QtCore import Qt

from ui.main_window import MainWindow
from core.config import get_config
from core.logger import init_logging, shutdown_logging


def main():
    """主函数"""
    # 设置工作目录
    os.chdir(project_root)
    
    # 创建数据目录
    os.makedirs("data", exist_ok=True)
    os.makedirs("data/thumbnails", exist_ok=True)
    os.makedirs("data/plugins", exist_ok=True)
    os.makedirs("screenshots", exist_ok=True)
    
    # 创建应用
    app = QApplication(sys.argv)
    app.setApplicationName("Video Player Pro")
    app.setApplicationVersion("1.0.0")
    app.setOrganizationName("VideoPlayerPro")
    
    # 高DPI支持
    app.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    
    # 加载配置
    config = get_config()
    
    # 初始化日志系统
    init_logging(config)
    
    # 创建主窗口
    window = MainWindow()
    window.show()
    
    # 处理命令行参数
    if len(sys.argv) > 1:
        file_path = sys.argv[1]
        if os.path.exists(file_path):
            window._open_and_play(file_path)
    
    # 运行应用
    exit_code = app.exec()
    shutdown_logging()
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
