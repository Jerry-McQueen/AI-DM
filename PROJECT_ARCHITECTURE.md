# AI Dungeon Master — 项目架构梳理

**文档版本**: v0.2  
**生成日期**: 2026年4月12日  
**项目类型**: 中文文本冒险游戏引擎 + Web UI  

---

## 一、系统整体架构

```
┌─────────────────────────────────────────────────────────────┐
│                      AI Dungeon Master                        │
├─────────────────────────────────────────────────────────────┤
│                                                               │
│  ┌──────────────┐         ┌──────────────┐                   │
│  │  Web前端      │◄────────►│  FastAPI       │                 │
│  │  (React+TS)   │ WebSocket │  后端          │                 │
│  └──────────────┘         └──────────────┘                   │
│      │                            │                          │
│      │ HTTP + WS                  │ 游戏业务逻辑              │
│      │                            │                          │
│      │                    ┌───────▼──────────┐              │
│      │                    │   Engine Layer     │              │
│      │                    │  (Python核心)     │              │
│      │                    ├───────────────────┤              │
│      │                    │ • DM Agent        │              │
│      │                    │ • 事件处理器      │              │
│      │                    │ • 记忆管理        │              │
│      │                    │ • 检查点评估      │              │
│      │                    │ • 海龟汤逻辑      │              │
│      │                    └───────┬──────────┘              │
│      │                            │                          │
│      │                    ┌───────▼──────────┐              │
│      │                    │  Data Layer       │              │
│      │                    ├───────────────────┤              │
│      │                    │ • GameDB (SQLite) │              │
│      │                    │ • 游戏状态 JSON   │              │
│      │                    │ • 模组 YAML       │              │
│      │                    │ • LLM 调用        │              │
│      │                    └───────────────────┘              │
│      │                                                       │
│      └────────────────────(存档和模组文件)                   │
│                                                               │
└─────────────────────────────────────────────────────────────┘
```

---

## 二、核心层次结构

### 2.1 **前端层** (React + TypeScript)

**位置**: `frontend/src/`

#### 主要页面
| 文件 | 功能 |
|------|------|
| [ModuleSelect.tsx](frontend/src/pages/ModuleSelect.tsx) | 模组选择 & 新游戏/继续游戏 |
| [GameView.tsx](frontend/src/pages/GameView.tsx) | 游戏主界面（包含聊天、侧边栏、工具栏） |

#### 核心组件
| 组件 | 功能 |
|------|------|
| `ChatPanel` | 消息展示 & 聊天输入 |
| `SidePanel` | 角色/状态/NPC关系展示 |
| `Toolbar` | 保存、状态查询、帮助等命令按钮 |
| `SaveManager` | 存档管理（列表、加载、删除） |
| `GateProgress` | 海龜汤模式 Gate 解锁进度条 |
| `SoupTextCard` | 海龜汤答案卡片展示 |
| `MessageList` | 聊天历史消息列表 |
| `InputBar` | 玩家输入框 |

#### 数据流管理
- **状态管理**: Zustand (`gameStore.ts`)
  - `gameState`: 当前游戏状态（玩家、背包、世界状态等）
  - `messages`: 聊天历史
  - `gatesStatus`: 海龜汤 Gate 解锁状态
  - `loading/error`: UI 反馈

- **API Hooks**: 
  - `useGameApi()`: HTTP 请求（启动游戏、加载存档等）
  - `useGameSocket()`: WebSocket 连接（实时游戏循环）

---

### 2.2 **API 层** (FastAPI WebSocket)

**位置**: `api/`

#### 核心路由
| 路由 | 功能 |
|------|------|
| `POST /modules` | 获取可用模组列表 |
| `POST /start` | 启动新游戏或加载存档 |
| `POST /save` | 保存游戏进度 |
| `POST /load-save-list` | 获取存档列表 |
| `WebSocket /ws` | 实时游戏循环（玩家输入→LLM→事件处理→消息推送） |

#### 数据交互
```python
# 游戏启动响应示例
{
  "game_state": { ... },          # 完整游戏状态
  "gates_status": { ... },        # 仅海龜汤模式
  "chapter_info": { ... },        # 当前章节信息
  "module_id": "摆正"
}

# WebSocket 消息
# Player → Server: { "type": "question", "text": "..." }
# Player → Server: { "type": "action", "text": "..." }
# Server → Player: { "type": "narrative", "text": "...", "game_state": {...} }
```

