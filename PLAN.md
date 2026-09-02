# AI-DM 完善计划（v2，含 Agent 化重构）

> 项目总览：AI Dungeon Master —— 中文文字冒险游戏引擎（RPG + 海龟汤双模式）。
> 三层架构：React+TS+Vite+Zustand 前端 → FastAPI+WebSocket 后端 → Python 引擎 → YAML/JSON/SQLite 数据。
> 本文档是用户已确认的路线图。所有决策记录于 `communicate.md`。

## 阶段 A：P0 修复

| 项 | 状态 | 内容 |
|---|---|---|
| A1 | ✅ 完成 | **模块乱码目录合并**：`modules/鍖楀搴熷/`、`modules/鎽嗘/` 是含完整翻译的权威版本，已无损合并为 `modules/north_ruins/`、`modules/bai_zheng/`；旧子集 `RPG/北境废墟`、`turtle/摆正` 删除；`config.yaml` 的 `active_module` 改为模块 id `bai_zheng`。**顺带修复**：CLI 原先拼 `modules/摆正`（不存在）直接崩溃的 bug |
| A2 | ✅ 完成 | **Web RPG 输出语言 Bug**：`run_game_loop` 未透传 `output_language`，Web 端无论选什么语言都输出中文。已加参数并透传。**深层根因**：system prompt/context 模板/状态摘要全硬编码中文，仅追加语言指令压不过 DeepSeek 的中文倾向 → 已**完整本地化**（三语言 system prompt、context 模板标签、状态摘要标签）。实测：en-US 英文 / zh-Hans 简体 / zh-Hant 繁体 输出正确 |
| A3 | ✅ 完成 | **前端构建 + Web 冒烟**：`node_modules` 为 macOS 拷贝缺 win32 二进制 → `npm install` 补齐；`npm run build` 成功（`tsc` 零错误，60 modules，815ms）；`server.py` 挂载 `dist`；API + WebSocket 端到端冒烟通过，三语言叙事输出正确 |

## 阶段 A5：Agent 化重构（已完成）

**用户确认**：进程内模块化编排架构（忠实 PPTX 多智能体构想，但无外部框架、延迟可控）。
**实现**：`engine/agents/` 包（ActionAnalysis[LLM] / Rule[代码] / Narrative[LLM] / Status[代码] / Orchestrator），
`generate()` 为兼容薄壳（等价旧行为），`run_game_loop` 走完整管线并输出 `agent_trace`。
**验证**：51/51 测试全绿（+15 新增）；真实 LLM 冒烟——4-agent trace 结构正确、三语言输出正确、
非法动作由 RuleAgent 确定性否决（仅 1 次 LLM，零叙事成本）。

### A5 二期（5etools-cn 规则库接入）— 已完成

**规则来源**：`reference/5etools-cn`（D&D 5e 中文 SRD，浅克隆自 github.com/tjliqy/5etools-cn，~360MB，已 gitignore）。

- **RAG 索引**：`scripts/build_rules_index.py` 提取 8,761 条记录（怪物 4539 / 法术 936 / 物品 2428 /
  种族 160 / 背景 161 / 职业 30 / 专长 276 / 状态 30 / 语言 201）→ `data/rules_index.json`（6.8MB，已 gitignore）。
  `engine/agents/rules_index.py`：拉丁词 + CJK 二元组分词、倒排索引、IDF 加权、别名扩展（模块↔5e 翻译差异桥接，如 哥布林↔地精）。
- **WorldLoreAgent**（[RAG]，确定性零 LLM）：从行动目标/物品/章节场景/NPC 名提取查询词 → 检索索引 →
  格式化为「世界设定参考」注入叙事上下文。
- **NPCAgent**（[规则驱动]，确定性零 LLM）：为场景 NPC 构建演绎指导（模块数据 + 5e 实体增强；
  「哥布林斥候」→ 地精怪物全数据），注入叙事上下文。
- **接线**：Orchestrator 全量 6-agent（action_analysis→rule→npc→world_lore→narrative→status）；
  config.agents.enabled 增 `npc`/`world_lore` + `rules_index` 路径；`_build_messages` 增 lore/npc hint。
- **验证**：62/62 测试全绿（+11 新增：RAG 索引/WorldLore/NPC）；真实 LLM 冒烟——6-agent 管线、
  RAG 检索地精设定、NPC 5e 增强、叙事引用规则数据全部生效。

### A5 二期扩展（WorldLore 语义增强 + NPC 对话 LLM）— 已完成

