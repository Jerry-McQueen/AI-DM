"""NPCAgent — NPC 演绎指导（确定性代码，零 LLM）。

基于 5etools-cn 规则索引 + 模块 NPC 数据，为场景中每个 NPC 构建演绎指导：
  模块数据（角色/态度/DM提示/目标）+ 5e 实体增强（名称/角色映射到怪物/种族/职业）。

产出注入叙事上下文，让 NarrativeAgent 的 NPC 对话与行为有规则依据。
"""

from __future__ import annotations

from engine.agents.base import BaseAgent
from engine.agents.rules_index import RulesIndex, _expand, tokenize
from engine.logger import get_logger

_logger = get_logger("agent.npc")

MAX_NPCS = 3
ENRICH_TYPES = ["monster", "race", "class"]
_SUFFIXES = ("斥候", "首领", "队长", "卫兵", "老兵", "学徒", "王", "长者", "族长")
_TALK_ACTIONS = ("talk", "interact")

_DIALOGUE_PROMPTS = {
    "zh-Hans": """你正扮演 NPC「{name}」。根据设定，以该 NPC 的口吻回应玩家 1-3 句话（如需动作可加括号行为提示）。保持人设、语气与态度一致，不要改变既有设定。

NPC 设定:
{guide}

玩家刚才说: "{player_input}"

直接输出该 NPC 的台词与行为（不要任何前置说明）：""",
    "zh-Hant": """你正扮演 NPC「{name}」。根據設定，以該 NPC 的口吻回應玩家 1-3 句話（如需動作可加括號行為提示）。保持人設、語氣與態度一致，不要改變既有設定。

NPC 設定:
{guide}

玩家剛才說: "{player_input}"

直接輸出該 NPC 的台詞與行為（不要任何前置說明）：""",
    "en-US": """You are playing the NPC "{name}". Based on the setting, reply to the player in 1-3 sentences in this NPC's voice (add a parenthesized behavior cue if needed). Stay in character and consistent with the attitude. Do not change the established facts.

NPC setting:
{guide}

The player just said: "{player_input}"

Output only this NPC's dialogue and behavior (no preamble):""",
}


class NPCAgent(BaseAgent):
    name = "npc"

    def _run(self, ctx) -> dict:
        pool = ctx.chapter_data.get("chapter", {}).get("npc_pool", [])
        if not isinstance(pool, list) or not pool:
            ctx.npc_guide = ""
            ctx.npc_dialogue = None
            return {"count": 0, "text": "", "dialogue": None}

        npc_items: list[tuple[str, str]] = []
        for npc in pool[:MAX_NPCS]:
            if not isinstance(npc, dict):
                continue
            name = npc.get("name", "")
            if not name:
                continue
            info = ctx.all_npcs.get(name, {})
            npc_items.append((name, _build_guide(name, npc, info)))

        text = "\n".join(g for _, g in npc_items)
        ctx.npc_guide = text

        # 对话 LLM 生成：仅当行动目标是场景 NPC 时（+1 LLM）
        dialogue = self._generate_dialogue(ctx, npc_items)
        ctx.npc_dialogue = dialogue

        return {"count": len(npc_items), "text": text, "dialogue": dialogue,
                "trace_summary": f"NPC 演绎指导({len(npc_items)})"
                + (f"; 台词: {dialogue[:100]}" if dialogue else "")
                + f": {text[:200]}"}

    def _generate_dialogue(self, ctx, npc_items: list[tuple[str, str]]) -> str | None:
        intent = ctx.action_intent or {}
        if intent.get("action") not in _TALK_ACTIONS:
            return None
        target = str(intent.get("target", "") or "").strip()
        if not target:
            return None

        # 匹配目标 NPC（目标名是 NPC 名或其子串/反子串）
        matched = None
        for name, guide in npc_items:
            if target == name or target in name or name in target:
                matched = (name, guide)
                break
        if matched is None:
            return None

        name, guide = matched
        template = _DIALOGUE_PROMPTS.get(ctx.output_language, _DIALOGUE_PROMPTS["zh-Hans"])
        try:
            out = self._llm(
                messages=[
                    {
                        "role": "system",
                        "content": template.format(
                            name=name,
                            guide=guide,
                            player_input=ctx.player_input[:200],
                        ),
                    },
                ],
                temperature=0.6,
                max_tokens=180,
            )
            return (out or "").strip() or None
        except Exception as exc:  # noqa: BLE001 - 对话生成失败降级（不阻塞）
            _logger.warning("NPC 对话生成失败: %s", exc)
            return None


def _build_guide(name: str, npc: dict, info: dict) -> str:
    parts = []
    role = npc.get("role") or info.get("role")
    parts.append(f"【{name}】" + (f"角色: {role}" if role else ""))

    attitude = npc.get("attitude") or npc.get("base_attitude") or info.get("base_attitude")
    if attitude:
        parts.append(f"态度: {attitude}")

    goal = npc.get("goal") or npc.get("dm_note") or info.get("dm_note")
    if goal:
        parts.append(f"目标/提示: {goal}")

    hp = npc.get("hp") or info.get("hp")
    damage = npc.get("damage") or info.get("damage")
    if hp or damage:
        stats = " / ".join(filter(None, [f"HP {hp}" if hp else "", f"伤害 {damage}" if damage else ""]))
        parts.append(f"数值: {stats}")

    enh = _5e_enrichment(name, role)
    if enh:
        meta = f"（{enh.get('meta')}）" if enh.get("meta") else ""
        text = (enh.get("text") or "").replace("\n", " ").strip()[:140]
        parts.append(f"5e设定: [{enh.get('type')}] {enh.get('name')}{meta} — {text}")

    return " | ".join(parts)


def _5e_enrichment(npc_name: str, role: str | None):
    """按 NPC「核心名」在索引中找 5e 实体。

    用去后缀 + 别名扩展后的核心名直接检索（如 哥布林斥候 → 哥布林/地精），
    避免「斥候」等后缀词在海量实体名中淹没真正实体。
    """
    idx = RulesIndex.get()
    cores = _core_names(npc_name)
    for q in cores:
        for h in idx.search(q, types=ENRICH_TYPES, k=3):
            if _matches_any(h, cores, require_substr=True):
                return h
    return None


def _core_names(npc_name: str) -> set[str]:
    """核心名：只保留「去最长后缀」后的基础名 + 别名扩展（不含带后缀的完整名）。"""
    base = npc_name
    for suffix in sorted(_SUFFIXES, key=len, reverse=True):
        if npc_name.endswith(suffix):
            base = npc_name[: -len(suffix)]
            break
    return set(_expand(base))


def _matches_any(rec: dict, names: set[str], require_substr: bool) -> bool:
    rec_names = [rec.get("name", ""), rec.get("eng_name", "")]
    for rn in rec_names:
        if not rn:
            continue
        for nm in names:
            if not nm:
                continue
            if require_substr:
                if nm in rn or rn in nm:
                    return True
            else:
                overlap = set(tokenize(nm)) & set(tokenize(rn))
                if nm in rn or rn in nm or len(overlap) >= 2:
                    return True
    return False
