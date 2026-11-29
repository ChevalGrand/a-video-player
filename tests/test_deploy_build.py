"""`tools/deploy_build.py` 的测试 —— 保证「重新构建不丢旧版本 data」

背景：旧 `build.bat` 会 `rmdir /s /q dist` 再恢复 data，构建失败就永久丢数据。
新流程是「Nuitka 产出 staging → 镜像部署，用户数据只保护不覆盖」，
这里逐条锁住这个契约：纯函数单测 + 真实 robocopy 端到端回放。
"""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import deploy_build as db  # noqa: E402

WINDOWS_ONLY = pytest.mark.skipif(os.name != "nt" or not shutil.which("robocopy"),
                                  reason="需要 Windows robocopy")


# --------------------------------------------------------------------------- #
# 纯函数
# --------------------------------------------------------------------------- #

def test_protected_dirs_and_files():
    assert db.is_protected("data")
    assert db.is_protected("data/playlist.json")
    assert db.is_protected("data/thumbnails/01.jpg")
    assert db.is_protected("screenshots/shot.png")
    assert db.is_protected("build_backup/20260101_000000/data/plist.json")
    assert db.is_protected("config.toml")
    assert db.is_protected("player.log")
    assert db.is_protected("player.log.1")
    assert db.is_protected("config.toml.bak")


def test_program_files_are_not_protected():
    for name in ("main.exe", "qt6core.dll", "plugins_available/__init__.py",
                 "PyQt6/Qt6/bin/Qt6Core.dll", "data2/x.txt", "PyQt6/data/x.txt"):
        assert not db.is_protected(name), name


def test_robocopy_mirrors_but_excludes_user_data(tmp_path):
    staging, target = tmp_path / "staging", tmp_path / "target"
    args = db.robocopy_args(staging, target)

    assert args[:3] == ["robocopy", str(staging), str(target)]
    assert "/MIR" in args                      # 镜像：旧 dll 会被清掉
    assert "/L" not in args                    # 真部署不加演练开关
    assert "/PURGE" not in args

    excluded_dirs = args[args.index("/XD") + 1:args.index("/XF")]
    assert {Path(p).name for p in excluded_dirs} == set(db.PROTECTED_DIRS)
    # 绝对路径：不会误伤同名嵌套目录（例如某个依赖包自带的 data/）
    assert all(Path(p).is_absolute() and Path(p).parent == target for p in excluded_dirs)

    excluded_files = args[args.index("/XF") + 1:]
    # /XF 只能按文件名匹配（绝对路径实测无效），config.toml 因此在任意层级都被跳过
    assert "config.toml" in excluded_files
    assert {"*.log", "*.log.*", "*.bak"} <= set(excluded_files)


def test_nested_protected_files_detects_collisions(tmp_path):
    staging = tmp_path / "staging"
    (staging / "nested").mkdir(parents=True)
    (staging / "config.toml").write_text("x", encoding="utf-8")
    (staging / "nested" / "config.toml").write_text("x", encoding="utf-8")
    (staging / "main.exe").write_text("x", encoding="utf-8")
    assert db.nested_protected_files(staging) == ["nested/config.toml"]


def test_robocopy_dry_run_only_lists(tmp_path):
    args = db.robocopy_args(tmp_path / "s", tmp_path / "t", dry_run=True)
    assert "/L" in args
    assert "/NFL" not in args and "/NDL" not in args


def test_purge_unprotected_keeps_user_data(tmp_path):
    target = tmp_path / "target"
    (target / "data" / "thumbnails").mkdir(parents=True)
    (target / "data" / "playlist.json").write_text("{}", encoding="utf-8")
    (target / "screenshots").mkdir()
    (target / "config.toml").write_text("user", encoding="utf-8")
    (target / "player.log").write_text("log", encoding="utf-8")
    (target / "old").mkdir()
    (target / "old" / "stale.dll").write_text("x", encoding="utf-8")
    (target / "old.dll").write_text("x", encoding="utf-8")

    preview = db.purge_unprotected(target, dry_run=True)
    assert sorted(preview) == ["old", "old.dll"]
    assert (target / "old.dll").exists()          # 演练不删

    removed = db.purge_unprotected(target)
    assert sorted(removed) == ["old", "old.dll"]
    assert not (target / "old").exists()
    assert (target / "data" / "playlist.json").read_text(encoding="utf-8") == "{}"
    assert (target / "screenshots").is_dir()
    assert (target / "config.toml").read_text(encoding="utf-8") == "user"
    assert (target / "player.log").is_file()


