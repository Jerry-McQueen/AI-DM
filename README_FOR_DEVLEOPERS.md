# AI_DM v0.2 组内对接指南

面向对象：
- 前端同学（CLI 包装、Web/GUI 对接）
- 模组同学（RPG/海龟汤模组编写与多语言覆盖）

本文目标：让组员在不了解全部代码细节的情况下，按统一接口完成对接。

---

## 1. 当前版本能力边界（v0.2）

- 已支持双模式：
  - `rpg`：自由叙事 + 事件驱动 + checkpoint
  - `lateral_thinking`：海龟汤问答 + Gate 解锁 + 终章抉择
- 已支持多语言：`zh-Hans` / `zh-Hant` / `en-US`
- 已支持模组化加载：`modules/<module>/...`
- 已支持存档容错：主存档损坏时自动尝试 `.bak`

非范围（当前没有）：
- HTTP API 服务层
- 官方 Web UI
- 语音交互

---

## 2. 快速启动（给所有组员）

```bash
cd AI_DM
python3.13 main.py
```

基础配置文件：`config.yaml`

关键项：
- `active_module`: 当前加载模组目录名（位于 `modules/` 下）
- `i18n.default_language`: 默认语言
- `i18n.startup_select`: 启动是否弹语言选择

---

## 3. 总体调用原理

### 3.1 入口分发

`main.py` 读取 `manifest.module.game_mode` 并分流：
- `rpg` → `_run_rpg(...)`
- `lateral_thinking` → `run_lateral_thinking(...)`

### 3.2 数据加载链

通过 `engine/script_loader.py`：
1. 读基础文件（`manifest/story/chapters/npcs`）
2. 叠加 locale 覆盖（`modules/<module>/locales/<lang>/...`）

覆盖规则：
- `dict`: 深合并
- `list`: 全量替换

### 3.3 LLM 与确定性逻辑边界

- LLM 负责：叙事生成、问答裁定、摘要压缩
- Python 负责：
  - 事件处理（状态更新）
  - Gate/checkpoint 触发判断
  - 存档、容错、备份

这条边界是核心约束，不要把状态更新再交回 LLM。

---

## 4. 前端对接指南

> 当前是 CLI 内核。前端对接建议先做 Python 层包装，再上 Web。

### 4.1 前端最低可行方案（推荐）

方案 A（最快）：前端作为“输入输出壳”，通过子进程驱动 `main.py`。
- 优点：零改后端逻辑
- 缺点：交互协议较脆弱（依赖 stdout 文本）

方案 B（推荐中期）：在你们自己的 `adapter.py` 里直接调用引擎函数。
- 优点：可控、可结构化返回
- 缺点：需要封装会话对象

### 4.2 前端必须维护的会话态

每个会话至少保存：
- `module_id`
- `language`
- `game_mode`
- `save_path`
- `memory_file`
- `game_state`（如果走内存会话）

存档路径规范（已实现）：
- `data/saves/<module_id>/save_game.json`
- `data/saves/<module_id>/save_game.json.bak`
- `data/saves/<module_id>/session_memory.json`

### 4.3 前端可调用的核心函数

RPG 生成：`engine.dm_agent.generate(...)`
- 输入：`player_input, game_state, chapter_data, all_npcs, history, summary_memory, output_language, world_setting, technology_level`
- 输出：`(narrative: str, events: list[dict])`

事件落地：`engine.event_processor.process_events(events, game_state)`

海龟汤裁定：`engine.turtle_soup_agent.judge_question(...)`
- 输出关键字段：
  - `answer_code`: `YES|NO|BLOCK`（逻辑判断用）
  - `answer_text`: 本地化文本（展示用）
  - `gate_triggered`: 触发的 gate id 或 `None`

存档：
- `engine.game_state.save_game_state(state, save_path)`
- `engine.game_state.load_game_state_safe(save_path, fallback_path=save_path+'.bak', on_error=...)`

### 4.4 前端展示建议

RPG 回合建议展示块：
1. `narrative`
2. 事件摘要（可选）
3. checkpoint 推进提示（可选）

海龟汤回合建议展示块：
1. `narration`（氛围句）
2. `answer_text`（是/不是/现在不能说）
3. Gate 解锁提示（若 `gate_triggered`）

### 4.5 命令词约定（不要翻译）

CLI 保留命令词：
- `/quit`
- `/save`
- `/state`
- `/help`
- `/new`（RPG）
- `/gates`（海龟汤）
- `/history`（RPG）

说明文案可翻译，但命令词不变。

---

## 5. 模组对接指南

## 5.1 目录结构（必须）

```text
modules/<模组名>/
  manifest.yaml
  story.yaml
  npcs.yaml
  chapters/
    *.yaml
  locales/
    zh-Hant/
      manifest.yaml
      chapters/*.yaml
      (可选 story.yaml / npcs.yaml)
    en-US/
      manifest.yaml
      chapters/*.yaml
      (可选 story.yaml / npcs.yaml)
```

---

### 5.2 `manifest.yaml`（必须）

最小字段：

