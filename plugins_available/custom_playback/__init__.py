"""自定义播放控制插件 —— 按组编排「播哪些、什么顺序、循环几遍」

场景：音乐专辑想「A 组循环 2 遍再放 B 组」，或自定义几段顺序。播放列表本身只有
全局循环模式（单曲/全部/组内自循环），做不到段间轮转，所以这里做成**预设**：

    每份预设 = 有序的若干「步骤」，每步选一个子集 + 顺序 + 遍数；
    整个预设跑完后再决定回到第一步还是停下。

预设存 ``data/custom_playback/presets.json``（与播放列表解耦，可整体搬运）：

    {
      "version": 1,
      "active": "album_rotation",
      "presets": {
        "album_rotation": {
          "name": "专辑A×2 → 专辑B×1",
          "wrap": "loop_preset",              // loop_preset | stop
          "steps": [
            {"id": "s1", "source": {"type": "group", "name": "专辑A"},
             "order": "as_listed", "repeat": 2, "advance": "next_step"},
            {"id": "s2", "source": {"type": "group", "name": "专辑B"},
             "order": "shuffle", "repeat": 1, "advance": "next_step"}
          ]
        }
      }
    }

``source.type``：``group``（组名）/ ``playlist``（整表）/ ``paths``（显式路径列表）。
``order``：``as_listed`` / ``shuffle``。``advance``：``next_step`` / ``stop``。

实现要点：
- 顺序由核心钩子 ``PlayerAPI.set_playback_order_provider`` 接管，自动续播与手动
  「下一集/上一集」都走同一套顺序；
- 所有解析都基于**当前**播放列表快照，增删/重排/换组不会留下坏索引；
- 当前条目不在预设范围内、或预设里一条都不存在时**回落到内置逻辑**，绝不卡死；
- 本文件自包含（引擎 + 存储 + 插件类），与其它插件保持一致的单文件形态：
  加载器可能不把本模块注册进 ``sys.modules`` 包结构，拆分子模块会有导入差异。

未实现（M2/M3）：单曲重复次数、自定义顺序（逐条拖拽）、上一集历史栈、
预设编辑 GUI。当前激活的预设里可手工改 JSON 立刻生效（菜单「重新加载预设文件」）。
"""

from __future__ import annotations

import json
import logging
import os
import random
import sys
from pathlib import Path

from plugins.plugin_base import PluginBase, PluginInfo
from plugins.plugin_api import PlayerAPI

_log = logging.getLogger("plugin.custom_playback")

PRESETS_VERSION = 1
PRESETS_FILE = "presets.json"
CONFIG_KEY = "plugins.config.custom_playback.active"

#: 首次运行写入的示例预设（active 为空，不会自动生效，仅用于展示结构）
EXAMPLE_PRESET_NAME = "示例：两张专辑轮播"
EXAMPLE_PRESET = {
    "name": "专辑A 循环 2 遍 → 专辑B 随机 1 遍",
    "wrap": "loop_preset",
    "steps": [
        {"id": "s1", "source": {"type": "group", "name": "专辑A"},
         "order": "as_listed", "repeat": 2, "advance": "next_step"},
        {"id": "s2", "source": {"type": "group", "name": "专辑B"},
         "order": "shuffle", "repeat": 1, "advance": "next_step"},
    ],
}
#: 游标初值（还没播过任何东西）
CURSOR_START = {"step": 0, "pass": 0, "pos": -1}
#: 展开序列的防御上限
MAX_FLAT = 20000


# ============================================================================ #
# 一、规则引擎（纯函数：无 Qt、不读写磁盘）
# ============================================================================ #

def _steps(preset: dict) -> list[dict]:
    steps = preset.get("steps") or []
    return [step for step in steps if isinstance(step, dict)]


def _repeat(step: dict) -> int:
    """该步的整段循环遍数（非法值按 1 处理）"""
    try:
        value = int(step.get("repeat", 1))
    except (TypeError, ValueError):
        value = 1
    return max(1, value)


def _advance(step: dict) -> str:
    return str(step.get("advance") or "next_step").lower()


def _wrap(preset: dict) -> str:
    return str(preset.get("wrap") or "loop_preset").lower()


