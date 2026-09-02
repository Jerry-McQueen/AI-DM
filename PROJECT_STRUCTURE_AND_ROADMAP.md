# AI_DM 项目完整梳理与改进方向

**最后更新**: 2026-04-12 | **版本**: v0.2 (测试版) → v1.0 (规划中)

---

## 📋 第一部分：整体项目结构

### 1.1 核心价值定位

**目标用户**: 桌面角色扮演（TRPG）爱好者、文字冒险游戏玩家

**核心产品**:
- **AI地下城主（AI Dungeon Master）** — 由AI主持的交互式文本游戏引擎
- 支持两种游戏模式：自由探索RPG vs 逻辑推理海龟汤
- 支持多语言（简中/繁中/英文）+ 模组化内容

**关键特性**:
| 特性 | 现状 | 成熟度 |
|------|------|-------|
| RPG模式（叙事+事件驱动） | ✅ 已实现 | 🌟🌟🌟 80% |
| 海龟汤模式（问答+Gate) | ✅ 已实现 | 🌟🌟 60% |
| 多语言支持 | ✅ 已实现 | 🌟🌟 65% |
| 角色创建系统(DnD 5e) | ✅ 已实现 | 🌟🌟 70% |
| 数据库持久化 | ✅ 已实现 | 🌟🌟 75% |
| Web UI界面 | ⏳ 进行中 | 🌟 40% |

---

### 1.2 技术栈全景

```
┌─────────────────────────────────────────────────────────────┐
│                    前端层 (Frontend)                         │
│  ┌──────────────────────────────────────────────────────┐  │
│  │  React 18 + TypeScript + Vite                        │  │
│  │  • Tailwind CSS (响应式UI)                           │  │
│  │  • Zustand (全局状态管理)                            │  │
│  │  • WebSocket (实时交互)                             │  │
│  └──────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────┘
                          ⬇️ HTTP/WebSocket
┌─────────────────────────────────────────────────────────────┐
│                   API网关层 (Gateway)                        │
│  ┌──────────────────────────────────────────────────────┐  │
│  │  FastAPI (Python) + CORS                             │  │
│  │  • RESTful 路由 + WebSocket 支持                     │  │
│  │  • 会话管理 (单用户模式)                             │  │
│  │  • 静态文件服务                                      │  │
│  └──────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────┘
                          ⬇️ Python 对象交互
┌─────────────────────────────────────────────────────────────┐
│              虚拟世界引擎层 (Game Engine)                    │
│  ┌─────────────────────────────────────┐                    │
│  │ DM Agent (演绎代理)                 │                    │
│  │ • 三层Prompt构建                    │                    │
│  │ • LLM调用 (DeepSeek)               │                    │
│  │ • 结构化输出解析 (JSON)            │                    │
│  └─────────────────────────────────────┘                    │
│  ┌─────────────────────────────────────┐                    │
│  │ Event Processor (确定性状态更新)     │                    │
│  │ • 事件处理 + 去重                   │                    │
│  │ • 数值校验 + 上限控制               │                    │
│  │ • 数据库持久化                      │                    │
│  └─────────────────────────────────────┘                    │
│  ┌─────────────────────────────────────┐                    │
│  │ State Manager (游戏状态管理)         │                    │
│  │ • 人物、背包、世界状态              │                    │
│  │ • Checkpoint检查点系统              │                    │
│  │ • 记忆压缩 (三层记忆)               │                    │
│  └─────────────────────────────────────┘                    │
│  ┌─────────────────────────────────────┐                    │
│  │ Game Session (会话管理)              │                    │
│  │ • 模组加载                          │                    │
│  │ • NPC管理                           │                    │
│  │ • 存档/读档                         │                    │
│  └─────────────────────────────────────┘                    │
└─────────────────────────────────────────────────────────────┘
                          ⬇️ YAML定义 + SQL操作
┌─────────────────────────────────────────────────────────────┐
│                    数据层 (Data Layer)                       │
│  ┌──────────────────────┐    ┌──────────────────────────┐  │
│  │  YAML 模组定义       │    │  SQLite 游戏数据库      │  │
│  │                      │    │                          │  │
│  │ • story.yaml         │    │ • sessions (会话)      │  │
│  │ • chapters/xxx.yaml  │    │ • character_snapshots  │  │
│  │ • npcs.yaml          │    │ • npc_attributes       │  │
│  │ • manifest.yaml      │    │ • events/logs          │  │
│  │                      │    │ • relationship logs    │  │
│  └──────────────────────┘    └──────────────────────────┘  │
│  ┌──────────────────────────────────────────────────────┐  │
│  │ 存档存储 (data/saves/)                               │  │
│  │ • save_game.json + save_game.json.bak               │  │
│  │ • session_memory.json                               │  │
│  └──────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────┘
```