- **WorldLore 语义增强**：检索到记录后由 LLM（低温 0.3、小 token 250）把 top-k 片段**合成为连贯设定简报**，
  失败降级为原始检索格式。实测：5 条地精记录 → 「古堡废墟中，腐朽的气息与杂草缠绕…」连贯简报
- **NPC 对话 LLM 生成**：当行动目标为场景 NPC（talk/interact）时，NPCAgent 依据模块数据 + 5e 增强 +
  玩家话语，LLM 生成该 NPC 的**台词与行为提示**（本地化 prompt，温度 0.6），注入叙事「直接采用」。
  实测：老猎人巴尔德的独白被叙事原文采纳。非对话回合 NPC 零 LLM
- **成本**：合法回合 LLM 次数 2→3（行动解析 + WorldLore 合成 + 叙事）；对话回合 +1（NPC 台词）
- **验证**：75/75 测试全绿（+4：合成/降级/对话/非对话零调用）；真实 LLM 冒烟通过

### 架构

```
Orchestrator (DM Agent)                ← 协调流程，决定输出
├─ ActionAnalysisAgent  [LLM]   玩家自由文本 → 结构化意图（动作/目标/道具）
├─ RuleAgent            [代码]  沙箱规则校验（复用 script_loader）+ 合法性判定
├─ WorldLoreAgent       [RAG]   世界设定 + NPC 背景检索，交叉引用（Agent-Based Arbitration）
├─ NarrativeAgent       [LLM]   高温(0.8–1.0) 生成叙事（复用现有 generate 提示词）
├─ NPCAgent             [LLM]   可选：按人设/好感度生成 NPC 对话
└─ StatusAgent          [代码]  事件后状态校验 / 一致性检测
```

- **双轨处理**：先规则检查（RuleAgent），后叙事生成（NarrativeAgent）——与现有 checkpoint 硬谓词+LLM 校准一脉相承。
- **统一接口**：`class XAgent: def run(ctx: AgentContext) -> AgentResult`。
- **可演示**：API 响应附加 `agent_trace[]`（每个 agent 的输入/输出/耗时），课程演示可展开查看。

### 实现步骤

1. `engine/agents/` 包：基类 `AgentContext`/`AgentResult` + 各 agent 实现
2. Orchestrator 封装现有 `generate()`，**保持 `run_game_loop` 签名不变**（API/CLI 零破坏）
3. ActionAnalysis 输出结构化意图，喂给 RuleAgent 校验
4. WorldLoreAgent：从 `story.yaml`/`npcs.yaml` 构建 lore 索引 + 关键词检索
5. StatusAgent：事件应用后校验状态一致性并上报 trace
6. `agent_trace` 注入 WS/REST 响应；可选 `/api/game/agent-trace` 端点
7. 单测 + 端到端冒烟

### 验收标准

- [ ] 现有 36 个测试全绿，`run_game_loop` 接口不变
- [ ] 每回合能产出 `agent_trace`，演示可读
- [ ] 玩家输入解析（动作/对象）在规则校验中真实生效
- [ ] 延迟在可接受范围（单回合 LLM 调用 ≤ 3 次）

## 阶段 B：数据健康（已完成）

- **B1** ✅ 数据卫生：`.gitignore` 增 `data/*.db` / `data/saves/` / `data/memory/` / `data/rules_index.json` / `reference/`；运行时数据（存档/DB/记忆）从 git 索引移除（磁盘保留），仅模板文件入库
- **B2** ✅ 启动自检：`scripts/check_health.py`（Python 版本 / API Key / 模块清单 / active_module / 5e 规则库与 RAG 索引 / 前端产物），Web 启动自动打印未通过项
- **B3** ✅ README 全面更新（模块 id、Web 启动、Agent 管线、5e 规则库拉取、自检、清理）
- **B4** ✅ **DB 人物快照 bug 修复**：`character_snapshots.player_name` 全局 UNIQUE → `UNIQUE(session_id, turn_number)`；新增存量库自动迁移（检测含 player_name 列的唯一索引 → 重建表保数据）；写入改 `INSERT OR REPLACE`；顺带修复 `_conn()` 连接泄漏（原生 sqlite3 with 不 close → Windows 文件锁 WinError 32）

## 阶段 C：Web 前端完善