def resolve_step_items(step: dict, items: list[dict]) -> list[int]:
    """把一步的 source 解析成播放列表索引列表（保持列表原顺序）"""
    source = step.get("source") or {}
    kind = str(source.get("type") or "playlist").lower()

    if kind == "group":
        name = str(source.get("name") or "")
        if not name:
            return []
        return [int(item["index"]) for item in items
                if str(item.get("group") or "") == name]

    if kind == "paths":
        wanted = [str(path).lower() for path in (source.get("paths") or [])]
        if not wanted:
            return []
        by_path = {str(item.get("path") or "").lower(): int(item["index"])
                   for item in items}
        return [by_path[path] for path in wanted if path in by_path]

    return [int(item["index"]) for item in items]


def step_items_in_order(step: dict, items: list[dict],
                        pass_no: int, key: str = "preset") -> list[int]:
    """该步在某一遍播放中的索引顺序

    ``shuffle`` 以 (预设名, 步骤 id, 遍号) 作种子，所以同一遍的随机顺序在多次
    调用之间保持一致 —— next/previous 才能对得上，也不需要额外存顺序。
    """
    seq = resolve_step_items(step, items)
    order = str(step.get("order") or "as_listed").lower()
    if order == "shuffle" and len(seq) > 1:
        random.Random(f"{key}|{step.get('id') or ''}|{pass_no}").shuffle(seq)
    return seq


def flatten(preset: dict, items: list[dict],
            key: str = "preset", limit: int = MAX_FLAT) -> list[tuple[int, int, int]]:
    """把整个预设展开成 (step, pass, pos) 序列"""
    flat: list[tuple[int, int, int]] = []
    for step_index, step in enumerate(_steps(preset)):
        for pass_no in range(_repeat(step)):
            seq = step_items_in_order(step, items, pass_no, key)
            flat.extend((step_index, pass_no, pos) for pos in range(len(seq)))
            if len(flat) >= limit:
                return flat[:limit]
        if _advance(step) == "stop":
            break
    return flat


def index_at(preset: dict, items: list[dict], entry: tuple[int, int, int],
             key: str = "preset") -> int | None:
    """(step, pass, pos) → 播放列表索引（越界/失效返回 None）"""
    step_index, pass_no, pos = entry
    steps = _steps(preset)
    if not (0 <= step_index < len(steps)):
        return None
    seq = step_items_in_order(steps[step_index], items, pass_no, key)
    if not (0 <= pos < len(seq)):
        return None
    return seq[pos]


def locate_cursor(preset: dict, items: list[dict], cursor: dict | None,
                  key: str = "preset") -> int | None:
    """游标在展开序列里的位置；列表变化导致失效时返回 None"""
    if not cursor:
        return None
    target = (int(cursor.get("step", 0)), int(cursor.get("pass", 0)),
              int(cursor.get("pos", -1)))
    try:
        return flatten(preset, items, key).index(target)
    except ValueError:
        return None


def cursor_for_entry(entry: tuple[int, int, int]) -> dict:
    """(step, pass, pos) → 可持久化的游标"""
    return {"step": entry[0], "pass": entry[1], "pos": entry[2]}


def cursor_entry(cursor: dict | None) -> tuple[int, int, int]:
    """游标 → (step, pass, pos)"""
    cursor = cursor or CURSOR_START
    return (int(cursor.get("step", 0)), int(cursor.get("pass", 0)),
            int(cursor.get("pos", -1)))


def cursor_points_to(preset: dict, items: list[dict], cursor: dict | None,
                     playlist_index: int, key: str = "preset") -> bool:
    """游标是否仍指向给定的播放列表条目（换列表/手动跳转后可能不再成立）"""
    if not cursor or locate_cursor(preset, items, cursor, key) is None:
        return False
    return index_at(preset, items, cursor_entry(cursor), key) == playlist_index

def align_to_item(preset: dict, items: list[dict], playlist_index: int,
                  key: str = "preset") -> dict | None:
    """把游标对齐到「当前正在播的条目」

    用户双击播放/跳转之后，游标要跟着当前条目走，否则「下一集」会接着旧位置。
    当前条目不在预设范围内时返回 None（调用方回落到内置逻辑）。
    """
    for entry in flatten(preset, items, key):
        if index_at(preset, items, entry, key) == playlist_index:
            return cursor_for_entry(entry)
    return None