---

### 1.3 文件目录解析

```
AI_DM/
├── 📄 config.yaml              # ⚙️ 全局配置（模组选择、LLM设置、语言）
├── 📄 main.py                  # 🎮 单人CLI主程序入口
├── 📄 run_web.py               # 🌐 Web服务启动脚本
│
├── 🗂️ api/                     # FastAPI 后端
│   ├── server.py               # 应用主体、中间件、路由注册
│   ├── game_session.py         # GameSession 类（会话控制）
│   ├── schemas.py              # Pydantic数据模型
│   └── routes/
│       ├── game.py             # RESTful 游戏接口
│       ├── modules.py          # 模组列表接口
│       └── ws.py               # WebSocket 实时通信
│
├── 🗂️ engine/                  # 核心游戏引擎
│   ├── dm_agent.py             # DM演绎代理（LLM交互）
│   ├── event_processor.py      # 事件处理与状态更新
│   ├── game_state.py           # 游戏状态的读/写/初始化
│   ├── checkpoint.py           # 章节推进检查点系统
│   ├── alignment.py            # 检查点的LLM校准引擎
│   ├── memory_manager.py       # 三层记忆管理与压缩
│   ├── script_loader.py        # YAML加载与条件沙箱求值
│   ├── db_manager.py           # SQLite数据库操作
│   ├── i18n.py                 # 国际化与语言管理
│   ├── turtle_soup_agent.py    # 海龟汤问答判断器
│   └── turtle_soup_loop.py     # 海龟汤游戏循环
│
├── 🗂️ llm/                     # LLM集成层
│   ├── client.py               # DeepSeek API客户端（重试机制）
│
├── 🗂️ modules/                 # 📚 游戏模组库
│   ├── 摆正/                   # 海龟汤模组（已完成）
│   │   ├── manifest.yaml
│   │   ├── story.yaml
│   │   ├── npcs.yaml
│   │   ├── chapters/
│   │   │   └── day_1.yaml, day_2.yaml, ...
│   │   └── locales/
│   │
│   ├── 北境废墟/               # RPG 模组（进行中）
│   │   ├── manifest.yaml
│   │   ├── story.yaml
│   │   ├── npcs.yaml
│   │   ├── chapters/
│   │   └── locales/
│   │
│   └── turtle/                 # 海龟汤基础模板目录
│
├── 🗂️ frontend/                # 🎨 React Web前端
│   ├── src/
│   │   ├── App.tsx
│   │   ├── components/         # UI组件（ChatPanel、GateProgress等）
│   │   ├── hooks/              # React自定义Hook（useGameApi、useGameSocket）
│   │   ├── pages/              # 页面组件（GameView、ModuleSelect）
│   │   ├── store/              # Zustand 状态管理
│   │   ├── styles/             # Tailwind CSS
│   │   └── types/              # TypeScript类型定义
│   ├── dist/                   # 构建输出（部署用）
│   ├── package.json
│   └── vite.config.ts
│
├── 🗂️ tests/                   # 单元测试
│   ├── test_checkpoint.py
│   ├── test_dm_agent.py
│   ├── test_event_processor.py
│   ├── test_memory_manager.py
│   └── ...
│
├── 🗂️ data/                    # 💾 游戏数据目录
│   ├── game.db                 # SQLite数据库文件
│   ├── game_state_template.json
│   ├── saves/
│   │   ├── 摆正/ or 北境废墟/
│   │   │   ├── save_game.json
│   │   │   ├── save_game.json.bak
│   │   │   └── session_memory.json
│   │
│   └── memory/
│       └── session_memory.json
│
├── 🗂️ locales/                 # 🌐 全局多语言资源
│   ├── app.zh-Hans.yaml        # 简体中文
│   ├── app.zh-Hant.yaml        # 繁体中文
│   └── app.en-US.yaml          # 英文
│
├── 📄 requirements.txt          # Python依赖
├── 📄 character_creator.py      # DnD 5e角色创建器 (独立模块)
├── 📄 .env                      # 环境变量（API密钥）
└── 📄 communicate.md            # 指挥官↔执行者通信日志
```

