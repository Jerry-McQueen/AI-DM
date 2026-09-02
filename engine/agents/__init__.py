"""多 Agent 编排包（A5）。

编排 Agent 注册表：按名称实例化，供 Orchestrator / config 使用。
"""

from engine.agents.action_analysis import ActionAnalysisAgent
from engine.agents.base import AgentContext, AgentResult, BaseAgent
from engine.agents.combat import CombatAgent
from engine.agents.narrative import NarrativeAgent
from engine.agents.npc import NPCAgent
from engine.agents.orchestrator import Orchestrator, OrchestratorOutput
from engine.agents.rule import RuleAgent
from engine.agents.status import StatusAgent
from engine.agents.world_lore import WorldLoreAgent

__all__ = [
    "AgentContext",
    "AgentResult",
    "BaseAgent",
    "Orchestrator",
    "OrchestratorOutput",
    "ActionAnalysisAgent",
    "RuleAgent",
    "CombatAgent",
    "NPCAgent",
    "WorldLoreAgent",
    "NarrativeAgent",
    "StatusAgent",
]

AGENT_BY_NAME = {
    "action_analysis": ActionAnalysisAgent,
    "rule": RuleAgent,
    "combat": CombatAgent,
    "npc": NPCAgent,
    "world_lore": WorldLoreAgent,
    "narrative": NarrativeAgent,
    "status": StatusAgent,
}


def build_agents(enabled: list[str] | None) -> list[BaseAgent]:
    """按名称列表构建 Agent 实例；None 或空 → 全量（排除二期占位）。"""
    if not enabled:
        return [AGENT_BY_NAME[n]() for n in AGENT_BY_NAME]
    return [AGENT_BY_NAME[n]() for n in enabled if n in AGENT_BY_NAME]
