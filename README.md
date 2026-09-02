# AI Dungeon Master

AI 驱动的中文文字冒险游戏引擎，支持 **RPG** 与 **海龟汤** 两种模式，基于多 Agent 编排 + D&D 5e 规则库（RAG）。

给想直接开玩的玩家。

---

## 1. 这是什么？

`AI_DM` 是一个互动叙事游戏引擎，有两种可玩模式：

- **RPG**：自由行动、战斗、探索、事件驱动推进，叙事由 **多 Agent 管线** 生成（行动解析 → 规则校验 → NPC 演绎 → 世界设定检索 → 叙事 → 状态校验），并依据 **D&D 5e 规则库**（RAG 检索）保持规则一致
- **海龟汤**：只能问问题，系统回答"是/不是/现在不能说"，通过 Gate 解锁章节

当前内置两个模组：

| 模组 | id | 模式 |
|---|---|---|
| 北境废墟 | `north_ruins` | RPG |
| 摆正 | `bai_zheng` | 海龟汤 |

模组目录统一为 `modules/<id>/`（含 `locales/` 多语言覆盖层）。

---

## 2. 环境要求

- Python `3.10+`
- Node.js `18+`（仅 Web 界面需要）
- 可访问 LLM API（默认 DeepSeek）
- 5e 规则库（可选但推荐，RAG 依赖）

安装 Python 依赖：

```bash
cd AI_DM
python -m pip install -r requirements.txt
```

安装前端依赖：

```bash
cd frontend && npm install && npm run build && cd ..
```

### 拉取 5e 规则库（A5 二期，RAG 依据）

```bash
git clone --depth 1 --branch cn2.0 https://github.com/tjliqy/5etools-cn.git reference/5etools-cn
python scripts/build_rules_index.py   # 构建 RAG 索引 → data/rules_index.json
```

---

## 3. 配置（首次必看）

编辑 `config.yaml`：

1. **选择模组**：`active_module` 填**模块 id**（`north_ruins` 或 `bai_zheng`）
2. **API Key**（二选一）：
   - `config.yaml` → `llm.api_key`
   - `.env` → `DEEPSEEK_API_KEY=你的key`
3. **Agent 编排**：`agents.enabled` 列表控制启用的 Agent（行动解析/规则/NPC/世界设定/叙事/状态）

---

## 4. 启动

### 一键 EXE（免环境安装，推荐给不折腾的用户）

```bash
cd AI_DM
./.venv/Scripts/python.exe -m PyInstaller AI_DM.spec --noconfirm --clean
```

产物 `dist/AI_DM.exe`。使用：

1. 在 **EXE 同目录** 放一个 `.env`，内容 `DEEPSEEK_API_KEY=你的key`
2. 双击 `AI_DM.exe` → 自动打开浏览器 http://127.0.0.1:8000
3. 关闭控制台窗口即停止服务
4. 存档/数据库写入 EXE 同目录 `data/`（不写进临时目录）

> 说明：5e 规则 RAG 索引已内置（`data/rules_index.json`），无需随包携带 360MB 规则库。

### 命令行（CLI）

```bash
python main.py
```

### Web 界面（开发模式）

```bash
python run_web.py --mode prod --port 8000
```

打开 http://localhost:8000 ，选择模组与语言即可开局。Web 端每回合回复下方可展开 **🤖 Agent 轨迹**，查看各 Agent 的输入/输出/耗时（课堂演示用）。

---

## 5. 基本操作

通用命令（CLI）：

- `/quit` 退出（自动保存）
- `/save` 手动保存
- `/help` 查看命令

RPG 常用：`/state` 查看角色状态 · `/new` 重新开档 · `/history` 近期对话

海龟汤常用：`/state` · `/gates` 查看 Gate 解锁进度

---

## 6. 存档说明

存档按模组隔离，存于 `data/saves/<module_id>/`（已 gitignore）：

- `save_game.json` 主存档 + `save_game.json.bak` 自动备份
- `session_memory.json` 记忆

数据库（可选外挂）位于 `data/game.db`，记录角色快照/技能/道具等。

---

## 7. 维护

### 健康自检

```bash
python scripts/check_health.py
```

检查 Python 版本 / API Key / 模块清单 / active_module / 5e 规则库与 RAG 索引 / 前端产物。Web 启动时也会自动打印未通过项。

### 测试

```bash
python -m pytest tests/ -q
```

### 数据清理

运行时数据（存档/DB/记忆/RAG 索引）均不入库。想重置演示数据直接删除：

```bash
rm -rf data/saves data/memory data/game.db data/rules_index.json
```

---

## 8. 常见问题

- **Q1 一启动报 API 错误**：检查 `config.yaml` 的 `llm.api_key` 或 `.env` 的 `DEEPSEEK_API_KEY`
- **Q2 想换语言**：Web 端在模组选择页右上角切换（简体/繁體/English，持久化）；CLI 启动时选择
- **Q3 存档读不出来**：自动尝试 `.bak` 恢复；都损坏则新开一局
- **Q4 Web 打开没有界面**：先执行 `cd frontend && npm install && npm run build`
- **Q5 RAG 检索无结果**：确认已克隆 5e 规则库并构建索引（见第 2 节）

---

## 9. 给开发同学的文档

架构与设计请看：

- `README_FOR_DEVLOPERS.md` — 开发者对接指南
- `PROJECT_ARCHITECTURE.md` — 三层架构
- `PLAN.md` — 完善路线图（阶段 A/A5/B/C/D）
- `A5_AGENT_DESIGN.md` — 多 Agent 编排设计
- `communicate.md` — 指挥官/执行者协作记录