- **C1** ✅ 前端构建产物 + 单页集成（A3 完成）
- **C2** ✅ **Agent trace 可视化**：WS `agent_trace` 类型接线 + `AgentTrace.tsx` 可折叠面板（每条 DM 消息展示各 Agent 的名称/状态/LLM 次数/耗时/输入输出），构建验证通过
- **C3** ✅ **交互引导 + 语言选择**：
  - 语言选择 UI（简体/繁体/English 分段选择器，localStorage 持久化，`startGame`/`onNewGame` 真实透传）
  - 下一步提示：输入框上方快捷行动 chips（按 game_mode 提供，点击预填）
  - 章节推进 banner：`chapter_advance` 消息渲染为醒目卡片（📖 章节推进 + 新章节名 + 转场文本）
  - 验证：tsc 零错误、构建成功、en-US 开局 `ui_language=en-US` 生效

## 阶段 D：工程化（已完成）

- **D1** ✅ CLI/API 逻辑去重：新建 `engine/turtle_soup_core.py`（`process_question_core` 单回合核心），
  CLI `run_lateral_thinking` 与 API `process_question` 共用；删除约 180 行重复（提示/门判定辅助方法）；移除死代码
- **D2** ✅ 配置校验 + 依赖锁定：`requirements.txt` 精确版本锁定、新增 `requirements-dev.txt`、
  `.env.example`、健康自检增「配置结构」校验（8/8）、`npm audit fix`（8→4 漏洞，postcss 高危已修；
  react-router 高危需升级 7.x，记为延后项）
- **D3** ✅ 结构化日志 + 统一错误码：`engine/logger.py`（统一日志格式，诊断 print → logging：
  llm/client、NarrativeAgent、db_manager）；`engine/errors.py`（ErrorCode 枚举 + error_detail）；
  WS/REST 错误响应统一 `{error_code, message}`（实测 REST 404 AI_DM_1001、WS AI_DM_2001）

---

## 执行记录

- 2026-08-14：A1、A2、A3 完成（见 communicate.md）；A5 决策落地。阶段 A 全部完成 ✅
- 2026-08-14：A5 Agent 化重构完成——`engine/agents/` 包 + Orchestrator + agent_trace；51/51 测试全绿；真实 LLM 冒烟通过
- 2026-08-14：阶段 C2 Agent trace 可视化完成——`AgentTrace.tsx` 可折叠面板，WS 接线 + 构建验证通过
- 2026-08-14：阶段 C3 完成——语言选择 UI（持久化生效）、下一步提示 chips、章节推进 banner；阶段 C 全部完成 ✅
- 2026-08-14：阶段 B 完成——B1 数据卫生（gitignore + 运行时数据出库）、B2 启动自检、B3 README 更新、B4 DB 快照约束修复 + 连接泄漏修复；66/66 测试全绿
- 2026-08-15：阶段 D 完成——D1 海龟汤 CLI/API 核心去重（turtle_soup_core）、D2 依赖锁定 + 配置校验 + npm audit、D3 结构化日志 + 统一错误码；71/71 测试全绿。**全部阶段（A/A5/B/C/D）完成 ✅**
- 2026-08-15：A5 二期扩展完成——WorldLore LLM 合成 + NPC 对话 LLM 生成；75/75 测试全绿，真实 LLM 冒烟通过（NPC 台词被叙事原文采纳）
- 2026-08-15：**一键启动 EXE 打包完成**——`dist/AI_DM.exe`（73MB，PyInstaller onefile）。路径 frozen-aware 化（`engine/app_paths.py`：资源读解包目录/数据写 EXE 旁目录）；启动器 `launcher.py`（自动开浏览器，UTF-8 修复 GBK 控制台崩溃）；5e RAG 索引内置，运行数据写 EXE 旁；排除 streamlit 瘦身
- 2026-08-15：**角色创建模块补齐**——后端本有完整 DnD 5e 角色创建器但前端未接入。新增 `pages/CharacterCreate.tsx`（角色列表选角开局 + 创建表单：种族/职业/背景/属性 roll·point_buy·custom）；`useGameApi` 封装角色 API；`startGame` 带角色名。修复 `_get_character_db_path` 分叉 bug（legacy 根 game.db vs data/game.db → 角色不存在）；75/75 测试全绿 + E2E 通过
- 2026-08-14：A2 深入修复——发现语言 bug 根因是 prompt 全中文硬编码，已完整本地化三语言（system prompt / context / 状态摘要）
- 2026-08-14：前端构建修复——`node_modules` 为 macOS 拷贝，缺 win32 rollup 原生二进制，`npm install` 补齐后构建成功
- 2026-08-14：发现 DB 人物快照 UNIQUE 约束 bug → 列入阶段 B4
