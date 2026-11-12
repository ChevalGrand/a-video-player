"""插件启用策略（纯函数，无 Qt 依赖，便于单测）

历史行为是「opt-in」：只有 `plugins.enabled.<name> = true` 的插件才会加载，
于是全新配置下（`plugins.enabled = {}`）一个插件都不加载，用户还得逐个去点启用。

现在改为「opt-out」：默认启用，只有显式写成 `false` 的插件才跳过。
"""

from __future__ import annotations

from typing import Iterable, Mapping


def enabled_plugin_names(config: Mapping | None,
                         discovered: Iterable[str]) -> list[str]:
    """给定配置与已发现的插件名，返回应该加载的插件名（保持发现顺序）

    * `config` 里没有该插件 → 默认加载（新装插件开箱可用）
    * `config[name] is False` → 跳过（用户主动关掉的）
    * 其它值（True / 1 / "yes" 等真值）→ 加载
    """
    config = config or {}
    return [name for name in discovered if config.get(name, True)]