#### 核心文件
- [server.py](api/server.py): FastAPI 应用初始化 + 中间件配置
- [game_session.py](api/game_session.py): 游戏会话状态管理
- [schemas.py](api/schemas.py): Pydantic 数据模型定义
- [routes/game.py](api/routes/game.py): 游戏 HTTP 路由
- [routes/modules.py](api/routes/modules.py): 模组 HTTP 路由
- [routes/ws.py](api/routes/ws.py): WebSocket 主循环

---

### 2.3 **Engine 层** (Python 核心逻辑)

**位置**: `engine/`

#### 核心模块职责

| 模块 | 职责 | 关键函数 |
|------|------|---------|
| **game_state.py** | 游戏状态 CRUD | `load_game_state()` `save_game_state()` `new_game()` |
| **dm_agent.py** | LLM 调用 & 叙事生成 | `generate()` (构建 prompt & 解析 LLM 输出) |
| **event_processor.py** | 事件应用 (item/stat/NPC/flag) | `process_events()` |
| **memory_manager.py** | 三层记忆压缩 | `compress_memory()` (时机: 每8轮) |
| **checkpoint.py** | 章节检查点评估 | `maybe_trigger_checkpoint()` |
| **alignment.py** | LLM 软条件校准 | 低温(0.3)LLM 判定检查点 |
| **turtle_soup_agent.py** | 海龜汤答案裁定 | `judge_question()` (是/不是/现在不能说) |
| **turtle_soup_loop.py** | 海龜汤游戏循环 | `run_lateral_thinking()` + Gate 管理 |
| **script_loader.py** | YAML & 条件沙箱加载 | `load_chapter()`, `load_npcs()` |
| **i18n.py** | 国际化 (简/繁/英) | `t()` 字符串查询 |
| **db_manager.py** | SQLite 数据库外挂 | `GameDB` 类 (可选) |

#### 关键数据流

##### RPG 模式核心流程
```
玩家输入 (例: "拔出长剑攻击怪物")
  ↓
dm_agent.generate()
  ├─ 构建 3 层 prompt
  │  ├─ 游戏状态摘要 (角色/背包/位置)
  │  ├─ 章节演绎指南 (背景/NPC态度/红线)
  │  └─ 历史对话摘要 (最近8轮对话)
  ├─ 调用 LLM 生成 JSON
  │  ├─ narrative: "你拔出长剑...怪物惨叫..."
  │  └─ events: [{"type": "stat_change", "target": "hp", "value": -5}, ...]
  └─ 返回 (叙事, 事件列表)
  ↓
event_processor.process_events()
  ├─ 验证事件 (物品/NPC 有效性)
  ├─ 应用 item_gain/item_lose
  ├─ 应用 stat_change (HP/MP/Gold)
  ├─ 应用 relationship/npc_status
  └─ 更新 game_state
  ↓
memory_manager.compress_memory()  [每8轮触发]
  ├─ 保存短期记忆 (最近10轮对话)
  ├─ 生成摘要 (使用 LLM 压缩前8轮)
  └─ 存档至 session_memory.json
  ↓
checkpoint.maybe_trigger_checkpoint()
  ├─ 评估硬条件 (damage_taken > X 等)
  ├─ 评估软条件 (LLM 判定)
  ├─ 如置信度 > 0.6 → 推进章节
  └─ 自动保存
  ↓
game_state_updated → 推送回前端
```

##### 海龜汤模式核心流程
```
玩家提问 (例: "这个人活着吗?")
  ↓
turtle_soup_agent.judge_question()
  ├─ 检查 answer_rules (规则库)
  ├─ 调用 LLM 生成裏世界叙述
  ├─ 返回: 是 / 不是 / 现在不能说
  └─ 记录问题日志
  ↓
turtle_soup_loop._check_gates()
  ├─ 对照 chapter.gates 检查是否解锁
  ├─ gate.condition: 玩家已提出的问题组合
  └─ 所有 required gates 解锁 → 推进章节
  ↓
game_state_updated → 推送回前端 + 更新 gatesStatus
```

---

### 2.4 **数据层** (YAML 模组 + JSON 状态)

**位置**: `modules/`, `data/`

#### 模组目录结构
```
modules/
  摆正/                    # 海龜汤模组示例
    manifest.yaml          # 模组元数据 (game_mode, entry_chapter)
    story.yaml             # 世界背景 & 默认玩家状态
    npcs.yaml              # NPC 数据库
    chapters/
      day_1.yaml           # 演绎指南 + Gates + Answer Rules
      day_2.yaml
      ...
    locales/
      zh-Hant/             # 繁体本地化
        story.yaml
        chapters/
  
  北境废墟/                # RPG 模组示例
    manifest.yaml
    story.yaml
    npcs.yaml
    chapters/
      chapter_1.yaml
      chapter_2.yaml
```