---

## 📊 第二部分：使用流程与关键数据流

### 2.1 RPG模式的核心流程

```
玩家输入 (player_input)
    ⬇️
┌─────────────────────────────────────────┐
│ DM Agent 构建三层Prompt Context         │
│ • Layer 1: 游戏状态 (state_summary)     │
│   └─> 人物/背包/世界状态快照            │
│ • Layer 2: 记忆系统 (memory_context)    │
│   └─> 最近10轮对话 + 压缩总结           │
│ • Layer 3: 章节指南 (chapter_guide)     │
│   └─> 演绎指南、当前NPC信息、红线      │
└─────────────────────────────────────────┘
    ⬇️
┌─────────────────────────────────────────┐
│ 调用 LLM (DeepSeek)                     │
│ model: deepseek-chat                    │
│ temp: 0.8 (创意叙事)                    │
│ max_tokens: 1024                        │
└─────────────────────────────────────────┘
    ⬇️
LLM 返回结构化JSON:
{
  "narrative": "生动的场景描述 (200-400字)",
  "events": [
    {"type": "stat_change", "target": "hp", "value": -5},
    {"type": "item_gain", "target": "金币", "value": 50},
    {"type": "npc_status", "target": "NPC名", "value": "dead"}
  ]
}
    ⬇️
┌─────────────────────────────────────────┐
│ Event Processor 处理事件                │
│ 1. 事件去重 (同轮同target仅一次)       │
│ 2. 事件验证 (item数量≤10, gold≤50)    │
│ 3. 状态更新 (inventory/stats/flags)    │
│ 4. 数据库记录 (event_logs表)           │
└─────────────────────────────────────────┘
    ⬇️
┌─────────────────────────────────────────┐
│ 记忆管理                                │
│ 每8轮触发一次：                         │
│ • 最近10轮对话压缩成 3-5 项摘要        │
│ • 通过 LLM 智能浓缩 (temp=0.2)         │
│ • 存入 memory表                         │
└─────────────────────────────────────────┘
    ⬇️
┌─────────────────────────────────────────┐
│ Checkpoint 检查点系统                   │
│ 1. 检查硬条件 (谓词判定)                │
│ 2. 检查软条件 (LLM校准, temp=0.3)      │
│ 3. 若满足 → 推进章节                   │
└─────────────────────────────────────────┘
    ⬇️
┌─────────────────────────────────────────┐
│ 自动存档                                │
│ • 保存 game_state 到 JSON               │
│ • 保存 character_snapshot 到 SQLite     │
│ • 备份机制 (.bak 文件)                 │
└─────────────────────────────────────────┘
    ⬇️
返回给玩家: narrative + game_state + ui_state
```

### 2.2 海龟汤模式的核心流程

```
玩家提问 (player_question)
    ⬇️
┌─────────────────────────────────────────┐
│ Turtle Soup Agent 评判答案              │
│ • 对照 answer_rules 规则库              │
│ • 调用 LLM 判断: 是/不是/现在不能说    │
│ • 生成 裏世界 沙箱叙事                  │
└─────────────────────────────────────────┘
    ⬇️
┌─────────────────────────────────────────┐
│ Gate Detection (解锁关键真相)            │
│ 检查当前问题是否触发了任何 Gate        │
│ • Gate: 玩家需要发现的关键事实          │
│ • trigger: 问题关键词匹配规则           │
│ • 每个Gate解锁一次，不重复              │
└─────────────────────────────────────────┘
    ⬇️
若所有 Gates 已解锁:
    ⬇️
┌─────────────────────────────────────────┐
│ 章节推进（类似RPG的Checkpoint）        │
│ • 自动进入下一日或终章                 │
│ • 显示 story_conclusion 结尾叙述       │
└─────────────────────────────────────────┘
    ⬇️
返回给玩家: answer + hidden_world_narrative + gate_progress
```

