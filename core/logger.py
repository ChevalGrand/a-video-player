"""日志系统"""

import logging
from pathlib import Path
from typing import Optional, Union

_loggers: dict = {}
_initialized = False


def init_logging(config=None):
    """初始化日志系统"""
    global _initialized
    if _initialized:
        return
    _initialized = True

    log_level = "INFO"
    log_file = "data/player.log"

    if config is not None:
        log_level = config.get("developer.log_level", "info").upper()
        log_file = config.get("developer.log_file", "data/player.log")

    root = logging.getLogger("vpp")
    root.setLevel(getattr(logging, log_level, logging.INFO))

    # 文件处理器（所有级别）
    log_path = Path(log_file)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    fh = logging.FileHandler(log_path, encoding="utf-8")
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
    """获取模块日志器"""
    if name not in _loggers:
        _loggers[name] = logging.getLogger(f"vpp.{name}")
    return _loggers[name]