#### 关键 YAML 结构

##### manifest.yaml
```yaml
game_mode: rpg                    # 或 lateral_thinking
module_id: "北境废墟"
entry_chapter: chapter_1
world_setting: "被诅咒的古代遗迹"
technology_level: 中世纪魔法
```

##### story.yaml
```yaml
world_setting: "..."
player:
  name: 冒险者
  race: 人类
  class: 战士
  level: 1
  hp: { current: 50, max: 50 }
  ...
inventory:
  equipped: { weapon: {...}, armor: {...} }
  backpack: [...]
  gold: 20
```

##### chapters/day_1.yaml (RPG)
```yaml
chapter:
  演绎指南: |
    你是一位资深 DM，正在主持一场冒险...
    [背景设定、NPC 态度、红线等]
  
  checkpoint:
    id: CP1_选择
    predicate: "player.story_flags 包含 'met_elder'"
    soft_condition: "角色已获得足够信息"
```

##### chapters/day_1.yaml (海龜汤)
```yaml
chapter:
  演绎指南: "..."
  answer_rules:
    - pattern: ".*死.*"
      answer: false
      echo: "死亡未在你的故事中"
  gates:
    - id: gate_1
      description: "发现人物身份"
      condition:
        -answers: [".*医生.*", ".*救急.*"]
    - id: gate_2
      required: true
      ...
```

#### 游戏状态 JSON (`data/saves/<module_id>/save_game.json`)
```json
{
  "player": {
    "name": "冒险者",
    "race": "人类",
    "class": "战士",
    "level": 1,
    "hp": { "current": 50, "max": 50 },
    "mp": { "current": 20, "max": 20 },
    "stats": { "strength": 14, "dexterity": 12, "wisdom": 10 },
    "skills": ["剑术", "格挡"]
  },
  "inventory": {
    "equipped": { "weapon": {...}, "armor": {...} },
    "backpack": [{"name": "治疗药水", "quantity": 2, ...}],
    "gold": 20
  },
  "world": {
    "current_location": "北境废墟外围",
    "current_chapter": "chapter_1",
    "time_of_day": "黄昏",
    "visited_locations": [],
    "discovered_locations": ["北境废墟"]
  },
  "relationships": { "NPC名": { "attitude": "friendly", "status": "alive" } },
  "progress": {
    "checkpoints": { "CP1_北境抉择": { "status": "pending" } },
    "active_quests": [...],
    "story_flags": [],
    "turn_count": 0
  }
}
```

#### 会话记忆 JSON (`data/saves/<module_id>/session_memory.json`)
```json
{
  "short_term": [
    { "turn": 1, "role": "assistant", "text": "你进入了废墟..." },
    { "turn": 2, "role": "user", "text": "我查看周围" }
  ],
  "summary": "玩家探索了废墟外围，发现了古老的石碑...",
  "archive": [...]
}
```

---

### 2.5 **LLM 层** (DeepSeek API)

**位置**: `llm/client.py`

#### 核心特性
- **Provider**: DeepSeek (`https://api.deepseek.com`)
- **SDK**: OpenAI-compatible (`openai.OpenAI`)
- **重试策略**: 指数退避 (3次重试)
- **温度配置**:
  - 叙事生成: 0.8 (创意)
  - 检查点校准: 0.3 (严谨)

#### 调用接口
```python
from llm.client import call_llm

response = call_llm(
    system_prompt="你是 DM...",
    user_message="玩家输入...",
    model="deepseek-chat",
    temperature=0.8,
    max_tokens=1024
)
# 返回 LLM 生成的文本
```

---

### 2.6 **SQLite 数据库** (可选外挂)

**位置**: `engine/db_manager.py` → `data/game.db`

#### 核心表
| 表名 | 作用 |
|------|------|
| `sessions` | 游戏会话记录 |
| `character_snapshots` | 角色状态快照 (每次保存) |
| `skills` | 技能获得日志 |
| `items` | 道具字典 (去重) |
| `inventory_snapshots` | 背包快照 |
| `stat_change_log` | 属性变化日志 |
| `item_event_log` | 道具事件日志 |

#### 用途
- **分析**: 玩家行为统计、数据挖掘
- **持久化**: 战役历史、成就解锁记录
- **调试**: 事件回放、状态溯源

---

## 三、核心业务流程

### 3.1 RPG 模式完整流程

