"""把 Nuitka 的 staging 产物安全部署到安装目录（绝不碰用户数据）

旧 `build.bat` 的流程是「备份 data → rmdir dist → 重新构建 → 恢复 data」。
一旦构建失败或 robocopy 返回 >=8，脚本会在恢复之前退出，`dist\\main.dist\\data`
就停在被清空的状态；而且 Nuitka 的 `--include-data-file=config.toml` 每次都会
用仓库里的 config.toml 覆盖用户的运行期设置。

新流程：
1. Nuitka 只负责产出 **staging** 目录（`build_out\\main.dist`），完全不碰 `dist`；
2. 本脚本把 staging **镜像**进安装目录，但保护用户数据：
   `data\\`、`screenshots\\`、`build_backup\\`、`config.toml`、`*.log`、`*.bak`
   一律跳过（既不覆盖也不删除）；
3. 部署前给受保护内容做一份带时间戳的备份（保留最近 3 份），部署后校验它们
   一个字节都没变，任何一步失败就自动回滚。

用法：
  python tools/deploy_build.py                       # 部署 build_out\\main.dist → dist\\main.dist
  python tools/deploy_build.py --dry-run             # 只看会做什么（不改动任何文件）
  python tools/deploy_build.py --clean               # 全量重装（仍保护用户数据）
  python tools/deploy_build.py --staging X --target Y
退出码：0 成功；1 失败（已尝试回滚）；2 参数/环境问题
"""

from __future__ import annotations

import argparse
import fnmatch
import shutil
import subprocess
import sys
import time
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parent.parent

#: 安装目录里属于「用户数据」的目录：部署时既不覆盖也不删除
PROTECTED_DIRS = ("data", "screenshots", "build_backup")
#: 用户数据文件（按文件名匹配，robocopy 的 /XF 只能按名字排除）
PROTECTED_FILES = ("config.toml",)
#: 用户数据通配（按文件名匹配，含轮转日志）
PROTECTED_GLOBS = ("*.log", "*.log.*", "*.bak")
#: 运行期必需的目录（全新安装时自动创建）
RUNTIME_DIRS = ("data", "screenshots")
#: 保留多少份带时间戳的备份
MAX_BACKUPS = 3

DEFAULT_STAGING = ROOT / "build_out" / "main.dist"
DEFAULT_TARGET = ROOT / "dist" / "main.dist"
DEFAULT_BACKUP_ROOT = ROOT / "build_backup"


class DeployError(RuntimeError):
    """部署过程中的可回滚错误"""


def protects_name(name: str) -> bool:
    """按**文件名**判断是否属于用户数据（等同 robocopy ``/XF`` 的语义：任意层级同名即跳过）"""
    lowered = name.lower()
    if lowered in PROTECTED_FILES:
        return True
    return any(fnmatch.fnmatch(lowered, pattern) for pattern in PROTECTED_GLOBS)


def is_protected(relative_path: str) -> bool:
    """该相对路径是否属于「用户数据」（部署时必须原样保留）"""
    parts = PurePosixPath(str(relative_path).replace("\\", "/")).parts
    if not parts:
        return False
    if parts[0] in PROTECTED_DIRS:
        return True
    return len(parts) == 1 and protects_name(parts[0])


def protected_entries(target: Path) -> list[Path]:
    """安装目录里实际存在的受保护条目（顶层）"""
    if not target.exists():
        return []
    return sorted((p for p in target.iterdir() if is_protected(p.name)),
                  key=lambda p: p.name.lower())


def robocopy_args(staging: Path, target: Path, dry_run: bool = False) -> list[str]:
    """构造 robocopy 参数：镜像程序文件，但排除用户数据

    ``/MIR`` 会删除 target 里 staging 没有的文件 —— 这正是「更新」需要的（清掉旧 dll），
    配合 ``/XD`` ``/XF`` 就能保证用户数据目录和配置文件不被删除。

    * ``/XD`` 用**绝对路径**：只锁住安装目录顶层的 ``data`` / ``screenshots``，
      不会误伤 staging 里同名的嵌套目录（例如某个依赖包自带的 data/）。
    * ``/XF`` 只能按**文件名**匹配（实测绝对路径不生效），所以 ``config.toml``
      在任意层级同名文件都会被跳过 —— 编译产物里不存在同名文件，无副作用。
    """
    args = [
        "robocopy", str(staging), str(target),
        "/MIR", "/R:2", "/W:2", "/NJH", "/NJS", "/NP",
        "/XD", *(str(target / name) for name in PROTECTED_DIRS),
        "/XF", *PROTECTED_FILES, *PROTECTED_GLOBS,
    ]
    if dry_run:
        args.append("/L")
    else:
        args.extend(["/NFL", "/NDL"])
    return args


