"""ActionAnalysisAgent — 玩家行动解析（LLM，低温）。

把玩家自由文本解析为结构化意图 {action, target, item, confidence}，
供 RuleAgent 精确校验、NarrativeAgent 聚焦叙事。
"""

from __future__ import annotations

import json

from engine.agents.base import BaseAgent

# 每语言本地化的解析指令（复用 A2 的三语言方案）
_ACTION_SYSTEM = {
    "zh-Hans": """\
你是 RPG 行动解析器。把玩家的一句话行动解析为结构化 JSON。

输出格式（严格 JSON）：
{
  "action": "move | talk | attack | use_item | examine | interact | other",
  "target": "对象名（物品/NPC/地点，可为空字符串）",
  "item": "使用的物品名（可为空字符串）",
  "confidence": 0.0到1.0,
  "reasoning": "一句话解析理由"
}

规则：
- action 只能从列表中选择一个。
- item 必须来自给定的合法物品列表，否则置空并降低 confidence。
- target 优先匹配给定的已知 NPC / 地点名。
- 不确定时选 other，confidence 给低值。
""",
    "zh-Hant": """\
你是 RPG 行動解析器。把玩家的一句話行動解析為結構化 JSON。

輸出格式（嚴格 JSON）：
{
  "action": "move | talk | attack | use_item | examine | interact | other",
  "target": "對象名（物品/NPC/地點，可為空字串）",
  "item": "使用的物品名（可為空字串）",
  "confidence": 0.0到1.0,
  "reasoning": "一句話解析理由"
}

規則：
- action 只能從清單中選擇一個。
- item 必須來自給定的合法物品清單，否則置空並降低 confidence。
- target 優先匹配給定的已知 NPC / 地點名。
- 不確定時選 other，confidence 給低值。
""",
    "en-US": """\
You are an RPG action parser. Parse the player's one-line action into structured JSON.

Output format (strict JSON):
{
  "action": "move | talk | attack | use_item | examine | interact | other",
  "target": "object name (item/NPC/location, may be empty string)",
  "item": "item being used (may be empty string)",
  "confidence": 0.0 to 1.0,
  "reasoning": "one-sentence parsing reason"
}

Rules:
- Choose exactly one action from the list.
- item must come from the given legal items list; otherwise set it empty and lower confidence.
- target should prefer matching a known NPC / location name.
- If unsure, pick other with low confidence.
""",
}


class ActionAnalysisAgent(BaseAgent):
    name = "action_analysis"

    def _run(self, ctx) -> dict:
        system = _ACTION_SYSTEM.get(ctx.output_language, _ACTION_SYSTEM["zh-Hans"])
        legal = _legal_context(ctx)
        user = (
            f"合法物品列表: {legal['items'] or '无'}\n"
            f"技能列表: {legal['skills'] or '无'}\n"
            f"已知NPC: {legal['npcs'] or '无'}\n"
            f"已知地点: {legal['locations'] or '无'}\n\n"
            f"玩家行动: {ctx.player_input}"
        )
        messages = [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ]
        raw = self._llm(
            messages=messages,
            temperature=0.3,
            max_tokens=120,
            response_format={"type": "json_object"},
        )
        try:
            parsed = json.loads(raw)
            if not isinstance(parsed, dict):
                raise ValueError("not a dict")
            action = str(parsed.get("action", "other"))
            target = str(parsed.get("target", "") or "")
            item = str(parsed.get("item", "") or "")
            confidence = float(parsed.get("confidence", 0) or 0)
            # 兜底约束：item 必须合法，否则置空
            if item and item not in legal["items"]:
                item = ""
            return {
                "action": action,
                "target": target,
                "item": item,
                "confidence": min(max(confidence, 0.0), 1.0),
            }
        except Exception:  # noqa: BLE001 - 解析失败降级为 other
            return {"action": "other", "target": "", "item": "", "confidence": 0.0}


def _legal_context(ctx) -> dict:
    inv = ctx.game_state.get("inventory", {})
    equipped = inv.get("equipped", {})
    weapon = equipped.get("weapon") or {}
    items = []
    if weapon.get("name"):
        items.append(weapon["name"])
    items.extend(i.get("name") for i in inv.get("backpack", []) if i.get("name"))
    items = list(dict.fromkeys(items))  # 去重保序
    skills = ctx.game_state.get("player", {}).get("skills", [])
    npcs = list(ctx.all_npcs.keys())
    locations = ctx.game_state.get("world", {}).get("discovered_locations", [])
    return {"items": items, "skills": skills, "npcs": npcs, "locations": locations}