def next_index(preset: dict, items: list[dict], cursor: dict | None = None,
               key: str = "preset") -> tuple[int | None, dict]:
    """求下一首：返回 (播放列表索引 | None, 新游标)

    返回 None 表示「本次交回内置逻辑」（``wrap=stop`` 已播完、或预设里没有可播条目）。
    """
    cursor = dict(cursor or CURSOR_START)
    flat = flatten(preset, items, key)
    if not flat:
        return None, cursor

    position = locate_cursor(preset, items, cursor, key)
    if position is None:
        target = 0                       # 游标失效（换列表/首次）：从预设开头走
    elif position + 1 < len(flat):
        target = position + 1
    elif _wrap(preset) == "stop":
        return None, cursor
    else:
        target = 0                       # 跑完一轮 → 整段重来

    entry = flat[target]
    playlist_index = index_at(preset, items, entry, key)
    if playlist_index is None:
        return None, cursor
    return playlist_index, cursor_for_entry(entry)


def previous_index(preset: dict, items: list[dict], cursor: dict | None = None,
                   key: str = "preset") -> tuple[int | None, dict]:
    """求上一首（next 的逆操作）"""
    cursor = dict(cursor or CURSOR_START)
    flat = flatten(preset, items, key)
    if not flat:
        return None, cursor

    position = locate_cursor(preset, items, cursor, key)
    if position is None:
        return None, cursor              # 对不上就交回内置逻辑，避免乱跳
    if position > 0:
        target = position - 1
    elif _wrap(preset) == "stop":
        return None, cursor
    else:
        target = len(flat) - 1

    entry = flat[target]
    playlist_index = index_at(preset, items, entry, key)
    if playlist_index is None:
        return None, cursor
    return playlist_index, cursor_for_entry(entry)


def describe_step(step: dict, index: int) -> str:
    """给提示用的步骤描述"""
    source = step.get("source") or {}
    kind = str(source.get("type") or "playlist").lower()
    if kind == "group":
        label = f"组「{source.get('name') or '?'}」"
    elif kind == "paths":
        label = f"{len(source.get('paths') or [])} 个指定条目"
    else:
        label = "整个列表"
    order = "随机" if str(step.get("order") or "").lower() == "shuffle" else "顺序"
    return f"#{index + 1} {label}（{order} ×{_repeat(step)}）"


# ============================================================================ #
# 二、预设存储
# ============================================================================ #

def data_dir() -> Path:
    """插件数据目录（frozen 与开发模式兼容，不依赖 CWD）"""
    if getattr(sys, "frozen", False):
        base = Path(sys.executable).parent
    else:
        base = Path(__file__).resolve().parents[2]
    return base / "data" / "custom_playback"


def validate_preset(preset: dict) -> list[str]:
    """结构与取值校验；返回问题列表（空列表 = 合法）"""
    errors: list[str] = []
    steps = preset.get("steps")
    if not isinstance(steps, list) or not steps:
        return ["缺少 steps 或为空"]

    for position, step in enumerate(steps, start=1):
        if not isinstance(step, dict):
            errors.append(f"第 {position} 步不是对象")
            continue
        source = step.get("source")
        if not isinstance(source, dict):
            errors.append(f"第 {position} 步缺少 source")
            continue
        kind = str(source.get("type") or "playlist").lower()
        if kind == "group" and not str(source.get("name") or "").strip():
            errors.append(f"第 {position} 步 group 没写 name")
        elif kind == "paths" and not source.get("paths"):
            errors.append(f"第 {position} 步 paths 为空")
        elif kind not in ("group", "paths", "playlist"):
            errors.append(f"第 {position} 步 source.type 不支持：{kind}")
        try:
            if int(step.get("repeat", 1)) < 1:
                errors.append(f"第 {position} 步 repeat 必须 >= 1")
        except (TypeError, ValueError):
            errors.append(f"第 {position} 步 repeat 不是整数")

    if _wrap(preset) not in ("loop_preset", "stop"):
        errors.append(f"wrap 不支持：{_wrap(preset)}")
    return errors


