# A5 Agent 化重构 —— 详细设计文档

> **版本**：v1.0（待用户审阅）
> **日期**：2026-08-14
> **架构决策**（用户已确认）：进程内模块化编排；每个 Agent 为 Python 类，统一 `run()` 接口；
> 规则/状态类 Agent 用确定性代码（零成本零延迟），创意类 Agent 用 LLM；编排器协调流程；
> API 响应附加 `agent_trace[]` 供课堂演示。
> **排期**：紧接阶段 A（A1/A2/A3 已完成）之后。

---

## 1. 目标与约束

### 1.1 目标
把当前单体 `generate()`（dm_agent.py 一次 LLM 调用产出 narrative+events）重构为**显式多 Agent 管线**，
忠实 PPTX 提案的多智能体构想，同时：
1. 玩家自由文本 → **结构化意图**（动作/对象/道具），供规则层精确校验；
2. **先规则后叙事**（双轨处理）——合法动作才生成叙事，非法动作确定性否决；
3. 每个 Agent 的输入/输出/耗时**可观测**（`agent_trace`），用于课堂演示；
4. 为二期（WorldLore RAG、NPC Agent）预留清晰的扩展点。

### 1.2 硬约束
- `run_game_loop` 签名与返回值**不变** —— API（WebSocket/REST）与 CLI 零破坏；
- 现有 36 个测试全绿是验收基线；
- 单回合 LLM 调用次数 ≤ 3（ActionAnalysis 1 次 + Narrative 1 次 + 可选的失败重试），延迟可控；
- 不引入外部 Agent 框架（LangGraph 等）—— 轻量、可演示、契合现有架构；
- 不改变模块内容（story/chapter/npc YAML 原样）。

---

## 2. 架构总览

```
                       ┌──────────────────────────────────────────────┐
                       │            Orchestrator (DM Agent)           │
                       │  协调流程 · 维护 AgentContext · 产出最终输出  │
                       └──────────────────────────────────────────────┘
                                        │
              ┌─────────────────────────┼─────────────────────────────┐
              ▼                         ▼                             ▼
   ┌────────────────────┐   ┌────────────────────┐   ┌────────────────────┐
   │ ActionAnalysisAgent │   │    RuleAgent       │   │   NarrativeAgent   │
   │       [LLM]         │──▶│       [代码]        │──▶│       [LLM]        │
   │ 自由文本→结构化意图  │   │ 合法性校验/否决      │   │ 生成叙事(本地化)    │
   └────────────────────┘   └────────────────────┘   └────────────────────┘
                    ▲                                  │
                    │                                  ▼
                    │                      ┌────────────────────┐
                    │                      │    StatusAgent     │
                    └──────────────────────│       [代码]        │
                                           │ 事件后状态一致性校验 │
                                           └────────────────────┘

  二期预留（不在本期实现，但架构已支持）：
   WorldLoreAgent  [RAG]  世界设定+NPC 背景检索，交叉引用（Agent-Based Arbitration）
   NPCAgent        [LLM]  按人设/好感度生成 NPC 对话
```

**数据流（正常回合）**：
```
player_input
  → Orchestrator 构建 AgentContext（游戏状态/章节/NPC/记忆/lang/trace 缓冲）
  → ActionAnalysisAgent.run()  → 结构化意图 {action, target, item, confidence}
  → RuleAgent.run()            → 校验结果 {legal: bool, reason, 否决叙事 or 放行}
      · illegal → 直接产出"否决叙事"（复用现有红线/物品检查逻辑），跳过 Narrative
  → NarrativeAgent.run()       → narrative + events（复用已本地化的 dm_agent prompt）
  → StatusAgent.run()          → 对 events 应用后的状态做一致性校验，追加 warning
  → Orchestrator 汇总 → (narrative, events, trace)
```

**降级策略**：任一 LLM Agent 解析失败 → 回退到当前 `generate()` 行为（保底不回归）；
任一代码 Agent 抛异常 → catch 并记入 trace，不阻断流程。

---

## 3. 核心抽象