```yaml
module:
  id: "your_module_id"
  name: "模组名"
  version: "1.0"
  author: "Team"
  description: "简介"
  game_mode: "rpg"   # 或 lateral_thinking
  entry_chapter: "chapter_1"
  files:
    story: "story.yaml"
    npcs: "npcs.yaml"
    chapters_dir: "chapters/"
```

海龟汤额外字段（`game_mode: lateral_thinking`）：
- `module.lateral_thinking.opening_text`
- `module.lateral_thinking.template_text`
- `module.lateral_thinking.story_truth`（裁定内部真相）

---

### 5.3 `story.yaml`（必须）

RPG 与海龟汤都必须提供初始化结构：
- `default_player`
- `default_inventory`
- `default_world`
- `default_progress`

RPG 建议补充：
- `story.world_setting`
- `story.technology_level`

> v0.2 已数据驱动 world_setting：
> `main.py` 读取 `story.story.world_setting/technology_level` 并透传到 DM Agent。

---

### 5.4 RPG 章节文件格式（`chapters/chapter_x.yaml`）

常用字段：
- `chapter.id/name/setting/atmosphere/time_of_day`
- `chapter.dm_notes`
- `chapter.guardrails`
- `chapter.redline_keywords`
- `chapter.npc_pool`
- `checkpoint`（触发条件、状态枚举、后果、下一章）

checkpoint 关键规则：
- 触发采用 `hard_conditions` +（可选）`soft_condition`
- 下一章优先读 `next_chapter` 显式映射

---

### 5.5 海龟汤章节文件格式（`chapters/day_x.yaml`）

必备字段：
- `chapter.id/name/access_level`
- `chapter.soup_text`
- `chapter.answer_rules.can_answer[]`
- `chapter.answer_rules.cannot_answer[]`
- `chapter.gates[]`
- `chapter.transition`

Gate 字段建议：
- `id`
- `semantic_target`
- `required`
- `expected_answer_code`（推荐）

兼容：`expected_answer` 仍可用，但新模组统一写 `expected_answer_code`。

---

### 5.6 海龟汤终章格式（`finale.yaml`）

必备字段：
- `chapter.is_finale: true`
- `chapter.soup_text`
- `chapter.audit_template`（支持 `{audit_entries}`）
- `chapter.choices.left/right.ending_text`

---

### 5.7 `npcs.yaml` 格式

根键：`npcs`

每个 NPC 推荐字段：
- `role`
- `base_attitude`
- `importance`
- `chapter`
- `attitude_rules`
- `dm_note`

RPG 模式下，事件层会做 NPC 白名单校验，名称必须与 `npcs.yaml` 一致。

---

### 5.8 多语言覆盖（locales）

覆盖机制：基础文件 + locale overlay。

建议策略：
- `zh-Hans` 作为基础源
- `zh-Hant/en-US` 只覆盖玩家可见文本字段

海龟汤 en-US 额外提醒：
- `answer_rules.pattern` 需写英文匹配表达式，不要复用中文 pattern。

---

## 6. 格式要求与常见坑

### 6.1 YAML 规范

- UTF-8 编码
- 缩进 2 空格
- 不要混用 tab
- 多行文本用 `|`

### 6.2 Gate 规范

- `gate_triggered` 逻辑基于“语义等价”，不是关键词包含
- 判定以 `answer_code` 比较，不要在逻辑层用本地化文本比较

### 6.3 i18n 规范

- 所有系统提示走 `t(key, lang)`
- 新增 key 必须同步三语言文件：
  - `locales/app.zh-Hans.yaml`
  - `locales/app.zh-Hant.yaml`
  - `locales/app.en-US.yaml`

---

## 7. 对接验收清单（给组员）

前端组验收：
- [ ] 能切换模块并进入对应模式
- [ ] 能切换语言且关键 UI 文案正确
- [ ] RPG 回合：输入→叙事→状态更新→保存完整闭环
- [ ] 海龟汤回合：提问→回答→Gate→过渡完整闭环
- [ ] 存档损坏时不会崩溃，能恢复或新开

模组组验收：
- [ ] `manifest/story/npcs/chapters` 完整
- [ ] `entry_chapter` 存在
- [ ] locale overlay 路径正确
- [ ] 海龟汤 Gate 使用 `expected_answer_code`
- [ ] 关键文本在 zh-Hant/en-US 下已覆盖

---

## 8. 调试与回归命令

```bash
cd AI_DM
python3.13 -m unittest -v
python3.13 main.py
```

建议最小回归场景：
1. `active_module=北境废墟`，语言 `en-US`，跑 2 回合 RPG
2. `active_module=摆正`，语言 `zh-Hant`，跑到 Day2 Gate
3. 故意破坏 `save_game.json`，验证 `.bak` 恢复流程

---

## 9. 版本说明

本文档对应代码基线：**v0.2（双模式 + i18n + 存档容错 + 模组覆盖）**。
后续如果新增 API 层（FastAPI/Flask），请在本文件追加“HTTP 对接协议”章节，不要另起平行规范。
