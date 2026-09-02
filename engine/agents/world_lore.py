"""WorldLoreAgent — 世界设定 RAG 检索（确定性代码，零 LLM）。

基于 5etools-cn 规则索引，从当前上下文（行动目标/物品/章节场景/NPC 名）
提取查询词，检索相关怪物/法术/物品/种族/背景/职业/专长/状态，
格式化为设定参考注入叙事上下文（Agent-Based Arbitration 的基础）。
"""

from __future__ import annotations

from engine.agents.base import BaseAgent
from engine.agents.rules_index import RulesIndex, format_records
from engine.logger import get_logger

_logger = get_logger("agent.world_lore")

# 检索范围：所有有实质内容的规则集合
SEARCH_TYPES = [
    "monster", "spell", "item", "race", "background", "class", "feat", "condition",
]
MAX_QUERIES = 4
MAX_RECORDS = 5

_SYNTH_PROMPTS = {
    "zh-Hans": """你是世界设定简报撰写员。根据检索到的 5e 规则片段，写一段 100-160 字的简洁世界设定简报，供地下城主叙事时参考。必须保留关键的规则/数值事实（如怪物类型、挑战等级、特性、法术效果），语言通顺连贯，不要编造片段中没有的信息。

玩家行动背景: {context}

检索片段:
{records}

简报:""",
    "zh-Hant": """你是世界設定簡報撰寫員。根據檢索到的 5e 規則片段，寫一段 100-160 字的簡潔世界設定簡報，供地下城主敘事時參考。必須保留關鍵的規則/數值事實（如怪物類型、挑戰等級、特性、法術效果），語言通順連貫，不要編造片段中沒有的資訊。

玩家行動背景: {context}

檢索片段:
{records}

簡報:""",
    "en-US": """You are a world-lore briefing writer. Based on the retrieved 5e rule snippets, write a concise 100-160 word world-lore briefing for the Dungeon Master to use in narration. Preserve key mechanical facts (creature type, CR, traits, spell effects). Be coherent; do not invent information absent from the snippets.

Player action context: {context}

Retrieved snippets:
{records}

Briefing:""",
}


class WorldLoreAgent(BaseAgent):
    name = "world_lore"

    def _run(self, ctx) -> dict:
        queries = _build_queries(ctx)
        if not queries:
            ctx.lore = {"text": "", "query": [], "records": []}
            return {"query": [], "count": 0, "text": ""}

        idx = RulesIndex.get()
        seen: set[tuple] = set()
        records: list[dict] = []
        for q in queries[:MAX_QUERIES]:
            hits = idx.search(q, types=SEARCH_TYPES, k=2)
            for h in hits:
                key = (h.get("type"), h.get("name"), h.get("source"))
                if key in seen:
                    continue
                seen.add(key)
                records.append(h)
            if len(records) >= MAX_RECORDS:
                break

        records = records[:MAX_RECORDS]
        # 语义增强：LLM 将检索片段合成为连贯设定简报（失败降级为原始格式）
        synthesized = self._synthesize(ctx, queries, records) if records else None
        text = synthesized or format_records(records)
        ctx.lore = {"text": text, "query": queries, "records": records,
                    "synthesized": bool(synthesized)}
        return {"query": queries, "count": len(records), "text": text,
                "synthesized": bool(synthesized),
                "trace_summary": f"RAG 检索({len(records)}条"
                + (", LLM合成" if synthesized else "")
                + f", 词:{queries[:3]}): {text[:220]}"}

    def _synthesize(self, ctx, queries: list[str], records: list[dict]) -> str | None:
        """用 LLM 把检索片段合成为连贯设定简报。失败返回 None（降级）。"""
        template = _SYNTH_PROMPTS.get(ctx.output_language, _SYNTH_PROMPTS["zh-Hans"])
        raw = format_records(records, max_text=300)
        context = "；".join(queries[:3])
        try:
            out = self._llm(
                messages=[
                    {"role": "system", "content": template.format(context=context, records=raw)},
                    {"role": "user", "content": f"玩家行动: {ctx.player_input[:80]}"},
                ],
                temperature=0.3,
                max_tokens=250,
            )
            return (out or "").strip() or None
        except Exception as exc:  # noqa: BLE001 - 合成失败降级
            _logger.warning("WorldLore 合成失败，降级为原始检索: %s", exc)
            return None


def _build_queries(ctx) -> list[str]:
    """从上下文提取检索查询词（去重、限长）。"""
    queries: list[str] = []
    seen: set[str] = set()

    def add(q: str):
        q = (q or "").strip()
        if not q or q in seen or len(q) > 40:
            return
        seen.add(q)
        queries.append(q)

    intent = ctx.action_intent or {}
    add(intent.get("target"))
    add(intent.get("item"))

    chapter = ctx.chapter_data.get("chapter", {})
    for field in ("setting", "atmosphere", "time_of_day"):
        add(chapter.get(field))

    npc_pool = chapter.get("npc_pool", [])
    if isinstance(npc_pool, list):
        for n in npc_pool[:3]:
            if isinstance(n, dict):
                add(n.get("name"))
    for nm in list(ctx.all_npcs.keys())[:3]:
        add(nm)

    # 玩家输入里可能的实体词：截取前 12 个字符作为兜底查询
    add(ctx.player_input[:12])
    return queries