```
[游戏启动]
  ↓
选择模组 → 加载 manifest + story → 初始化 game_state
  ↓
[游戏循环]
  分支1: 玩家写入action
    ├─ dm_agent 生成叙事 + 事件
    ├─ event_processor 应用事件更新状态
    ├─ memory_manager 每8轮压缩记忆
    ├─ checkpoint 评估是否推进章节
    └─ 返回 narrative + updated state
  
  分支2: 玩家命令 (/save, /state, /quit, ...)
    ├─ 对应的处理器
    └─ 返回结果或保存文件
  ↓
[游戏结束]
  保存最终状态 → 生成备份
```

### 3.2 海龜汤模式完整流程

```
[游戏启动]
  ↓
加载模組 → 初始化 progress (gates_unlocked, qa_log, ...)
  ↓
[游戏循环]
  玩家提问
    ├─ turtle_soup_agent 裁定 (是/不是/现在不能说)
    ├─ 生成 裏世界叙述（可选）
    ├─ 检查 Gates 是否解锁
    ├─ 所有 required gates 解锁? → 推进到下一章
    └─ 返回答案 + 叙述 + gates_status
  ↓
[过关条件]
  当前章节所有 required gates 全部解锁 → 自动推进下一章
  ↓
[终章抉择]
  最后一章可能有 continue_decisions (玩家选择是否继续)
  ↓
[游戏结束]
  保存最终状态 + 存档
```

---

## 四、关键设计模式

### 4.1 **三层内存机制**
```
短期记忆 (short_term, 最近10轮)
  ├─ 实时保存在 session_memory 中
  └─ 用于 LLM 上下文构建
        ↓
    (每8轮触发)
        ↓
摘要 (summary, 压缩前8轮)
  ├─ 使用 LLM 生成最小化摘要
  └─ 保持重要情节点
        ↓
    (持续增长)
        ↓
存档 (archive, 整个冒险)
  ├─ 存储完整会话日志
  └─ 用于分析 & 重放
```

### 4.2 **事件驱动架构**
```
LLM 生成的事件 JSON   (可信输入，但可能有冲突/边界情况)
  ↓
event_processor 规范化 (验证、去重、应用限制)
  ⬇
game_state 执行       (确定性更新)
  ⬇
checkpoint 评估       (柔性推进逻辑)
  ⬇
storage 持久化
```

### 4.3 **沙箱脚本加载**
```python
# script_loader.py 限制 namespace，防止不安全代码执行
eval(condition_str, {"game_state": ..., "__builtins__": {}}, {})
```

### 4.4 **国际化架构**
```
config.yaml 设置默认语言
  ↓
i18n.load_app_locale() 加载翻译文件
  ↓
模组可提供 locales/ 目录覆盖
  ↓
t(key, language) 查询字符串
```

---

## 五、测试覆盖

**位置**: `tests/`

| 测试文件 | 覆盖范围 |
|---------|---------|
| test_checkpoint.py | 检查点评估逻辑 |
| test_dm_agent.py | LLM 调用 & 事件解析 |
| test_event_processor.py | 事件应用 & 边界情况 |
| test_game_state_safe.py | 存档恢复容错 |
| test_i18n.py | 国际化请求 |
| test_memory_manager.py | 记忆压缩 |
| test_script_loader_i18n.py | YAML 加载 & 国际化 |
| test_turtle_answer_code.py | 海龜汤答案裁定 |
| test_turtle_soup_agent.py | 海龜汤整体流程 |

---

## 六、配置管理

**位置**: `config.yaml`

```yaml
active_module: "摆正"                    # 当前活跃模组
i18n:
  default_language: en-US
  supported_languages: [zh-Hans, zh-Hant, en-US]
  startup_select: true                 # 启动时选择语言
llm:
  provider: deepseek
  model: deepseek-chat
  api_key: ''                          # 或从 .env 读取
  base_url: https://api.deepseek.com
  temperature: 0.8
  temperature_checkpoint: 0.3          # 检查点校准用低温
  max_tokens: 1024
game:
  short_term_memory_turns: 10          # 短期记忆范围
  checkpoint_confidence_threshold: 0.6 # 章节推进置信度
  max_retries: 3                       # LLM 重试次数
memory:
  summary_trigger_turns: 8             # 多少轮后压缩
  summary_min_turns: 4
  summary_context_items: 3             # 摘要包含几个关键点
paths:
  save_dir: data
  memory_dir: data/memory
```

---

## 七、启动与部署

### 7.1 CLI 启动 (主程序)
```bash
python main.py
# ↓ 加载 config.yaml
# ↓ 加载 .env (DeepSeek API Key)
# ↓ 选择语言
# ↓ 选择模組 / 加载存档
# ↓ 开始游戏循环
```

