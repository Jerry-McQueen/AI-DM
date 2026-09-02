"""RuleAgent — 规则校验（确定性代码，零 LLM）。

双轨处理的第一轨：先检查后描述。
对明确非法的动作（使用背包中不存在的物品）确定性否决，产出本地化否决叙事。
其余情况放行，由 NarrativeAgent 自由发挥（避免过度拦截）。
"""

from __future__ import annotations

from engine.agents.base import BaseAgent

_VETO = {
    "zh-Hans": "你摸向腰间，但那里什么都没有。你无法使用一件并不存在的东西。",
    "zh-Hant": "你摸向腰間，但那裡什麼都沒有。你無法使用一件並不存在的事物。",
    "en-US": "You reach for your belt, but there is nothing there. You cannot use something you do not possess.",
}


class RuleAgent(BaseAgent):
    name = "rule"

    def _run(self, ctx) -> dict:
        intent = ctx.action_intent or {}
        action = intent.get("action", "")
        item = intent.get("item", "")
        legal_items = _legal_items(ctx)

        if action == "use_item":
            # 明确点名了非法物品
            if item and item not in legal_items:
                return {
                    "legal": False,
                    "reason": f"item_not_owned:{item}",
                    "veto_narrative": _VETO.get(ctx.output_language, _VETO["zh-Hans"]),
                }
            # 中文字面输入：玩家意图用物品但输入中未提及任何合法物品 → 判定为想用不存在的物品
            if (
                not item
                and ctx.output_language in ("zh-Hans", "zh-Hant")
                and not any(n and n in ctx.player_input for n in legal_items)
            ):
                return {
                    "legal": False,
                    "reason": "use_unowned_item",
                    "veto_narrative": _VETO.get(ctx.output_language, _VETO["zh-Hans"]),
                }

        return {"legal": True, "reason": "pass", "veto_narrative": None}


def _legal_items(ctx) -> list[str]:
    inv = ctx.game_state.get("inventory", {})
    equipped = inv.get("equipped", {})
    weapon = equipped.get("weapon") or {}
    items = []
    if weapon.get("name"):
        items.append(weapon["name"])
    items.extend(i.get("name") for i in inv.get("backpack", []) if i.get("name"))
    return list(dict.fromkeys(items))