def test_prune_backups_keeps_newest(tmp_path):
    root = tmp_path / "build_backup"
    for stamp in ("20260101_000000", "20260102_000000", "20260103_000000", "20260104_000000"):
        (root / stamp).mkdir(parents=True)
    pruned = db.prune_backups(root, keep=2)
    assert pruned == ["20260101_000000", "20260102_000000"]
    assert sorted(p.name for p in root.iterdir()) == ["20260103_000000", "20260104_000000"]


# --------------------------------------------------------------------------- #
# 真实 robocopy 端到端
#: robocopy 默认按「大小 + 修改时间（2s 容差）」判重，测试数据必须让新旧文件大小/时间
#: 都不同，否则会被判成「未变化」而跳过（真实构建不会出现这种情况）
_STAGING_TS = 2_000_000_000.0   # 2033：新构建产物
_INSTALL_TS = 1_600_000_000.0   # 2020：旧安装


def _write(path: Path, text: str, mtime: float) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    os.utime(path, (mtime, mtime))


def _make_staging(root: Path) -> Path:
    staging = root / "build_out" / "main.dist"
    (staging / "PyQt6").mkdir(parents=True)
    _write(staging / "main.exe", "new-exe-payload", _STAGING_TS)
    _write(staging / "qt6core.dll", "new-dll-payload", _STAGING_TS)
    _write(staging / "PyQt6" / "Qt6Core.dll", "new-qt", _STAGING_TS)
    _write(staging / "config.toml", "repo-default", _STAGING_TS)
    return staging


def _make_install(root: Path) -> Path:
    target = root / "dist" / "main.dist"
    (target / "data" / "thumbnails").mkdir(parents=True)
    (target / "screenshots").mkdir(parents=True)
    _write(target / "data" / "playlist.json", '{"items": 3}', _INSTALL_TS)
    (target / "data" / "bookmarks").mkdir()
    _write(target / "data" / "bookmarks" / "b1.json", '{"t": 12}', _INSTALL_TS)
    _write(target / "data" / "thumbnails" / "01.jpg", "img", _INSTALL_TS)
    _write(target / "screenshots" / "shot.png", "png", _INSTALL_TS)
    _write(target / "main.exe", "old-exe", _INSTALL_TS)
    _write(target / "qt6core.dll", "old-dll", _INSTALL_TS)
    _write(target / "old_only.dll", "stale", _INSTALL_TS)
    _write(target / "config.toml", "user-settings", _INSTALL_TS)
    _write(target / "player.log", "runtime log", _INSTALL_TS)
    return target


@WINDOWS_ONLY
def test_deploy_preserves_user_data(tmp_path):
    staging = _make_staging(tmp_path)
    target = _make_install(tmp_path)
    backup_root = tmp_path / "build_backup"

    code = db.deploy(staging, target, backup_root, skip_running_check=True)
    assert code == 0

    # 程序文件更新了，旧程序文件被清掉
    assert (target / "main.exe").read_text(encoding="utf-8") == "new-exe-payload"
    assert (target / "qt6core.dll").read_text(encoding="utf-8") == "new-dll-payload"
    assert (target / "PyQt6" / "Qt6Core.dll").is_file()
    assert not (target / "old_only.dll").exists()

    # 用户数据一个字节都没变
    assert (target / "data" / "playlist.json").read_text(encoding="utf-8") == '{"items": 3}'
    assert (target / "data" / "bookmarks" / "b1.json").read_text(encoding="utf-8") == '{"t": 12}'
    assert (target / "data" / "thumbnails" / "01.jpg").read_text(encoding="utf-8") == "img"
    assert (target / "screenshots" / "shot.png").read_text(encoding="utf-8") == "png"
    assert (target / "config.toml").read_text(encoding="utf-8") == "user-settings"
    assert (target / "player.log").read_text(encoding="utf-8") == "runtime log"

    # 部署前做了备份
    backups = [p for p in backup_root.iterdir() if p.is_dir()]
    assert len(backups) == 1
    assert (backups[0] / "data" / "playlist.json").is_file()
    assert (backups[0] / "config.toml").read_text(encoding="utf-8") == "user-settings"