### 7.2 Web 启动 (API Server)
```bash
# 后端
uvicorn api.server:app --host 0.0.0.0 --port 8000

# 前端 (开发)
cd frontend && npm run dev

# 前端 (生产构建)
cd frontend && npm run build
# 生成 frontend/dist → 自动挂载到 API 服务
```

---

## 八、关键开发建议

### 8.1 **添加新模组**
1. 在 `modules/` 创建目录
2. 编写 `manifest.yaml` (设定 game_mode)
3. 编写 `story.yaml` (初始状态)
4. 编写 `npcs.yaml` (NPC 数据库)
5. 在 `chapters/` 编写章节文件
6. 更新 `config.yaml` 的 `active_module`

### 8.2 **定制 DM 行为**
- 修改 `dm_agent.py` 的 `SYSTEM_PROMPT`
- 或在章节 YAML 中定义 `演绎指南` 块
- 注意：`演绎指南` 优先级 > 全局 SYSTEM_PROMPT

### 8.3 **扩展数据库**
- `db_manager.py` 中扩展 Schema
- 在对应处理器中调用 `game_db.INSERT()` 等方法
- **重要**: 所有 DB 调用都是可选的，不影响核心逻辑

### 8.4 **国际化扩展**
1. 在 `locales/` 添加新语言 YAML (e.g., `app.ja.yaml`)
2. 在 `config.yaml` 中注册
3. 模组可在 `modules/<name>/locales/` 提供本地化覆盖

---

## 九、安全与稳定性

### 9.1 **防守线**
| 层级 | 措施 |
|-----|------|
| **LLM 输出** | SYSTEM_PROMPT 铁律 + 红线检查 |
| **事件处理** | 物品/NPC/数值范围验证 + 去重 |
| **脚本加载** | 沙箱隔离 (__builtins__ 清空) |
| **存档恢复** | 自动备份 (.bak) + 双文件容错 |
| **数据库** | SQLite ACID 事务 (可选) |

### 9.2 **容错机制**
- 存档损坏 → 自动切换备份
- LLM 超时 → 指数退避重试
- 事件冲突 → 去重或忽略
- YAML 解析错误 → 详细日志 + 优雅降级

---

## 十、性能特点

| 操作 | 典型延迟 |
|------|---------|
| LLM 叙事生成 | 2-5 秒 |
| 事件处理 | <100ms |
| 检查点评估 | 2-3 秒 (涉及 LLM) |
| 记忆压缩 | 3-5 秒 (涉及 LLM) |
| JSON 序列化 | <10ms |
| WebSocket 推送 | <50ms |

---

## 十一、文件交互矩阵

```
             │ game_state │ 事件处理 │ 检查点 │ 记忆  │ LLM
─────────────┼───────────┼────────┼─────┼──────┼─────
dm_agent     │    ✓      │   ✓    │     │ ✓    │  ✓
event_proc   │    ✓      │        │ ✓   │      │
checkpoint   │    ✓      │   ✓    │     │      │  ✓
memory_mgr   │    ✓      │        │     │      │  ✓
game_session │  ✓ (R)    │        │     │ ✓    │
db_manager   │  (record) │(record)│(log)│      │
script_load  │    ✓      │        │ ✓   │
```

---

## 附录：核心文件一览表

| 路径 | 行数 | 功能 |
|------|------|------|
| main.py | ~300 | 入口 & CLI 循环 |
| api/server.py | ~30 | FastAPI 配置 |
| api/routes/*.py | ~400 | 路由与 WebSocket |
| engine/dm_agent.py | ~200 | LLM 调用 & 事件生成 |
| engine/event_processor.py | ~150 | 事件应用 |
| engine/checkpoint.py | ~100 | 检查点评估 |
| engine/memory_manager.py | ~150 | 短期-摘要-存档 |
| engine/turtle_soup_*.py | ~300 | 海龜汤逻辑 |
| engine/script_loader.py | ~150 | YAML 加载 & 沙箱 |
| engine/game_state.py | ~100 | 状态 CRUD |
| frontend/src/pages/*.tsx | ~300 | UI 页面 |
| frontend/src/components/*.tsx | ~500 | UI 组件 |
| frontend/src/store/gameStore.ts | ~100 | 状态管理 |
| frontend/src/hooks/*.ts | ~150 | WebSocket & API |

---

**总结**: 这是一个三层架构的文本冒险游戏引擎，前端采用 React，后端用 FastAPI + Python，数据存储为 JSON + YAML + SQLite，通过 WebSocket 实现实时游戏循环。核心特性包括两种游戏模式（RPG 与海龜汤）、三层内存机制、事件驱动更新、LLM 驱动叙事，以及完整的国际化支持。