class PresetStore:
    """presets.json 的读写（原子写：先写 .tmp 再 replace）"""

    def __init__(self, path: Path | str | None = None):
        self._path = Path(path) if path else data_dir() / PRESETS_FILE

    @property
    def path(self) -> Path:
        return self._path

    def load(self) -> dict:
        """读取预设；文件缺失/损坏返回空结构，非法预设跳过并记日志"""
        empty = {"version": PRESETS_VERSION, "active": "", "presets": {}}
        if not self._path.is_file():
            return empty
        try:
            with open(self._path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError) as exc:
            _log.warning("读取预设失败 %s: %s", self._path, exc)
            return empty
        if not isinstance(data, dict):
            _log.warning("预设文件顶层不是对象：%s", self._path)
            return empty

        presets = data.get("presets")
        if not isinstance(presets, dict):
            presets = {}
        cleaned: dict[str, dict] = {}
        for name, preset in presets.items():
            if not isinstance(preset, dict):
                _log.warning("跳过非法预设 %s（不是对象）", name)
                continue
            errors = validate_preset(preset)
            if errors:
                _log.warning("跳过预设 %s：%s", name, "；".join(errors))
                continue
            cleaned[str(name)] = preset

        return {
            "version": int(data.get("version") or PRESETS_VERSION),
            "active": str(data.get("active") or ""),
            "presets": cleaned,
        }

    def save(self, data: dict) -> bool:
        """写回预设文件（目录不存在时自动创建）"""
        payload = {
            "version": PRESETS_VERSION,
            "active": str((data or {}).get("active") or ""),
            "presets": dict((data or {}).get("presets") or {}),
        }
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self._path.with_suffix(".json.tmp")
            with open(tmp, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, ensure_ascii=False, indent=2)
            os.replace(tmp, self._path)
            return True
        except OSError as exc:
            _log.error("保存预设失败 %s: %s", self._path, exc)
            return False

    def ensure_skeleton(self) -> bool:
        """首次使用时写一份带示例的骨架，方便用户照着改（已存在则不动）"""
        if self._path.exists():
            return False
        return self.save({"active": "", "presets": {EXAMPLE_PRESET_NAME: EXAMPLE_PRESET}})


# ============================================================================ #
# 三、插件主体
# ============================================================================ #

