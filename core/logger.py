"""日志系统"""

import logging
import threading
from logging.handlers import RotatingFileHandler
from pathlib import Path

_initialized = False
_init_lock = threading.Lock()

# 有效的 logging 级别名
_VALID_LEVELS = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL", "NOTSET"}


def init_logging(config=None):
    """初始化日志系统（线程安全，可重复调用）"""
    global _initialized
    with _init_lock:
        if _initialized:
            return
        _initialized = True

        log_level = "INFO"
        log_file = "data/player.log"

        if config is not None:
            log_level = config.get("developer.log_level", "info").upper()
            log_file = config.get("developer.log_file", "data/player.log")

        # 校验 log_level（8.3）
        if log_level not in _VALID_LEVELS:
            logging.getLogger("vpp").warning(
                "无效的 log_level '%s'，回退到 INFO", log_level)
            log_level = "INFO"

        root = logging.getLogger("vpp")
        root.setLevel(getattr(logging, log_level, logging.INFO))

        # 清理已有 handler，防止重复添加（8.2）
        for h in list(root.handlers):
            root.removeHandler(h)

        # 文件处理器 - 轮转，2MB × 3 份（2.3）
        log_path = Path(log_file)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        fh = RotatingFileHandler(
            log_path, maxBytes=2 * 1024 * 1024, backupCount=3, encoding="utf-8"
        )
        fh.setLevel(logging.DEBUG)
        fh.setFormatter(logging.Formatter(
            "%(asctime)s [%(levelname)-7s] %(name)s: %(message)s",
            datefmt="%H:%M:%S"
        ))
        root.addHandler(fh)

        # 控制台处理器（仅 WARNING 及以上，避免污染界面）
        ch = logging.StreamHandler()
        ch.setLevel(logging.WARNING)
        ch.setFormatter(logging.Formatter("[%(levelname)s] %(name)s: %(message)s"))
        root.addHandler(ch)


def get_logger(name: str) -> logging.Logger:
    """获取模块日志器
    
    直接使用 logging.getLogger（内部已缓存且线程安全），
    不再维护自定义缓存（8.1）。
    """
    return logging.getLogger(f"vpp.{name}")


def shutdown_logging():
    """关闭日志系统，flush 并关闭所有 handler"""
    logging.shutdown()