### 2.3 数据流中的关键数据对象

#### GameState (JSON) 结构
```javascript
{
  "player": {
    "name": "玩家名",
    "race": "种族",
    "class": "职业",
    "level": 5,
    "stats": {"hp": 30, "mp": 20, ...},
    "skills": ["剑术", "侦查"],
    "experience": 1000
  },
  "inventory": {
    "equipment": [{"name": "剑", "count": 1}],
    "backpack": [{"name": "药瓶", "count": 3}],
    "gold": 250
  },
  "world": {
    "current_location": "王城",
    "time": "傍晚",
    "discovered_locations": ["王城", "森林"]
  },
  "relationships": {
    "NPC名": {
      "attitude": "friendly",
      "attitude_override": null,
      "status": "alive",
      "hp_current": 50,
      "hp_max": 50
    }
  },
  "progress": {
    "current_chapter": 2,
    "turn_count": 15,
    "story_flags": {"接受任务1": true},
    "checkpoints": [...]
  }
}
```

#### Database Schema (SQLite)

**关键表**:
- `sessions` — 游戏会话记录
- `character_snapshots` — 人物状态快照 (D&D 5e: 24列)
- `npc_attributes` — NPC属性快照 (D&D 5e: 25列)
- `event_logs` — 事件日志
- `memory` — 压缩记忆片段

---

## 🎮 第三部分：使用场景与流程

### 3.1 玩家游戏流程

```
1️⃣ 启动游戏
   python main.py
   
2️⃣ 选择模组与语言
   • 首次运行弹出语言选择
   • 读取 config.yaml 的 active_module
   
3️⃣ 开始或继续游戏
   • /new → 新档
   • 直接输入 → 继续存档
   
4️⃣ 与AI互动
   • 宾驿行动 (RPG): 输入 → AI生成叙事 + 事件 → 状态更新
   • 提出问题 (海龟汤): 输入 → AI判断 → 显示答案与隐藏叙事
   
5️⃣ 高级命令
   /save    — 手动保存
   /state   — 查看人物状态
   /history — 查看对话
   /quit    — 退出（自动保存）
```

### 3.2 模组作者的创建流程

```
1️⃣ 创建模组目录
   modules/新模组/
   
2️⃣ 编写YAML定义
   • manifest.yaml  — 基础信息（game_mode, module_id）
   • story.yaml     — 世界设定与初始状态
   • npcs.yaml      — NPC数据库
   • chapters/      — 每章指南 (演绎指南、checkpoint配置、answer_rules)
   
3️⃣ 配置多语言
   • 创建 locales/zh-Hans/, zh-Hant/, en-US/
   • 放置对应YAML文件
   
4️⃣ 在 config.yaml 中设置
   active_module: "新模组"
   
5️⃣ 测试
   python main.py
```

---

## 🔧 第四部分：当前与已解决的关键问题

### 4.1 已完成的重大优化

| 问题 | 解决方案 | 完成时间 |
|------|--------|--------|
| NPC属性在大模型中快速丢失 | 数据库持久化 + 事件日志 | v0.2 |
| 长对话中记忆爆炸 | 三层记忆压缩系统 | v0.2 |
| 通用RPG属性无法匹配DnD5e标准 | Schema标准化 + JSON字段 | 最近 ✅ |
| 不同模组属性结构不一致 | 统一character_snapshots + npc_attributes | 最近 ✅ |
| 模组编写难以覆盖所有语言 | Locale系统 + i18n引擎 | v0.1 |

### 4.2 已知限制与下一版本计划

| 限制 | 原因 | v1.0 改进计划 |
|------|------|-------------|
| 单会话功能 | FastAPI `app.state.active_session` 全局单例 | 改用会话ID + 用户认证 |
| 无用户账户系统 | 原型阶段不需要 | OAuth2 + 用户数据库 |
| 前端离线依赖旧API | 前端/后端开发分离 | 实现完整RESTful API |
| YAML中难以编写复杂逻辑 | 脚本沙箱执行安全性考量 | 安全的DSL语言或Lua集成 |
| 没有官方Web UI | UI开发复杂性高 | v1.0 发布完整Web UI |

