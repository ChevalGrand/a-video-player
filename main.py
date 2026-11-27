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

#: 打包自检要能导入的模块。延迟导入（PEP 562 ``__getattr__``）/ 动态导入 Nuitka
#: 静态分析看不见，必须由 build.bat 的 ``--include-module`` 显式声明；漏了会导致
#: 双击 exe 直接闪退（无窗口、任务管理器也看不到进程）。
SELFTEST_MODULES = (
    "core.config",
    "core.logger",
    "core.player.mpv_player",
    "core.player.playback_state",
    "eventbus.event_bus",
    "plugins.plugin_manager",
    "ui.main_window",
)


def selftest() -> int:
    """打包自检：只做导入、不建窗口，供 build.bat 确认 exe 能启动"""
    from importlib import import_module

    failed = []
    for name in SELFTEST_MODULES:
        try:
            import_module(name)
        except Exception as exc:  # noqa: BLE001 - 自检要把所有失败都列出来
            failed.append(f"{name}: {exc!r}")
    for line in failed:
        print(f"[selftest] FAIL {line}", file=sys.stderr)
    if failed:
        return 1
    print(f"[selftest] OK ({len(SELFTEST_MODULES)} modules)")
    return 0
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
    if "--selftest" in sys.argv[1:]:
        raise SystemExit(selftest())
    main()
