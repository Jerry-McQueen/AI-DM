"""CombatAgent — D&D 5e 战斗结算（确定性，零 LLM）。

在 RuleAgent 之后、NarrativeAgent 之前执行：把玩家攻击/使用物品意图交给
engine/dnd5e/resolver 结算，就地写回 ctx.game_state（唯一允许写状态的 Agent），
并把 combat_hint（权威数值事实块）注入叙事 prompt。

短路条件：非 RPG 模式 / 无 D&D 角色 / 无相关意图 → 空结算放行。
"""

from __future__ import annotations

from engine.agents.base import BaseAgent
from engine.dnd5e import normalize, resolver


class CombatAgent(BaseAgent):
    name = "combat"

    def _run(self, ctx) -> dict:
        intent = ctx.action_intent or {}
        action = intent.get("action", "")

        # 短路：非 RPG / 无 D&D 角色
        game_mode = _game_mode(ctx)
        if game_mode != "rpg" or not normalize.has_dnd_player(ctx.game_state):
            return {"active": False, "trace_summary": "短路：非 RPG 或无 D&D 角色"}

        if action not in ("attack", "use_item", "cast"):
            return {"active": False, "trace_summary": "无战斗相关意图"}

        try:
            res = resolver.resolve_turn(
                ctx.game_state, intent, all_npcs=ctx.all_npcs,
                game_db=None, session_id=None,
            )
        except Exception as exc:  # noqa: BLE001 - 引擎异常降级为纯叙事
            return {"active": False, "error": str(exc),
                    "trace_summary": f"引擎异常降级: {exc}"}

        if not res.active:
            return {"active": False, "trace_summary": "未触发结算"}

        ctx.combat_hint = res.combat_hint
        ctx.engine_events = res.engine_events or [{
            "type": "combat", "target": "engine",
            "value": {"level_up": res.level_up is not None},
        }]
        return {
            "active": True,
            "level_up": res.level_up,
            "secret_rolls": res.secret_rolls,
            "trace_summary": (res.combat_hint or "")[:160],
        }


def _game_mode(ctx) -> str:
    """从 config/章节数据取 game_mode，默认 rpg。"""
    manifest = (ctx.config or {}).get("manifest") or {}
    mode = manifest.get("game_mode")
    if not mode and isinstance(ctx.chapter_data, dict):
        mode = ctx.chapter_data.get("game_mode")
    return mode or "rpg"