---

## 🚀 第五部分：改进路线图（优先级排序）

### 🔴 P0 - 核心稳定性（必须做）

#### 1. **前后端API完整对接**
- **现状**: 前端仅在本地调试，API路由未全覆盖
- **目标**: 完整的RESTful API + WebSocket实时通信
- **关键任务**:
  - [ ] 实现 `POST /api/game/action` 处理玩家输入
  - [ ] 实现 `GET /api/game/state` 返回当前游戏状态
  - [ ] 实现 `GET /api/modules` 列表接口
  - [ ] 完成WebSocket对聊天消息实时推送
  - [ ] 前端改用 `api/hooks/useGameApi.ts` 替代mock数据
- **难度**: ⭐⭐⭐ 中等

#### 2. **测试覆盖与容错**
- **现状**: 单元测试不完整，生产环境容易崩溃
- **目标**: 90% 业务代码覆盖率 + 故障自动恢复
- **关键任务**:
  - [ ] 补充 event_processor 单元测试（边界情况）
  - [ ] 补充 dm_agent LLM mock测试
  - [ ] 添加集成测试（完整游戏循环）
  - [ ] 实现数据库事务 + 容错回滚
  - [ ] 添加错误日志监控（Sentry集成可选）
- **难度**: ⭐⭐ 较容易

#### 3. **角色创建与存档联动**
- **现状**: character_creator.py 独立，未与游戏存档系统集成
- **目标**: 玩家用DnD创建器生成角色 → 自动保存到 character_snapshots
- **关键任务**:
  - [ ] 扩展 GameSession 添加 `create_character_from_dnd5e()` 方法
  - [ ] 修改 new_game() 流程支持从创建器导入人物
  - [ ] 前端添加角色创建向导页面
  - [ ] 同步到SVG角色卡预览
- **难度**: ⭐⭐ 较容易

---

### 🟠 P1 - 功能完善（重要且高价值）

#### 4. **多用户与会话管理**
- **现状**: 全局 `app.state.active_session` 单例
- **目标**: 支持多用户并发，每用户独立会话
- **关键任务**:
  - [ ] 设计会话ID生成 + 过期管理
  - [ ] 改写 api/game_session.py 支持会话隔离
  - [ ] 添加可选的轻量级用户认证（JWT token）
  - [ ] 前端保存会话token + 自动重连
  - [ ] 添加会话超时与清理机制
- **难度**: ⭐⭐⭐ 中等
- **价值**: 支持Web多人游玩、展示服务

#### 5. **性能优化与缓存**
- **现状**: 每次请求都重新加载模组YAML、查询数据库
- **目标**: 在线用户数20+ 时保持响应 <1s
- **优化项**:
  - [ ] 模组数据缓存 (LRU缓存或Redis)
  - [ ] NPC信息缓存 (与 `all_npcs` 字典复用)
  - [ ] 记忆查询分页 (避免加载全部历史)
  - [ ] LLM请求并发 (目前单轮同步等待)
  - [ ] 数据库连接池 (replace `sqlite3.connect` with Pool)
- **难度**: ⭐⭐⭐ 中等
- **价值**: 必须，否则Web部署不可用

#### 6. **模组编辑工具与可视化**
- **现状**: 模组全用手工YAML编写，无编辑工具
- **目标**: 降低模组作者门槛
- **可选方案**:
  - **方案A (简单)**: 提供Chrome插件或Web表单，自动生成YAML
  - **方案B (复杂)**: 开发完整的可视化模组编辑器（类Twine）
- **建议**: v1.0 先实现方案A，方案B放v2.0
- **难度**: ⭐⭐⭐⭐ 较难（主要是UI设计）

---

### 🟡 P2 - 体验优化（可选，长期收益）

#### 7. **移动端适配**
- **现状**: 前端Tailwind，理论支持移动端，但未测试
- **优化**:
  - [ ] 测试移动端布局（iPhone 12/Android）
  - [ ] 优化触屏按钮大小 (最少 44x44px)
  - [ ] 实现虚拟键盘友好的输入框
  - [ ] 添加PWA支持（离线缓存、主屏快捷方式）
