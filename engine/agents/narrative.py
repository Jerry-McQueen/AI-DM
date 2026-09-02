"""NarrativeAgent — 叙事生成（LLM）。

承接原 engine.dm_agent.generate 的全部逻辑（prompt 构建 + LLM 调用 +
JSON 解析 + 重试 + 兜底），作为叙事逻辑的单一实现来源。
"""

from __future__ import annotations

import json

from engine.agents.base import BaseAgent
from engine.agents.prompts import _build_messages
from engine.logger import get_logger


class NarrativeAgent(BaseAgent):
    name = "narrative"
    _logger = get_logger("agent.narrative")

    def _run(self, ctx) -> dict:
        messages = _build_messages(
            ctx.player_input,
            ctx.game_state,
            ctx.chapter_data,
            ctx.all_npcs,
            ctx.conversation_history,
            summary_memory=ctx.summary_memory,
            output_language=ctx.output_language,
            world_setting=ctx.world_setting,
            technology_level=ctx.technology_level,
            action_hint=_format_action_hint(ctx.action_intent),
            lore_hint=(ctx.lore or {}).get("text"),
            npc_hint=ctx.npc_guide,
            npc_dialogue_hint=ctx.npc_dialogue,
            combat_hint=ctx.combat_hint,
        )

        for attempt in range(1, ctx.max_retries + 1):
            raw = self._llm(
                messages=messages,
                temperature=ctx.temperature,
                max_tokens=1024,
                response_format={"type": "json_object"},
            )

            try:
                cleaned = raw.strip()
                if cleaned.startswith("```"):
                    cleaned = cleaned.split("\n", 1)[-1]
                    if cleaned.endswith("```"):
                        cleaned = cleaned[:-3]
                    cleaned = cleaned.strip()
                parsed = json.loads(cleaned)
                narrative = parsed.get("narrative", "")
                events = parsed.get("events", [])

                if not isinstance(narrative, str) or not narrative:
                    raise ValueError("narrative 为空或类型错误")
                if not isinstance(events, list):
                    events = []

                validated_events = []
                for e in events:
                    if isinstance(e, dict) and "type" in e and "target" in e:
                        validated_events.append({
                            "type": e["type"],
                            "target": e["target"],
                            "value": e.get("value"),
                        })

                return {"narrative": narrative, "events": validated_events}

            except (json.JSONDecodeError, ValueError, KeyError) as e:
                if attempt < ctx.max_retries:
                    self._logger.warning("JSON 解析失败(第%s次): %s，重试中", attempt, e)
                else:
                    self._logger.error("JSON 解析在 %s 次后仍失败，返回原始文本", ctx.max_retries)
                    if raw and raw.strip():
                        return {"narrative": raw, "events": []}
                    return {"narrative": "（DM 陷入沉思...请再试一次）", "events": []}

        return {"narrative": "（DM 陷入沉思...请再试一次）", "events": []}


def _format_action_hint(action_intent: dict | None) -> str | None:
    """把结构化行动意图转为叙事 prompt 的提示注入。无意图返回 None。"""
    if not action_intent:
        return None
    parts = []
    if action_intent.get("action"):
        parts.append(f"action={action_intent['action']}")
    if action_intent.get("target"):
        parts.append(f"target={action_intent['target']}")
    if action_intent.get("item"):
        parts.append(f"item={action_intent['item']}")
    if not parts:
        return None
    return ", ".join(parts)