def nested_protected_files(staging: Path) -> list[str]:
    """staging 里被 ``/XF`` 顺带跳过的嵌套同名文件（用于提示，正常应为空）"""
    skipped: list[str] = []
    if not staging.exists():
        return skipped
    for path in staging.rglob("*"):
        if not path.is_file():
            continue
        rel = path.relative_to(staging).as_posix()
        if path.parent != staging and protects_name(path.name):
            skipped.append(rel)
    return sorted(skipped)


def purge_unprotected(target: Path, dry_run: bool = False) -> list[str]:
    """全量重装：删掉安装目录里所有非用户数据条目，返回被删名字"""
    removed: list[str] = []
    if not target.exists():
        return removed
    for entry in sorted(target.iterdir(), key=lambda p: p.name.lower()):
        if is_protected(entry.name):
            continue
        removed.append(entry.name)
        if dry_run:
            continue
        if entry.is_dir():
            shutil.rmtree(entry)
        else:
            entry.unlink()
    return removed


def protected_snapshot(target: Path) -> dict[str, tuple[int, int]]:
    """受保护内容的 (相对路径 → (大小, mtime_ns)) 快照，用于部署后校验"""
    snapshot: dict[str, tuple[int, int]] = {}
    if not target.exists():
        return snapshot
    for path in target.rglob("*"):
        if not path.is_file():
            continue
        rel = path.relative_to(target).as_posix()
        if not is_protected(rel):
            continue
        stat = path.stat()
        snapshot[rel] = (stat.st_size, stat.st_mtime_ns)
    return snapshot


def backup_protected(target: Path, backup_root: Path) -> Path | None:
    """把受保护内容复制到 build_backup/<时间戳>/，返回备份目录（没有内容时返回 None）"""
    items = protected_entries(target)
    if not items:
        return None
    stamp = time.strftime("%Y%m%d_%H%M%S")
    backup_dir = backup_root / stamp
    suffix = 1
    while backup_dir.exists():  # 同一秒内连续部署两次
        backup_dir = backup_root / f"{stamp}_{suffix}"
        suffix += 1
    backup_dir.mkdir(parents=True, exist_ok=True)
    for item in items:
        destination = backup_dir / item.name
        if item.is_dir():
            shutil.copytree(item, destination, dirs_exist_ok=True)
        else:
            shutil.copy2(item, destination)
    return backup_dir


def restore_protected(backup_dir: Path | None, target: Path) -> None:
    """回滚：把备份内容复制回安装目录"""
    if backup_dir is None or not backup_dir.exists():
        return
    for item in backup_dir.iterdir():
        destination = target / item.name
        if item.is_dir():
            shutil.copytree(item, destination, dirs_exist_ok=True)
        else:
            shutil.copy2(item, destination)


def prune_backups(backup_root: Path, keep: int = MAX_BACKUPS) -> list[str]:
    """只保留最近 keep 份备份，返回被清理掉的名字"""
    if not backup_root.exists():
        return []
    stamps = sorted((p for p in backup_root.iterdir() if p.is_dir()), key=lambda p: p.name)
    stale = stamps[:-keep] if keep > 0 else stamps
    for path in stale:
        shutil.rmtree(path, ignore_errors=True)
    return [path.name for path in stale]


def ensure_runtime_dirs(target: Path) -> list[str]:
    """创建运行期必需目录（全新安装时），返回新建的名字"""
    created: list[str] = []
    for name in RUNTIME_DIRS:
        path = target / name
        if not path.exists():
            path.mkdir(parents=True, exist_ok=True)
            created.append(name)
    return created


