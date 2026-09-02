"""Orchestrator（DM Agent）— 协调多 Agent 管线。

流程：ActionAnalysis → Rule（可短路否决）→ Narrative → Status。
产出 OrchestratorOutput(narrative, events, trace)。

兼容性：
- legacy_set()（仅 NarrativeAgent）用于 generate() 薄壳，行为等价旧实现；
- for_config() 按 config.yaml agents.enabled 构建；默认全量。
"""

from __future__ import annotations

from dataclasses import dataclass, field

from engine.agents.base import AgentContext, BaseAgent
from engine.agents.action_analysis import ActionAnalysisAgent
from engine.agents.combat import CombatAgent
from engine.agents.narrative import NarrativeAgent
from engine.agents.npc import NPCAgent
from engine.agents.rule import RuleAgent
from engine.agents.status import StatusAgent
from engine.agents.world_lore import WorldLoreAgent


@dataclass
class OrchestratorOutput:
    narrative: str = ""
    events: list[dict] = field(default_factory=list)
    trace: list[dict] = field(default_factory=list)


class Orchestrator:
    def __init__(self, agents: list[BaseAgent] | None = None):
        self.agents = agents if agents is not None else self._full_set()

    @staticmethod
    def _full_set() -> list[BaseAgent]:
        return [
            ActionAnalysisAgent(),
            RuleAgent(),
            CombatAgent(),
            NPCAgent(),
            WorldLoreAgent(),
            NarrativeAgent(),
            StatusAgent(),
        ]

    @staticmethod
    def _legacy_set() -> list[BaseAgent]:
        return [NarrativeAgent()]

    @classmethod
    def for_config(cls, config: dict | None) -> "Orchestrator":
        """按配置构建；agents.enabled 存在且非空时只启用指定 Agent。"""
        enabled = (config or {}).get("agents", {}).get("enabled")
        if enabled:
            by_name = {
                "action_analysis": ActionAnalysisAgent,
                "rule": RuleAgent,
                "combat": CombatAgent,
                "npc": NPCAgent,
                "world_lore": WorldLoreAgent,
                "narrative": NarrativeAgent,
                "status": StatusAgent,
            }
            agents = [by_name[n]() for n in enabled if n in by_name]
            if agents:
                return cls(agents)
        return cls(cls._full_set())

    def run(
        self,
        player_input: str,
        game_state: dict,
        chapter_data: dict,
        all_npcs: dict,
        conversation_history: list[dict],
        summary_memory: str = "",
        output_language: str = "zh-Hans",
        world_setting: str = "奇幻世界",
        technology_level: str = "未知",
        temperature: float = 0.8,
        max_retries: int = 3,
        config: dict | None = None,
    ) -> OrchestratorOutput:
        ctx = AgentContext(
            player_input=player_input,
            game_state=game_state,
            chapter_data=chapter_data,
            all_npcs=all_npcs,
            conversation_history=conversation_history,
            summary_memory=summary_memory,
            output_language=output_language,
            world_setting=world_setting,
            technology_level=technology_level,
            temperature=temperature,
            max_retries=max_retries,
            config=config,
        )

        narrative = ""
        events: list[dict] = []

        for agent in self.agents:
            result = agent.execute(ctx)
            if agent.name == "action_analysis":
                ctx.action_intent = result.data
            elif agent.name == "rule":
                if not result.data.get("legal", True):
                    # 双轨处理短路：非法动作确定性否决，跳过叙事（零 LLM）
                    return OrchestratorOutput(
                        narrative=result.data.get("veto_narrative", "……"),
                        events=[],
                        trace=list(ctx.trace),
                    )
            elif agent.name == "combat":
                # 引擎事件并入最终 events（仅日志；数值已由引擎直写 state）
                if result.data.get("engine_events"):
                    events.extend(result.data["engine_events"])
                if result.data.get("error"):
                    print(f"[CombatAgent] 引擎异常（已降级为纯叙事）: {result.data['error']}")
            elif agent.name == "narrative":
                narrative = result.data.get("narrative", "")
                events = result.data.get("events", [])
                ctx.last_events = events
            elif agent.name == "status":
                pass  # warnings 已在 trace 中体现

        return OrchestratorOutput(
            narrative=narrative,
            events=events,
            trace=list(ctx.trace),
        )