### 3.1 `AgentContext`（回合上下文，贯穿全管线）
```python
@dataclass
class AgentContext:
    player_input: str                 # 原始玩家输入
    game_state: dict                  # 深拷贝，供各 agent 只读/派生
    chapter_data: dict
    all_npcs: dict
    conversation_history: list[dict]
    summary_memory: str
    output_language: str              # zh-Hans / zh-Hant / en-US
    world_setting: str
    technology_level: str
    trace: list[dict]                 # 累积的 agent_trace（各 agent 追加自己的记录）
    config: dict | None = None        # 温度/重试等运行参数
```

### 3.2 `AgentResult`（统一返回值）
```python
@dataclass
class AgentResult:
    data: dict                        # 该 agent 的结构化产出（各 agent 定义自己的 key）
    trace: dict                       # {agent, status, input_excerpt, output_summary, llm_calls, elapsed_ms}
    error: str | None = None
```

### 3.3 `BaseAgent`（统一接口）
```python
class BaseAgent:
    name: str                         # "action_analysis" / "rule" / "narrative" / "status"
    def run(self, ctx: AgentContext) -> AgentResult: ...
    # 子类只需实现 run()；BaseAgent 负责：
    #  - 计时、trace 生成、异常包装（try/except → error 字段，不抛）
```

### 3.4 `Orchestrator`
```python
class Orchestrator:
    def __init__(self, agents: list[BaseAgent] | None = None): ...
    def run(self, player_input, game_state, chapter_data, all_npcs,
            conversation_history, summary_memory="", output_language="zh-Hans",
            world_setting="奇幻世界", technology_level="未知",
            temperature=0.8, max_retries=3) -> OrchestratorOutput:
        ...
@dataclass
class OrchestratorOutput:
    narrative: str
    events: list[dict]
    trace: list[dict]
```

---

## 4. 各 Agent 详细设计

### 4.1 ActionAnalysisAgent（行动解析）— [LLM]
- **职责**：把玩家自由文本解析为结构化意图，供规则层精确判断。
- **输入**：`ctx.player_input` + 当前可用物品/技能/位置（从 `game_state` 提取）。
- **输出** `data`：
```json
{
  "action": "move | talk | attack | use_item | examine | interact | other",
  "target": "对象名（物品/NPC/地点，可为空）",
  "item": "使用的物品名（可为空）",
  "confidence": 0.0-1.0,
  "reasoning": "一句话解析理由"
}
```
- **Prompt 设计**（每语言本地化，同 A2 方案）：给定玩家输入与合法物品/技能列表，输出 JSON。
  - 强制：`item` 必须来自合法物品列表，否则置空并降低 confidence；`target` 优先匹配已知 NPC/位置名。
- **失败处理**：JSON 解析失败 → 返回兜底意图 `{action:"other", confidence:0}`，RuleAgent 放行，NarrativeAgent 兜底（等同现状行为）。

### 4.2 RuleAgent（规则校验）— [代码]
- **职责**：确定性校验意图合法性，实现"先检查后描述"双轨处理的第一轨。
- **输入**：`ctx` + ActionAnalysis 的 `data`。
- **输出** `data`：
```json
{
  "legal": true/false,
  "reason": "校验通过" 或 具体否决原因,
  "veto_narrative": "当 legal=false 时，由确定性文案生成的否决叙事（如'你摸向腰间，但那里什么都没有'）"
}
```
- **校验规则**（复用现有逻辑，不重复造轮子）：
  | 规则 | 实现来源 |
  |---|---|
  | 物品合法性：`use_item` 的 item 必须在背包/装备 | `script_loader` / 现有 generate 内联逻辑 |
  | 红线关键词命中 → 重生成（保留现状） | `main.py` redline 检查 |
  | NPC 目标存在性 | `get_chapter_npcs` |
  | 场景可移动性 | `game_state.world.discovered_locations` |
  | 事件边界（数量上限、N 个/属性/轮） | `event_processor` 现有规则 |
- **否决叙事**：当 `legal=false`，RuleAgent 直接产出否决叙事（代码生成，零 LLM 成本），管线跳过 NarrativeAgent。
  - 否决文案按语言本地化（zh-Hans/zh-Hant/en-US 三份）。

