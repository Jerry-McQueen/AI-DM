"""Agent 基础抽象：AgentContext / AgentResult / BaseAgent。

所有 Agent 统一接口：
  result = agent.execute(ctx)
  - execute() 负责计时、LLM 调用计数、异常捕获、trace 生成；
  - 子类只需实现 _run(ctx) -> dict。
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field


@dataclass
class AgentContext:
    """回合上下文，贯穿整个管线，供各 Agent 只读/派生。"""

    player_input: str
    game_state: dict
    chapter_data: dict
    all_npcs: dict
    conversation_history: list[dict]
    summary_memory: str = ""
    output_language: str = "zh-Hans"
    world_setting: str = "奇幻世界"
    technology_level: str = "未知"
    temperature: float = 0.8
    max_retries: int = 3
    trace: list[dict] = field(default_factory=list)
    config: dict | None = None
    # 由 Orchestrator 在管线中填充（供后续 Agent 使用）
    action_intent: dict | None = None  # ActionAnalysis 的结构化意图
    last_events: list[dict] | None = None  # Narrative 产出的 events
    lore: dict | None = None  # WorldLoreAgent 的 RAG 检索结果
    npc_guide: str | None = None  # NPCAgent 的 NPC 演绎指导
    npc_dialogue: str | None = None  # NPCAgent 生成的 NPC 台词（LLM）
    # CombatAgent（确定性引擎）填充：
    combat_hint: str | None = None  # 战斗结算事实块，注入叙事 prompt（权威数值）
    engine_events: list[dict] | None = None  # 引擎直写的状态变更事件（仅 DB 日志）
    # 例外说明：CombatAgent 会就地修改 ctx.game_state（共享 dict 引用），
    # 这是唯一允许写入 game_state 的 Agent——数值权威必须由引擎直写。


@dataclass
class AgentResult:
    """Agent 的统一返回值。"""

    data: dict
    trace: dict
    error: str | None = None


class BaseAgent:
    """Agent 基类。子类设置 name 并实现 _run()。"""

    name: str = "base"

    def execute(self, ctx: AgentContext) -> AgentResult:
        """封装：计时 + 异常捕获 + trace 生成 + 追加到 ctx.trace。不抛异常。"""
        self._llm_calls = 0
        self._llm_ms = 0.0
        start = time.perf_counter()
        try:
            result = self._run(ctx)
            status, error = "ok", None
        except Exception as exc:  # noqa: BLE001 - Agent 失败降级，不阻断管线
            result, status, error = {"error": str(exc)}, "error", str(exc)

        elapsed_ms = (time.perf_counter() - start) * 1000
        trace = {
            "agent": self.name,
            "status": status,
            "input_excerpt": (ctx.player_input or "")[:60],
            "output": self._summarize(result),
            "llm_calls": self._llm_calls,
            "llm_ms": round(self._llm_ms),
            "total_ms": round(elapsed_ms),
        }
        if error:
            trace["error"] = error
        ctx.trace.append(trace)
        return AgentResult(data=result, trace=trace, error=error)

    def _run(self, ctx: AgentContext) -> dict:
        raise NotImplementedError

    def _llm(self, *args, **kwargs):
        """调用 LLM 并计时。

        通过 engine.dm_agent.call_llm 动态解析（而非直接 import），
        保证测试中 @patch("engine.dm_agent.call_llm") 能拦截 LLM 调用。
        """
        from engine import dm_agent

        start = time.perf_counter()
        raw = dm_agent.call_llm(*args, **kwargs)
        self._llm_calls += 1
        self._llm_ms += (time.perf_counter() - start) * 1000
        return raw

    def _summarize(self, result: dict) -> str:
        # Agent 可提供紧凑的 trace_summary；否则取整个结果的前 200 字
        summary = result.get("trace_summary")
        if summary:
            return str(summary)[:260]
        try:
            text = str(result)
        except Exception:  # noqa: BLE001
            return ""
        return text[:200]