- **难度**: ⭐⭐ 较容易
- **ROI**: 高（移动玩家众多）

#### 8. **语音交互（实验性）**
- **现状**: 纯文本输入/输出
- **目标**: 支持语音提问 + TTS朗读叙事
- **技术栈**:
  - 前端: Web Speech API (输入) + Web Audio API (输出)
  - 后端: 集成TTS服务 (如微软Azure、Google Cloud)
- **难度**: ⭐⭐⭐ 中等
- **ROI**: 低（用户需求未明确）

#### 9. **社交功能**
- **目标**: 玩家分享进度、存档、排行榜
- **功能**:
  - [ ] 游戏记录导出为可分享的故事文本
  - [ ] 简单排行榜（完成度、生存天数）
  - [ ] 多人回合制合作模式（可选）
- **难度**: ⭐⭐⭐ 中等
- **ROI**: 中等（提高留存率）

---

### 🔵 P3 - 技术与架构（需要，但不紧急）

#### 10. **代码重构与文档完善**
- **现状**: 快速原型开发，文档与代码质量参差不齐
- **目标**: 可维护的生产代码
- **任务**:
  - [ ] 补充关键模块的docstrings（dm_agent, event_processor）
  - [ ] 统一日志输出格式与级别
  - [ ] 提取magic数字到constants.py
  - [ ] 重构 script_loader.py 的沙箱求值逻辑
  - [ ] 完善 API文档（Swagger/OpenAPI）
- **难度**: ⭐ 较容易
- **收益**: 提高代码可维护性

#### 11. **数据库迁移与扩展**
- **现状**: SQLite 简单，但多用户并发有限
- **可选升级路径**:
  - v1.0: 保持SQLite（本地部署/小规模）
  - v2.0: 支持PostgreSQL（云部署/大规模）
  - 实现ORM（SQLAlchemy）统一数据访问层
- **难度**: ⭐⭐⭐ 中等
- **优先级**: 低（暂不需要）

#### 12. **Webhook与第三方集成**
- **场景**: 允许模组通过Webhook调用外部API
- **例子**: 调用天气API获取实时天气、Discord通知等
- **难度**: ⭐⭐ 较容易
- **优先级**: 低（非核心需求）

---

## 📈 第六部分：质量指标与成功标准

### 6.1 技术指标

| 指标 | 当前 | v1.0目标 | 测量方法 |
|------|------|--------|--------|
| API响应时间 | 2-5s | <1s | 平均RTT |
| 测试覆盖率 | 45% | 90% | pytest coverage |
| 部署可用性 | 本地CLI | 云部署+Web | 部署时间 |
| 并发用户数 | 1 | 20+ | 压力测试 |
| 日志级别 | 混乱 | 标准化 | 日志查询 |

### 6.2 用户体验指标

| 指标 | 当前 | v1.0目标 |
|------|------|--------|
| 游戏首次体验时间 | 5分钟 | <2分钟 |
| 新模组创建难度 | 高（手写YAML） | 中（可视化编辑器） |
| 客户端崩溃率 | 5% | <0.1% |
| 用户留存率（7日） | 未知 | >30% |

---

## 🎯 第七部分：开发策略与优先顺序建议

### 7.1 推荐的开发顺序

**第1阶段（1个月）— 稳定性基础**
```
Week 1-2: P0-1 前后端API对接 + 基础测试
Week 3: P0-2 角色创建与存档联动
Week 4: 集成测试 + 本地验证
👉 交付物: 完整CLI工作流 + 基础Web UI
```

**第2阶段（2个月）— 功能完善**
```
Week 5-6: P1-4 多用户会话系统
Week 7: P1-5 性能优化 + 缓存
Week 8: P1-6 模组编辑工具（方案A）
👉 交付物: 支持20用户并发的云部署版本
```

**第3阶段（1.5个月）— 体验与生态**
```
Week 9: P2-7 移动端适配
Week 10: P3-10 代码重构与文档
Week 11: P2-9 社交功能（可选）
👉 交付物: v1.0 正式版
```

### 7.2 团队分工建议