def seed_default_config(staging: Path, target: Path) -> bool:
    """全新安装时补一份默认 config.toml；已存在则一个字节都不动"""
    config = target / "config.toml"
    source = staging / "config.toml"
    if config.exists() or not source.exists():
        return False
    shutil.copy2(source, config)
    return True


def stale_entries(target: Path, staging: Path) -> list[str]:
    """镜像后仍残留的旧程序条目（受保护的 user data 不算）"""
    if not target.exists():
        return []
    return sorted((p.name for p in target.iterdir()
                   if not is_protected(p.name) and not (staging / p.name).exists()),
                  key=str.lower)


def app_running(process_name: str = "main.exe") -> bool:
    """安装目录里的程序是否还在运行（运行中部署会锁文件、导致半成品）"""
    try:
        result = subprocess.run(
            ["tasklist", "/FI", f"IMAGENAME eq {process_name}", "/NH"],
            capture_output=True, text=True, timeout=15, check=False)
    except Exception:
        return False
    return process_name.lower() in (result.stdout or "").lower()


def run_robocopy(staging: Path, target: Path, dry_run: bool = False) -> tuple[int, str]:
    """执行 robocopy；返回 (规范化退出码, 输出)。robocopy 约定 0-7 成功，>=8 才是失败"""
    args = robocopy_args(staging, target, dry_run)
    print("  " + " ".join(args))
    completed = subprocess.run(args, capture_output=True, text=True,
                               encoding="mbcs", errors="replace", check=False)
    output = (completed.stdout or "") + (completed.stderr or "")
    return (0 if completed.returncode < 8 else completed.returncode), output


def verify_deploy(target: Path, before: dict[str, tuple[int, int]],
                  staging: Path) -> None:
    """部署后校验：用户数据一个字节都不能变，旧程序文件不能残留"""
    after = protected_snapshot(target)
    missing = sorted(rel for rel in before if rel not in after)
    changed = sorted(rel for rel in before if rel in after and after[rel] != before[rel])
    if missing or changed:
        raise DeployError(f"用户数据被改动：丢失 {missing[:5]} / 变化 {changed[:5]}")
    if not (target / "main.exe").is_file():
        raise DeployError("部署后 main.exe 不存在，镜像未生效")
    leftovers = stale_entries(target, staging)
    if leftovers:
        raise DeployError(f"镜像后仍残留旧程序文件：{leftovers[:5]}")


def _preview(text: str, limit: int = 40) -> str:
    """截断 robocopy 输出，避免刷屏"""
    lines = [line for line in text.splitlines() if line.strip()]
    if len(lines) <= limit:
        return "\n".join(lines)
    head = lines[:limit]
    return "\n".join(head) + f"\n  ...（共 {len(lines)} 行，已截断）"