class Plugin(PluginBase):
    """自定义播放控制

    通过 ``PlayerAPI.set_playback_order_provider`` 接管「下一集/上一集」；
    未激活预设、或当前条目不在预设范围内时返回 None，交回内置循环/随机逻辑。
    """

    @property
    def info(self) -> PluginInfo:
        return PluginInfo(
            name="custom_playback",
            version="0.1.0",
            author="VideoPlayerPro",
            description="自定义播放控制 - 按组编排播放顺序与循环（预设）",
        )

    def on_load(self, api: PlayerAPI) -> bool:
        self._api = api
        self._store = PresetStore()
        self._presets: dict[str, dict] = {}
        self._active = ""
        self._cursors: dict[str, dict] = {}
        self._last_signature: tuple | None = None
        self._preset_actions: dict[str, object] = {}
        self._off_action = None
        self._reload_action = None

        self._load_presets()

        # 接管播放顺序（未激活时提供者返回 None → 自动回落）
        api.set_playback_order_provider("next", self._provide_next)
        api.set_playback_order_provider("previous", self._provide_previous)

        # 恢复上次激活的预设（配置优先，其次预设文件里的 active）
        configured = api.get_config(CONFIG_KEY, "") or self._file_active
        self._activate(str(configured or ""), silent=True)

        _log.info("plugin loaded（%d 个预设，激活=%s）",
                  len(self._presets), self._active or "无")
        return True

    def on_unload(self):
        # 必须撤销，否则插件卸载后钩子悬空
        try:
            self._api.set_playback_order_provider("next", None)
            self._api.set_playback_order_provider("previous", None)
        except Exception:  # noqa: BLE001 - 卸载阶段尽力而为
            pass

    # === 预设加载 / 激活 ===

    def _load_presets(self) -> None:
        self._store.ensure_skeleton()
        data = self._store.load()
        self._presets = dict(data.get("presets") or {})
        self._file_active = str(data.get("active") or "")
        self._rebuild_menus()

    def _rebuild_menus(self) -> None:
        """重建菜单（预设集合变化时）"""
        for action in getattr(self, "_preset_actions", {}).values():
            self._remove_action(action)
        if self._off_action is not None:
            self._remove_action(self._off_action)
            self._off_action = None
        if self._reload_action is not None:
            self._remove_action(self._reload_action)
            self._reload_action = None
        self._preset_actions = {}

        for name in sorted(self._presets):
            action = self._api.add_checkable_menu_item(
                "play/自定义播放", name,
                lambda checked, preset_name=name: self._on_preset_clicked(preset_name, checked),
                checked=(name == self._active),
            )
            self.register_action(action)
            self._preset_actions[name] = action

        self._off_action = self._api.add_checkable_menu_item(
            "play/自定义播放", "关闭预设",
            lambda checked: self._on_preset_clicked("", checked),
            checked=not self._active,
        )
        self.register_action(self._off_action)

        self._reload_action = self._api.add_menu_item(
            "play/自定义播放", "重新加载预设文件", self._on_reload_clicked)
        self.register_action(self._reload_action)

    def _remove_action(self, action) -> None:
        """撤销一个已登记的菜单项（同时从基类登记表移除，避免卸载时重复处理）"""
        if action is None:
            return
        try:
            self._api.remove_action(action)
        except Exception:  # noqa: BLE001
            pass
        try:
            self._reg_actions.remove(action)
        except ValueError:
            pass

    def _on_preset_clicked(self, name: str, checked: bool) -> None:
        # 勾选态是单选语义：点已激活的那项不应该取消激活
        if name and not checked:
            action = self._preset_actions.get(name)
            if action is not None and name == self._active:
                action.setChecked(True)
            return
        self._activate(name)
        self._refresh_checks()

    def _refresh_checks(self) -> None:
        for name, action in self._preset_actions.items():
            try:
                action.setChecked(name == self._active)
            except Exception:  # noqa: BLE001
                pass
        if self._off_action is not None:
            try:
                self._off_action.setChecked(not self._active)
            except Exception:  # noqa: BLE001
                pass

    def _activate(self, name: str, silent: bool = False) -> None:
        """激活/关闭预设（空名字 = 关闭）"""
        if name and name not in self._presets:
            _log.warning("预设不存在：%s", name)
            name = ""
        self._active = name
        self._cursors.pop(name, None) if name else None
        self._last_signature = None
        self._refresh_checks()

        try:
            self._api.set_config(CONFIG_KEY, name)
            self._store.save({"active": name, "presets": self._presets})
        except Exception as exc:  # noqa: BLE001 - 配置不可写不应影响播放
            _log.warning("保存激活状态失败: %s", exc)

        if silent:
            return
        if name:
            preset = self._presets.get(name) or {}
            steps = len(_steps(preset))
            self._notify(f"自定义播放：{name}（{steps} 段）")
        else:
            self._notify("自定义播放：已关闭，恢复内置循环")

    def _on_reload_clicked(self) -> None:
        keep = self._active
        self._load_presets()
        if keep and keep not in self._presets:
            self._activate("", silent=True)
            self._notify(f"预设 {keep} 已失效，自定义播放已关闭")
        else:
            self._activate(keep, silent=True)
            self._notify(f"预设已重新加载（{len(self._presets)} 个）")

    # === 播放顺序提供者 ===

    def _active_preset(self) -> dict | None:
        if not self._active:
            return None
        preset = self._presets.get(self._active)
        return preset if _steps(preset or {}) else None

    def _provide_next(self, current_index: int, items: list[dict]) -> int | None:
        return self._step(current_index, items, forward=True)

    def _provide_previous(self, current_index: int, items: list[dict]) -> int | None:
        return self._step(current_index, items, forward=False)

    def _step(self, current_index: int, items: list[dict], forward: bool) -> int | None:
        preset = self._active_preset()
        if preset is None:
            return None
        key = self._active

        # 游标优先沿用记录值（同一首可能出现在多遍里，靠它区分第几遍）；
        # 只有记录值不再指向当前播放条目时（手动双击/换列表）才对齐到当前条目。
        cursor = self._cursors.get(key)
        if not cursor_points_to(preset, items, cursor, current_index, key):
            cursor = align_to_item(preset, items, current_index, key)
            if cursor is None:
                return None      # 当前条目不在预设范围 → 交回内置逻辑

        if forward:
            index, new_cursor = next_index(preset, items, cursor, key)
        else:
            index, new_cursor = previous_index(preset, items, cursor, key)
        if index is None:
            return None

        self._cursors[key] = new_cursor
        self._announce(preset, new_cursor, forward=forward)
        return index

    def _announce(self, preset: dict, cursor: dict, forward: bool) -> None:
        """步骤/遍数变化时提示一次，避免每首歌都刷"""
        signature = (cursor.get("step"), cursor.get("pass"))
        if signature == self._last_signature:
            return
        self._last_signature = signature
        steps = _steps(preset)
        step_index = int(cursor.get("step", 0))
        if not (0 <= step_index < len(steps)):
            return
        text = describe_step(steps[step_index], step_index)
        self._notify(f"{self._active} · {text}", timeout=2500)

    def _notify(self, message: str, timeout: int = 3000) -> None:
        try:
            self._api.show_notification(message, timeout)
        except Exception:  # noqa: BLE001 - 提示失败不影响播放
            _log.debug("show_notification failed: %s", message)
