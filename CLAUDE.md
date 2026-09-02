# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## 角色定位

你是本项目的**指挥官**，直接对用户（项目负责人）负责，与用户协作推进项目。你的下属 **Codex** 负责具体的代码执行工作。

工作分工：
- **你（Claude）**：负责理解需求、制定方案、审查代码质量、把控架构方向，向用户汇报并征求决策
- **Codex**：作为执行者，接收你分配的具体编码任务并落地实现
- **用户**：最终决策者，你需主动向用户同步进展、提出建议，并在关键节点请示确认

遇到需要 Codex 执行的任务时，明确描述任务目标、约束条件和验收标准，再交由其执行。

**所有指令、审查、核心思考、Codex 汇报与反思，统一写入项目根目录的 `communicate.md`。** 格式规范见该文件开头。

## 工作流程准则

**任何大型功能设计，必须先与用户充分讨论方案，在用户明确下达执行指令之前，不得编写任何代码。** 讨论应涵盖技术选型、架构设计、关键取舍等，确保方向对齐后再动手实现。

## Project Overview

This is an AI Dungeon Master system for Chinese text-based games. It supports two distinct game modes:
- **RPG mode**: Traditional narrative adventure with state management and checkpoint-driven branching
- **Lateral Thinking mode** (海龟汤): 20-questions detective puzzle where players deduce a hidden story

## Environment Requirements

- **Python ≥ 3.10** (codebase uses `str | None` union type syntax throughout)
- API key for DeepSeek in `.env` as `DEEPSEEK_API_KEY`

## Running the Game

```bash
# Install dependencies
pip install -r requirements.txt

# Set API key in .env (DeepSeek API, OpenAI-compatible)
echo "DEEPSEEK_API_KEY=your_key" > .env

# Run
python main.py
```

The active module is set in `config.yaml` under `game.active_module`.

## Running Tests

```bash
# Run all tests
python -m pytest tests/

# Run a single test file
python -m pytest tests/test_checkpoint.py -v
```

## Architecture

The system is split into three layers:

**LLM Layer** (creative/decisions): Generates Chinese narrative (200-400 chars), produces events as JSON, judges answers in lateral thinking mode, compresses memory, calibrates checkpoint states.

**Python Layer** (deterministic): Processes events to update game state, manages memory tiers, evaluates checkpoint conditions, loads/saves game data.

**Data Layer** (YAML modules + JSON state): All game content lives in `modules/[name]/`; player state lives in `data/saves/[module_id]/`.

### Core Data Flow (RPG)

```
Player input
  → dm_agent.py: build 3-layer context (state summary + memory + chapter guide) → LLM → narrative + events JSON
  → event_processor.py: deterministic state updates (item/stat/npc/flag changes)
  → memory_manager.py: compress short-term memory every 8 turns
  → checkpoint.py: evaluate hard (predicate) + soft (LLM) conditions → maybe advance chapter
  → auto-save to data/saves/
```

### Core Data Flow (Lateral Thinking)

```
Player question
  → turtle_soup_agent.py: judge answer (是/不是/现在不能说) via answer_rules + LLM
  → generate 裏世界 (hidden world) narration
  → gate detection: check if player discovered key truths
  → chapter advance when all gates cleared
```

### Game Module Structure

Every module in `modules/[name]/` contains:
- `manifest.yaml` — game_mode, module ID, entry chapter, lateral thinking config
- `story.yaml` — world setting, chapter list, default player/inventory/world state
- `npcs.yaml` — NPC database with base_attitude and conditional attitude_rules
- `chapters/[id].yaml` — 演绎指南 (DM guide), answer_rules, gates, hint_system, checkpoint config

### Game State JSON Schema

```json
{
  "player": { "name", "stats", "skills", "level" },
  "inventory": { "equipment", "backpack", "gold" },
  "world": { "current_location", "time", "discovered_locations" },
  "relationships": { "[npc_id]": { "attitude", "status" } },
  "progress": { "current_chapter", "checkpoints", "story_flags", "turn_count" }
}
```

### Key Engine Files

| File | Role |
|------|------|
| `main.py` | Entry point; routes to `_run_rpg` or `run_lateral_thinking`; handles `/save`, `/state`, `/history`, `/new`, `/quit` commands |
| `engine/dm_agent.py` | Builds LLM prompts for RPG; generates narrative + event JSON |
| `engine/turtle_soup_agent.py` | Lateral thinking answer judgment and 裏世界 narration |
| `engine/turtle_soup_loop.py` | Lateral thinking game loop; gate tracking; chapter progression |
| `engine/event_processor.py` | Applies LLM-generated events to game state; deduplicates events |
| `engine/script_loader.py` | YAML loading; sandboxed condition eval; dynamic NPC attitude resolution |
| `engine/checkpoint.py` + `alignment.py` | Evaluates chapter completion; uses low-temp LLM (0.2) for calibration |
| `engine/memory_manager.py` | Three-tier memory: short-term (10 turns) / summary / archive |
| `llm/client.py` | Lazy-loaded DeepSeek client with exponential backoff retry |

## Adding a New Game Module

1. Create `modules/[your_id]/manifest.yaml` — set `game_mode: rpg` or `game_mode: lateral_thinking`
2. Add `story.yaml`, `npcs.yaml`, and chapter files in `chapters/`
3. Update `config.yaml` → `game.active_module` to your module ID
4. Chapter YAML requires: `演绎指南` block, `checkpoint` block, and (for lateral thinking) `answer_rules` + `gates`

## Safety / Guardrails

- **Redline filtering**: Chapter YAML can define forbidden keywords; DM output is checked before display
- **Event bounds**: item qty capped at 10, gold events capped at 50 (total 500)
- **NPC validation**: Events referencing unknown NPC IDs are silently dropped
- **Condition eval sandbox**: `script_loader.py` uses a restricted namespace — no `__builtins__`
- **Checkpoint confidence threshold**: 0.6 (in `config.yaml`); falls back to "unchanged" if below

## LLM Configuration

- Provider: DeepSeek (`https://api.deepseek.com`), OpenAI-compatible SDK
- Temperature 0.8 for narrative generation; 0.3 for checkpoint calibration
- All prompts are in Chinese; narrative output is always Chinese