def deploy(staging: Path, target: Path, backup_root: Path, clean: bool = False,
           dry_run: bool = False, skip_running_check: bool = False,
           no_backup: bool = False, keep_backups: int = MAX_BACKUPS) -> int:
    staging = Path(staging).resolve()
    target = Path(target).resolve()
    backup_root = Path(backup_root).resolve()

    if not staging.is_dir():
        print(f"[FAIL] staging 不存在：{staging}")
        print("       请先运行 build.bat，或确认 Nuitka 已经成功产出 build_out\\main.dist")
        return 2
    if not (staging / "main.exe").is_file():
        print(f"[FAIL] staging 里没有 main.exe，构建可能没成功：{staging}")
        return 2
    if app_running() and not skip_running_check:
        if dry_run:
            print("[WARN] main.exe 还在运行，真正部署前请先退出播放器")
        else:
            print("[FAIL] main.exe 还在运行，请先退出播放器再部署（否则文件被锁、会装出半成品）")
            return 2

    before = protected_snapshot(target)
    print(f"[1/5] 安装目录：{target}")
    print(f"      用户数据：{len(before)} 个文件受保护"
          f"（{' / '.join(PROTECTED_DIRS)} / {' / '.join(PROTECTED_FILES)} / {' '.join(PROTECTED_GLOBS)}）")
    skipped = nested_protected_files(staging)
    if skipped:
        print(f"[WARN] staging 里有 {len(skipped)} 个嵌套同名文件会被跳过：{skipped[:3]}")

    if dry_run:
        names = purge_unprotected(target, dry_run=True) if clean else []
        print(f"[2/5] 演练：备份会写到 {backup_root}\\<时间戳>\\（{len(protected_entries(target))} 项）")
        print(f"[3/5] 演练：{'全量重装，将清掉 ' + str(len(names)) + ' 项旧程序文件' if clean else '增量更新（旧程序文件由镜像同步清理）'}")
        if names:
            print("       待删除：" + ", ".join(names[:10]) + (" ..." if len(names) > 10 else ""))
        print("[4/5] 演练：robocopy 预览")
        _, output = run_robocopy(staging, target, dry_run=True)
        if output.strip():
            print(_preview(output))
        print("[5/5] 演练结束，未改动任何文件")
        return 0

    try:
        target.parent.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        print(f"[FAIL] 无法创建安装目录：{exc}")
        return 2

    backup_dir = None
    if no_backup:
        print("[2/5] 已跳过备份（--no-backup）")
    else:
        backup_dir = backup_protected(target, backup_root)
        if backup_dir is None:
            print("[2/5] 没有需要备份的用户数据（全新安装）")
        else:
            print(f"[2/5] 用户数据已备份到：{backup_dir}")
        for name in prune_backups(backup_root, keep_backups):
            print(f"      已清理旧备份：{name}")

    try:
        if clean:
            names = purge_unprotected(target)
            print(f"[3/5] 全量重装：已清掉 {len(names)} 项旧程序文件")
        else:
            print("[3/5] 增量更新：旧程序文件由镜像同步清理")

        print(f"[4/5] 镜像部署：{staging} → {target}")
        code, output = run_robocopy(staging, target)
        if code != 0:
            print(_preview(output, 20))
            raise DeployError(f"robocopy 返回 {code}")

        verify_deploy(target, before, staging)
        created = ensure_runtime_dirs(target)
        seeded = seed_default_config(staging, target)

        after_count = len(protected_snapshot(target))
        print("[5/5] 部署完成")
        print(f"      用户数据完好：{after_count} 个文件未变（config.toml 保留用户版本）")
        if created:
            print(f"      新建运行目录：{', '.join(created)}")
        if seeded:
            print("      首次安装：已写入默认 config.toml")
        if backup_dir is not None:
            print(f"      回滚备份：{backup_dir}")
        return 0
    except Exception as exc:  # noqa: BLE001 - 任何异常都要回滚
        print(f"[FAIL] {exc}")
        if backup_dir is not None:
            restore_protected(backup_dir, target)
            print(f"[ROLLBACK] 已从 {backup_dir} 回滚用户数据")
        return 1


def main(argv: list[str] | None = None) -> int:
    try:  # 控制台编码不可写时不要因为中文报错而中断部署
        sys.stdout.reconfigure(errors="replace")  # type: ignore[attr-defined]
    except Exception:
        pass
    parser = argparse.ArgumentParser(description="安全部署 Nuitka 产物（保护用户数据）")
    parser.add_argument("--staging", default=str(DEFAULT_STAGING), help="Nuitka 产出的 main.dist")
    parser.add_argument("--target", default=str(DEFAULT_TARGET), help="安装目录")
    parser.add_argument("--backup-root", default=str(DEFAULT_BACKUP_ROOT), help="备份根目录")
    parser.add_argument("--clean", action="store_true", help="全量重装（仍保护用户数据）")
    parser.add_argument("--dry-run", action="store_true", help="只打印将执行的命令")
    parser.add_argument("--no-backup", action="store_true", help="跳过部署前备份（不推荐）")
    parser.add_argument("--keep-backups", type=int, default=MAX_BACKUPS,
                        help=f"保留最近几份备份（默认 {MAX_BACKUPS}）")
    parser.add_argument("--skip-running-check", action="store_true",
                        help="跳过 main.exe 运行检测（不推荐）")
    args = parser.parse_args(argv)
    return deploy(Path(args.staging), Path(args.target), Path(args.backup_root),
                  clean=args.clean, dry_run=args.dry_run,
                  skip_running_check=args.skip_running_check,
                  no_backup=args.no_backup, keep_backups=args.keep_backups)


if __name__ == "__main__":
    raise SystemExit(main())