@WINDOWS_ONLY
def test_deploy_is_repeatable(tmp_path):
    staging = _make_staging(tmp_path)
    target = _make_install(tmp_path)
    backup_root = tmp_path / "build_backup"

    assert db.deploy(staging, target, backup_root, skip_running_check=True) == 0
    # 第二次部署（程序文件已是最新）不应报错、也不应动用户数据
    assert db.deploy(staging, target, backup_root, skip_running_check=True) == 0
    assert (target / "data" / "playlist.json").read_text(encoding="utf-8") == '{"items": 3}'
    assert (target / "config.toml").read_text(encoding="utf-8") == "user-settings"


@WINDOWS_ONLY
def test_deploy_clean_keeps_user_data_and_seeds_config(tmp_path):
    staging = _make_staging(tmp_path)
    target = _make_install(tmp_path)
    (target / "config.toml").unlink()             # 模拟全新安装：没有用户配置
    backup_root = tmp_path / "build_backup"

    code = db.deploy(staging, target, backup_root, clean=True, skip_running_check=True)
    assert code == 0
    assert (target / "data" / "playlist.json").is_file()
    assert (target / "config.toml").read_text(encoding="utf-8") == "repo-default"


@WINDOWS_ONLY
def test_deploy_dry_run_touches_nothing(tmp_path):
    staging = _make_staging(tmp_path)
    target = _make_install(tmp_path)
    before = db.protected_snapshot(target)
    exe_before = (target / "main.exe").read_text(encoding="utf-8")
    backup_root = tmp_path / "build_backup"

    assert db.deploy(staging, target, backup_root, dry_run=True,
                     skip_running_check=True) == 0
    assert (target / "main.exe").read_text(encoding="utf-8") == exe_before
    assert (target / "old_only.dll").exists()
    assert db.protected_snapshot(target) == before
    assert not backup_root.exists()


@WINDOWS_ONLY
def test_deploy_creates_runtime_dirs(tmp_path):
    staging = _make_staging(tmp_path)
    target = tmp_path / "dist" / "main.dist"      # 全新安装：目录都不存在
    backup_root = tmp_path / "build_backup"

    assert db.deploy(staging, target, backup_root, skip_running_check=True) == 0
    assert (target / "main.exe").is_file()
    assert (target / "data").is_dir()
    assert (target / "screenshots").is_dir()
    assert (target / "config.toml").read_text(encoding="utf-8") == "repo-default"


def test_deploy_rejects_missing_staging(tmp_path):
    assert db.deploy(tmp_path / "nope", tmp_path / "dist" / "main.dist",
                     tmp_path / "build_backup", skip_running_check=True) == 2


def test_deploy_rejects_staging_without_exe(tmp_path):
    staging = tmp_path / "build_out" / "main.dist"
    staging.mkdir(parents=True)
    (staging / "qt6core.dll").write_text("x", encoding="utf-8")
    assert db.deploy(staging, tmp_path / "dist" / "main.dist",
                     tmp_path / "build_backup", skip_running_check=True) == 2


@WINDOWS_ONLY
def test_deploy_rolls_back_when_robocopy_fails(tmp_path, monkeypatch):
    staging = _make_staging(tmp_path)
    target = _make_install(tmp_path)
    backup_root = tmp_path / "build_backup"
    monkeypatch.setattr(db, "run_robocopy", lambda *a, **k: (8, "simulated failure"))

    assert db.deploy(staging, target, backup_root, skip_running_check=True) == 1
    # 程序文件没换、用户数据从备份回滚到位
    assert (target / "main.exe").read_text(encoding="utf-8") == "old-exe"
    assert (target / "data" / "playlist.json").is_file()
    assert (target / "config.toml").read_text(encoding="utf-8") == "user-settings"
    assert (target / "player.log").is_file()