```
总架构师（1人）
  ├─ 核心引擎维护
  ├─ 技术方案评审
  └─ 版本规划

后端开发（2-3人）
  ├─ API完成 + 测试
  ├─ 会话系统 + 性能优化
  └─ 数据库迁移

前端开发（1-2人）
  ├─ Web UI完善
  ├─ 移动端适配
  └─ 组件库建设

模组团队（2-3人）
  ├─ 编写"摆正"完整版本
  ├─ 开发"北境废墟"RPG
  └─ 模组编辑工具设计
  
QA/测试（1人）
  ├─ 测试框架建设
  ├─ 自动化测试
  └─ 性能测试
```

---

## 📚 第八部分：关键代码位点与扩展指南

### 8.1 添加新游戏模式的步骤

假设要添加"塔罗占卜"模式：

**步骤1**: 定义manifest
```yaml
# modules/塔罗占卜/manifest.yaml
module_id: "tarot_divination"
game_mode: "tarot"  # 新模式
entry_chapter: "reading_1"
title:
  zh-Hans: "塔罗占卜"
```

**步骤2**: 编写游戏循环
```python
# engine/tarot_agent.py
def run_tarot(game_session: GameSession):
    while True:
        user_input = input(">> ")
        if user_input == "/quit":
            break
        # 生成塔罗卡形象 + 解读
        result = generate_tarot_reading(user_input)
        print(result)
```

**步骤3**: 在main.py中注册
```python
# main.py
from engine.tarot_agent import run_tarot

if manifest["game_mode"] == "tarot":
    run_tarot(game_session)
```

### 8.2 自定义LLM提供者

替换DeepSeek为OpenAI/Anthropic：

```python
# llm/client.py 改写

def call_llm(messages, **kwargs):
    if os.getenv("LLM_PROVIDER") == "openai":
        return openai.ChatCompletion.create(...)
    elif os.getenv("LLM_PROVIDER") == "deepseek":
        return deepseek_client.chat.completions.create(...)
```

### 8.3 扩展事件类型

添加新事件类型"天气变化"：

```python
# engine/event_processor.py

def _handle_weather_change(event: dict, game_state: dict) -> dict:
    world = game_state.setdefault("world", {})
    world["weather"] = event.get("value", "unknown")
    return game_state

_HANDLERS["weather_change"] = _handle_weather_change
```

然后在prompt中告知DM：
```python
# dm_agent.py 的 SYSTEM_PROMPT 中添加
- weather_change: 天气变化。target=天气类型(晴朗/下雨/暴雪), value=null
```

---

## 🔗 第九部分：关键参考链接与文档

### 内部文档
- [CLAUDE.md](./CLAUDE.md) — 项目核心设计文档
- [README.md](./README.md) — 玩家快速开始指南
- [README_FOR_DEVELOPERS.md](./README_FOR_DEVLEOPERS.md) — 开发者接口文档
- [DATABASE_SETUP.md](./DATABASE_SETUP.md) — 数据库初始化指南
- [communicate.md](./communicate.md) — 指挥官↔执行者通信记录

### 外部技术栈
- [FastAPI官方文档](https://fastapi.tiangolo.com)
- [React 18官方](https://react.dev)
- [Tailwind CSS文档](https://tailwindcss.com)
- [SQLite最佳实践](https://www.sqlite.org/bestpractice.html)
- [DeepSeek API](https://api.deepseek.com)

---

## ✅ 总结

### 现阶段（v0.2）
✅ 核心游戏循环   ✅ 双模式支持   ✅ 数据库基础   ✅ 多语言i18n   
⚠️ Web部署不可用   ⚠️ 测试覆盖低   ⚠️ 单用户限制

### v1.0愿景（6个月内可达）
✅ 完整Web UI   ✅ 多用户支持   ✅ 云部署   ✅ 模组编辑工具   
✅ 90%测试覆盖   ✅ 性能优化   ✅ 移动端友好

### 长期生态
🔮 官方模组市场   🔮 社交排行榜   🔮 语音交互   🔮 第三方SDK   
🔮 跨平台支持

---

**文档维护**: 本文档每周周一更新，记录最新进展
**最后更新**: 2026-04-12 | **维护者**: Claude (AI架构师)