### 4.3 NarrativeAgent（叙事生成）— [LLM]
- **职责**：在规则校验通过后，生成叙事 + events（**复用 A2 已本地化的 dm_agent prompt**，不重写）。
- **输入**：`ctx`（完整 context block）+ ActionAnalysis 意图（作为额外提示注入，帮助模型聚焦动作）。
- **输出** `data`：`{"narrative": str, "events": [{"type","target","value"}]}`。
- **实现**：内部调用 `dm_agent._build_messages` / `generate` 的现有 prompt 构建与 LLM 调用、JSON 解析、重试逻辑。**把现有 `generate()` 的 body 迁移进 NarrativeAgent**，保留全部边界处理。
- **保持事件纪律**：现有 event 生成纪律规则原样保留。

### 4.4 StatusAgent（状态校验）— [代码]
- **职责**：Narrative 产出 events 并应用后，校验 `game_state` 一致性，追加 warnings。
- **输入**：`ctx`（events 应用后的 game_state）+ Narrative 的 events。
- **输出** `data`：`{"warnings": ["..."]}`。
- **校验项**：
  | 校验 | 说明 |
  |---|---|
  | 物品数量边界（≤10 / 金币 ≤500） | 复用 `event_processor` 上限 |
  | 未知 NPC 引用 | events 中 target 不在 known NPC → 警告 |
  | HP/MP 非负 | clamp 检查 |
  | 状态字段缺失 | `game_state` 必备 key 存在性 |
- **后续**：warning 汇入 trace；若启用严格模式（默认关闭），可强制重生成——本期仅记录，不阻断。

### 4.5 Orchestrator 流程（详细时序）
```
run()
 1. ctx = AgentContext(...)
 2. action = ActionAnalysis.run(ctx)                # LLM 1
 3. rule = RuleAgent.run(ctx, action)
    if not rule.data.legal:
        return OrchestratorOutput(narrative=rule.data.veto_narrative,
                                  events=[], trace=ctx.trace)   # 零 LLM
 4. narr = NarrativeAgent.run(ctx, action)          # LLM 2
    if narr.error: retry ≤ max_retries（复用现有重试）
 5. status = StatusAgent.run(ctx, events=narr.data.events)
 6. return OrchestratorOutput(narrative, events, trace)
```

### 4.6 二期预留（本期只搭框架，不实现）
```python
class WorldLoreAgent(BaseAgent):   # 预留占位：检索 world lore + NPC 背景，注入 NarrativeAgent
    ...
class NPCAgent(BaseAgent):         # 预留占位：按 NPC 人设生成对话片段
    ...
```
- `engine/agents/__init__.py` 暴露注册表 `AGENT_REGISTRY`；Orchestrator 支持按配置启用/禁用 Agent
  （`config.yaml` 新增 `agents.enabled: [action_analysis, rule, narrative, status]`，二期加 `world_lore`/`npc`）。

---

## 5. `agent_trace` 设计

### 5.1 单条 trace 结构
```json
{
  "agent": "action_analysis",
  "status": "ok | error | skipped",
  "input_excerpt": "玩家输入前 60 字",
  "output": "结构化产出摘要（≤200 字）",
  "llm_calls": 1,
  "llm_ms": 812,
  "total_ms": 821
}
```

### 5.2 注入点
- **WS game_response**：新增字段 `agent_trace: list[dict]`（`api/schemas.py` 更新 `WSGameResponse`）；
- **REST**（可选，A5 二期）：`GET /api/game/agent-trace` 返回最近一回合 trace；
- **CLI**：`verbose` 模式打印 trace（默认关闭，不打扰体验）。

### 5.3 演示用途
- 前端可折叠面板展示"本次回合各 Agent 干了什么"（输入→校验→叙事→状态）；
- 课堂讲解多 Agent 协作与降级策略时直接可看。

---

## 6. 兼容性保证

| 层 | 影响 | 保障 |
|---|---|---|
| `run_game_loop` | 不变 | Orchestrator 在内部替换 `generate()` 调用，签名/返回值原样 |
| `main.py` CLI | 不变 | 走 run_game_loop / 直调 generate 的路径不动 |
| `game_session.py` | 不变（+trace 透传） | process_rpg_turn 返回值增 `agent_trace` 字段 |
| 现有测试 | 全绿 | 36 测试不依赖内部 generate 实现细节 |
| 模块内容 | 不变 | 不碰 YAML |

