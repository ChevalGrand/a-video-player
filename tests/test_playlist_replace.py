"""播放列表「替换视频」的测试

- `PlaylistModel.replace_item`：保留组/快捷键/当前标记，重置标题/时长/轨道偏好，
  书签是否保留由 `keep_bookmarks` 决定（UI 层按「新旧时长是否相同」传参）
- `durations_match`：容差判定，任一未知一律判为不同
- `core.media_probe`：真实 libmpv 探测。**放在子进程里跑** —— 本机在 pytest
  进程内加载 libmpv 会在退出时触发致命异常（同 PyQt6 的老问题），子进程隔离后
  既验证真实行为，又不污染测试进程。
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from core.media_probe import DURATION_TOLERANCE, durations_match
from core.playlist.playlist_model import PlaylistItem, PlaylistModel

ROOT = Path(__file__).resolve().parent.parent


# --------------------------------------------------------------------------- #
# 模型层（纯逻辑）
# --------------------------------------------------------------------------- #

def _model_with_two_items() -> tuple[PlaylistModel, list[PlaylistItem]]:
    model = PlaylistModel()
    model.add_multiple([r"C:\v\a.mp4", r"C:\v\b.mp4"])
    return model, model.items


def test_replace_item_keeps_group_and_shortcut():
    """替换后组与快捷键跟着条目走（按条目而不是按文件记忆）"""
    model, items = _model_with_two_items()
    item = items[0]
    item.group = "第一章"
    item.shortcut = "F1"

    assert model.replace_item(0, r"C:\v\c.mkv")

    assert item.file_path == r"C:\v\c.mkv"
    assert item.title == "c.mkv"
    assert item.group == "第一章"
    assert item.shortcut == "F1"
    assert model.items[1].file_path == r"C:\v\b.mp4"   # 其他条目不受影响


def test_replace_item_resets_per_file_state():
    """时长与轨道偏好属于旧文件，替换后必须重置"""
    model, items = _model_with_two_items()
    item = items[0]
    item.duration = 12345
    item.audio_track = 3
    item.subtitle_track = -1

    assert model.replace_item(0, r"C:\v\c.mkv")

    assert item.duration == 0
    assert item.audio_track == 0
    assert item.subtitle_track == 0


def test_replace_item_drops_bookmarks_by_default():
    """时长不同/未知时不继承书签（避免把旧视频的时间点套到新视频上）"""
    model, items = _model_with_two_items()
    item = items[0]
    item.bookmarks = [{"name": "名场面", "position_ms": 5000, "category": ""}]

    assert model.replace_item(0, r"C:\v\c.mkv", keep_bookmarks=False)

    assert item.bookmarks == []


def test_replace_item_can_keep_bookmarks():
    """时长相同则由调用方传入 keep_bookmarks=True"""
    model, items = _model_with_two_items()
    item = items[0]
    bookmarks = [{"name": "名场面", "position_ms": 5000, "category": ""}]
    item.bookmarks = list(bookmarks)

    assert model.replace_item(0, r"C:\v\c.mkv", keep_bookmarks=True)

    assert item.bookmarks == bookmarks


def test_replace_item_keeps_current_flag():
    """正在播放的条目被替换后仍然是当前项"""
    model, items = _model_with_two_items()
    model.current_index = 1
    assert items[1].is_current

    assert model.replace_item(1, r"C:\v\d.mp4")

    assert model.current_index == 1
    assert model.items[1].is_current
    assert model.items[1].file_path == r"C:\v\d.mp4"


def test_replace_item_rejects_bad_index():
    model, _ = _model_with_two_items()
    assert model.replace_item(-1, r"C:\v\c.mkv") is False
    assert model.replace_item(2, r"C:\v\c.mkv") is False


# --------------------------------------------------------------------------- #
# 时长比较（纯逻辑）
# --------------------------------------------------------------------------- #

def test_durations_match_tolerance():
    assert durations_match(10.0, 10.0)
    assert durations_match(10.0, 10.0 + DURATION_TOLERANCE * 0.9)
    assert not durations_match(10.0, 10.0 + DURATION_TOLERANCE * 2)
    assert not durations_match(None, 10.0)
    assert not durations_match(10.0, None)
    assert not durations_match(None, None)


# --------------------------------------------------------------------------- #
# 真实探测（子进程隔离；样片取自当前播放列表，缺失则跳过）
# --------------------------------------------------------------------------- #

_PROBE_SCRIPT = r"""
import json, sys
from core.media_probe import probe_duration, shutdown_probe

sample, junk = sys.argv[1], sys.argv[2]
result = {
    "missing": probe_duration(r"C:\definitely\not\here.mp4"),
    "junk": probe_duration(junk, timeout=1.0),
    "sample": probe_duration(sample),
    "sample_again": probe_duration(sample),
}
shutdown_probe()
print(json.dumps(result))
"""


def _local_samples(limit: int = 1) -> list[Path]:
    """从当前播放列表里取本地存在的样片（不把个人路径写进仓库）"""
    playlist = ROOT / "data" / "playlist.json"
    if not playlist.is_file():
        return []
    try:
        data = json.loads(playlist.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    paths = [Path(raw["path"]) for raw in data.get("items", [])
             if isinstance(raw, dict) and raw.get("path")]
    return [path for path in paths if path.is_file()][:limit]


needs_sample = pytest.mark.skipif(not _local_samples(),
                                  reason="本地没有可用样片（data/playlist.json）")


@needs_sample
def test_probe_duration_real_file(tmp_path):
    """真实探测：有效文件拿到时长且可重复；无效文件返回 None"""
    sample = _local_samples()[0]
    junk = tmp_path / "not_a_video.mp4"
    junk.write_bytes(b"not a video at all")

    completed = subprocess.run(
        [sys.executable, "-X", "utf8", "-c", _PROBE_SCRIPT, str(sample), str(junk)],
        cwd=str(ROOT), capture_output=True, text=True, timeout=180,
    )
    assert completed.returncode == 0, completed.stderr
    result = json.loads(completed.stdout.strip().splitlines()[-1])

    assert result["missing"] is None
    assert result["junk"] is None
    assert result["sample"] is not None and result["sample"] > 0
    # 复用同一探针实例再测一次，结果必须一致（不能读到上一个文件的时长）
    assert result["sample_again"] == pytest.approx(result["sample"], abs=0.01)
