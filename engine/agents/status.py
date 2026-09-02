"""StatusAgent — 状态校验（确定性代码）。

对 NarrativeAgent 产出的 events 做一致性检查，产出 warnings（不阻断）。
边界上限与 event_processor 保持一致，避免事件越界。
"""

from __future__ import annotations

from engine.agents.base import BaseAgent

# 与 event_processor 保持一致的事件边界
ITEM_QTY_CAP = 10
GOLD_CAP = 500
STAT_DELTA_LIMIT = 50


class StatusAgent(BaseAgent):
    name = "status"

    def _run(self, ctx) -> dict:
        events = ctx.last_events or []
        known_npcs = set(ctx.all_npcs.keys())
        warnings: list[str] = []
        seen_targets: set[str] = set()

        for ev in events:
            if not isinstance(ev, dict):
                warnings.append(f"事件不是对象: {ev!r}")
                continue
            etype = ev.get("type")
            target = ev.get("target")

            # 重复 target 检查
            if target and target in seen_targets:
                warnings.append(f"同轮重复 target: {target}")
            if target:
                seen_targets.add(target)

            if etype in ("npc_status", "relationship"):
                if target and known_npcs and target not in known_npcs:
                    warnings.append(f"事件引用未知 NPC: {target}")

            if etype == "item_gain":
                try:
                    if int(ev.get("value") or 0) > ITEM_QTY_CAP:
                        warnings.append(f"item_gain 数量越界: {target} x{ev.get('value')}")
                except (TypeError, ValueError):
                    pass

            if etype == "stat_change":
                try:
                    delta = int(ev.get("value") or 0)
                    if abs(delta) > STAT_DELTA_LIMIT:
                        warnings.append(f"stat_change 数值异常: {target} = {delta}")
                except (TypeError, ValueError):
                    pass

        return {"warnings": warnings}
