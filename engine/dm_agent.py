"""
DM Agent — 核心演绎引擎（A5 重构后为兼容薄壳）。

- 叙事 prompt 与生成逻辑已迁移至 engine/agents/（NarrativeAgent 为单一实现来源）；
- 本模块保留 generate() 兼容薄壳（等价旧行为：仅 NarrativeAgent，1 次 LLM 调用），
  供 CLI / 既有调用方 / 测试使用；
- run_agent_pipeline() 为完整多 Agent 管线（ActionAnalysis → Rule → Narrative → Status），
  供 run_game_loop（Web API 演示路径）使用。
"""

from __future__ import annotations

from llm.client import call_llm  # noqa: F401 - 保留模块属性，供测试 @patch("engine.dm_agent.call_llm")
from engine.agents.orchestrator import Orchestrator, OrchestratorOutput
from engine.agents.prompts import (  # noqa: F401 - 兼容再导出
    SYSTEM_PROMPT,
    SYSTEM_PROMPT_ZH_HANT,
    SYSTEM_PROMPT_EN,
    _build_system_prompt,
    _build_context,
    _build_messages,
)


def generate(
    player_input: str,
    game_state: dict,
    chapter_data: dict,
    all_npcs: dict,
    conversation_history: list[dict],
    summary_memory: str = "",
    temperature: float = 0.8,
    max_retries: int = 3,
    output_language: str = "zh-Hans",
    world_setting: str = "奇幻世界",
    technology_level: str = "未知",
) -> tuple[str, list[dict]]:
    """
    调用 DM Agent 生成回复（兼容薄壳：等价旧的单 NarrativeAgent 行为）。

    Returns
    -------
    (narrative, events) 二元组
    """
    out = Orchestrator(agents=Orchestrator._legacy_set()).run(
        player_input=player_input,
        game_state=game_state,
        chapter_data=chapter_data,
        all_npcs=all_npcs,
        conversation_history=conversation_history,
        summary_memory=summary_memory,
        temperature=temperature,
        max_retries=max_retries,
        output_language=output_language,
        world_setting=world_setting,
        technology_level=technology_level,
    )
    return out.narrative, out.events


def run_agent_pipeline(
    config: dict | None,
    player_input: str,
    game_state: dict,
    chapter_data: dict,
    all_npcs: dict,
    conversation_history: list[dict],
    summary_memory: str = "",
    temperature: float = 0.8,
    max_retries: int = 3,
    output_language: str = "zh-Hans",
    world_setting: str = "奇幻世界",
    technology_level: str = "未知",
) -> OrchestratorOutput:
    """
    完整多 Agent 管线（供 run_game_loop 使用）。

    按 config.agents.enabled 启用 Agent；默认全量：
    ActionAnalysis → Rule（可短路否决）→ Narrative → Status。
    """
    return Orchestrator.for_config(config).run(
        player_input=player_input,
        game_state=game_state,
        chapter_data=chapter_data,
        all_npcs=all_npcs,
        conversation_history=conversation_history,
        summary_memory=summary_memory,
        temperature=temperature,
        max_retries=max_retries,
        output_language=output_language,
        world_setting=world_setting,
        technology_level=technology_level,
        config=config,
    )