**迁移策略**：`dm_agent.generate()` 保留为"兼容薄壳"——内部委托 Orchestrator（关闭 trace 时行为与现有一致），
确保任何直接调用方无感知。

---

## 7. 文件结构与改动清单

```
engine/agents/
  __init__.py            # 注册表 AGENT_REGISTRY
  base.py                # AgentContext / AgentResult / BaseAgent
  orchestrator.py        # Orchestrator + OrchestratorOutput
  action_analysis.py     # ActionAnalysisAgent
  rule.py                # RuleAgent（含本地化否决文案）
  narrative.py           # NarrativeAgent（承接现有 generate body）
  status.py              # StatusAgent
  world_lore.py          # (二期) WorldLoreAgent 占位
  npc.py                 # (二期) NPCAgent 占位
  prompts/               # 各 LLM agent 的本地化 prompt
    action_analysis.{zh-Hans,zh-Hant,en-US}.md
    narrative.py         # 复用 dm_agent 已有 prompt（不重复维护）

改动文件：
  engine/dm_agent.py     # generate() 改为委托 Orchestrator 的兼容薄壳（保留导出）
  api/schemas.py         # WSGameResponse 增 agent_trace
  api/game_session.py    # 透传 agent_trace
  api/routes/ws.py       # 无需改（response 由 game_session 生成）
  config.yaml            # 新增 agents.enabled（默认全开，排除二期占位）
  tests/                 # 新增 test_agents.py / test_orchestrator.py
```

---

## 8. 验收标准与测试策略

### 8.1 验收
- [ ] 36 现有测试全绿
- [ ] `run_game_loop` 接口签名不变，REST/WS/CLI 行为与 A 阶段一致
- [ ] 非法动作（如"使用背包里没有的物品"）→ RuleAgent 确定性否决叙事，**零 LLM 调用**（trace 可见）
- [ ] 合法动作 → ActionAnalysis→Narrative→Status 全链路，`agent_trace` 含 4 条记录
- [ ] 三语言下 ActionAnalysis / 否决文案 / Narrative 输出语言正确（en 英文 / 简中 / 繁中）
- [ ] 任一 Agent 失败 → 降级兜底，不崩溃不卡死

### 8.2 测试策略
- **单测（mock LLM）**：
  - `ActionAnalysisAgent`：合法/非法输入 → 意图结构正确；LLM 返回非 JSON → 兜底
  - `RuleAgent`：物品缺失 / NPC 不存在 / 移动不可达 / 红线 → 各自 legal=false + 否决文案
  - `StatusAgent`：越界事件 → warning 产出
  - `Orchestrator`：`legal=false` 短路（断言 **无 LLM 调用**）；LLM 失败降级
- **集成（mock LLM + 真 state）**：`run_game_loop` 全链路，断言返回结构与 trace 存在
- **手动冒烟**：真实 DeepSeek，三语言各跑一回合，检查 trace 与输出语言

---

## 9. 风险与取舍

| 风险/取舍 | 说明 | 缓解 |
|---|---|---|
| ActionAnalysis 增加 1 次 LLM 调用（延迟） | 每回合 LLM 次数 1→2（规则放行时） | 只对 RPG 生效；非法动作反而更快（零 LLM）；ActionAnalysis 用低温度(0.3)、max_tokens 小(120) |
| 解析失败降级 | ActionAnalysis JSON 解析失败 → 意图兜底 | RuleAgent 放行兜底意图，行为等同现状 |
| 与 generate() 双实现漂移 | NarrativeAgent 承接 generate body，generate 变薄壳 | 单一实现来源（NarrativeAgent 持有逻辑，generate 委托） |
| prompt 重复维护 | 否决文案/解析 prompt 新增多语言 | 集中在 `engine/agents/prompts/`，复用 A2 的本地化模式 |

---

## 10. 依赖与前置

- 无需新第三方依赖（LLM 调用复用 `llm/client.py`）。
- 前置：A2 的 prompt 本地化已就绪（NarrativeAgent 直接复用）。
- config.yaml 变更（`agents.enabled`）有默认值，向后兼容。

---

*设计待用户审阅。确认后按第 7 节改动清单实现，先测试后冒烟。*
