"""通用工具函数"""

import os
from pathlib import Path

from core.logger import get_logger

_log = get_logger("utils")


def atomic_write_text(path, content: str, encoding: str = "utf-8") -> None:
    """原子写入文本文件

    先写入临时文件，再 os.replace 原子替换目标文件，
    避免写入过程中崩溃导致文件损坏。

    Args:
        path: 目标文件路径（str/Path）
        content: 文本内容
        encoding: 编码，默认 utf-8
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    try:
        with open(tmp, "w", encoding=encoding) as f:
            f.write(content)
        os.replace(tmp, path)
    except Exception:
        # 失败时清理临时文件
        try:
            if tmp.exists():
                tmp.unlink()
        except Exception:
            pass
        raise


def atomic_write_bytes(path, content: bytes) -> None:
    """原子写入二进制文件

    Args:
        path: 目标文件路径（str/Path）
        content: 二进制内容
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    try:
        with open(tmp, "wb") as f:
            f.write(content)
        os.replace(tmp, path)
    except Exception:
        try:
            if tmp.exists():
                tmp.unlink()
        except Exception:
            pass
        raise


def safe_path_hash(path: str, length: int = 16) -> str:
    """对文件路径规范化并取哈希，用于生成无碰撞的文件名

    对路径做 normcase + normpath 规范化后取 sha1 哈希，
    避免不同目录下同名文件互相覆盖。

    Args:
        path: 原始路径
        length: 哈希保留长度，默认 16

    Returns:
        哈希字符串
    """
    import hashlib
    norm = os.path.normcase(os.path.normpath(path))
    return hashlib.sha1(norm.encode("utf-8")).hexdigest()[:length]
