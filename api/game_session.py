"""Web API 会话层：将 CLI 逻辑封装为可调用方法。"""

from __future__ import annotations

import os
from typing import Any

from engine.app_paths import data_dir, resource_dir
from engine.errors import ErrorCode
from engine.game_state import (
    GameStateLoadError,
    format_state_summary,
    has_save,
    load_game_state_safe,
    new_game,
    save_game_state,
)
from engine.memory_manager import MemoryManager
from engine.event_processor import register_known_npcs
from engine.script_loader import (
    load_chapter,
    load_manifest,
    load_npcs,
    load_story,
    set_active_language,
    set_active_module,
)
from engine.turtle_soup_core import ensure_lateral_progress, process_question_core
from engine.db_manager import GameDB
from character_creator import DnD5eCharacterCreatorPlugin
from main import load_config, run_game_loop


class GameSession:
    """封装一局游戏的完整状态，供 API 层调用。"""

    def __init__(self, module_id: str, language: str = "zh-Hans"):
        self.module_id = module_id
        self.language = language

        self.project_dir = resource_dir()  # 只读资源（模块/配置）
        self.data_dir = data_dir()  # 可写数据（存档/数据库）
        self.modules_root = os.path.join(self.project_dir, "modules")

        self.config: dict[str, Any] = load_config()
        self.module_dir: str = ""

        self.manifest: dict[str, Any] = {}
        self.story_data: dict[str, Any] = {}
        self.chapter_data: dict[str, Any] = {}
        self.all_npcs: dict[str, Any] = {}
        self.game_state: dict[str, Any] = {}

        self.game_mode: str = "rpg"
        self.entry_chapter: str = ""
        self.memory_manager: MemoryManager | None = None

        # 数据库相关
        db_path = os.path.normpath(os.path.join(self.data_dir, "game.db"))
        self.game_db: GameDB = GameDB(db_path=db_path)
        self.session_id: int | None = None

    def _get_character_db_path(self) -> str:
        """角色库路径：与 /api/characters 路由一致（data/game.db）。

        注意：早期版本曾在项目根创建 game.db（legacy），此处不再回退，
        避免与角色 API 写入的 data/game.db 分叉导致「角色不存在」。
        """
        return os.path.normpath(os.path.join(self.data_dir, "game.db"))

    def _load_dnd_character(self, player_name: str) -> dict[str, Any] | None:
        """从 DnD 创建器表加载角色，失败返回 None。"""
        creator = DnD5eCharacterCreatorPlugin(db_path=self._get_character_db_path())
        result = creator.get_character(player_name)
        if not result.get("success"):
            return None
        data = result.get("data")
        return data if isinstance(data, dict) else None

    def _apply_dnd_character_to_state(self, character: dict[str, Any]) -> None:
        """将 DnD 角色结构映射到当前 game_state.player。"""
        player = self.game_state.setdefault("player", {})
        stats = player.setdefault("stats", {})

        player["name"] = character.get("player_name", player.get("name"))
        player["race"] = character.get("race", player.get("race"))
        player["class"] = character.get("class", player.get("class"))
        player["background"] = character.get("background", player.get("background"))
        player["level"] = character.get("level", player.get("level", 1))
        player["ac"] = character.get("ac", player.get("ac", 10))

        hp_current = character.get("hp")
        hp_max = character.get("max_hp")
        player["hp"] = {
            "current": hp_current if hp_current is not None else player.get("hp", {}).get("current", 1),
            "max": hp_max if hp_max is not None else player.get("hp", {}).get("max", 1),
        }

        stats["strength"] = character.get("strength", stats.get("strength"))
        stats["dexterity"] = character.get("dexterity", stats.get("dexterity"))
        stats["constitution"] = character.get("constitution", stats.get("constitution"))
        stats["intelligence"] = character.get("intelligence", stats.get("intelligence"))
        stats["wisdom"] = character.get("wisdom", stats.get("wisdom"))
        stats["charisma"] = character.get("charisma", stats.get("charisma"))

        player["skills"] = character.get("skills", player.get("skills", []))
        player["spells"] = character.get("spells", player.get("spells", []))
        player["spell_slots"] = character.get("spell_slots", player.get("spell_slots", []))
        player["conditions"] = character.get("conditions", player.get("conditions", []))

        # 2024 XPHB 扩展字段（旧角色数据缺省时由 normalize 兜底）
        player["xp"] = character.get("xp", 0)
        player["proficiency_bonus"] = character.get(
            "proficiency_bonus",
            2 + (int(player.get("level", 1)) - 1) // 4,
        )
        if character.get("hit_dice"):
            player["hit_dice"] = character["hit_dice"]
        player["class_features"] = character.get("class_features", [])
        player["known_spells"] = character.get("known_spells") or list(character.get("spells") or [])
        player["spell_slots_max"] = character.get("spell_slots_max") or list(
            character.get("spell_slots") or [0] * 9)
        player["armor_training"] = character.get("armor_training", [])
        player["weapon_masteries"] = character.get("weapon_masteries", [])
        if character.get("inventory"):
            self.game_state.setdefault("inventory", {})["backpack"] = \
                list(character["inventory"].get("backpack", []))
            self.game_state["inventory"]["equipped"] = \
                character["inventory"].get("equipped", {})

        # 2024 字段规范化（幂等）
        from engine.dnd5e.normalize import normalize_game_state
        self.game_state = normalize_game_state(self.game_state)

    def _load_module(self) -> None:
        """加载模块资源：manifest, story, npcs, 初始 chapter。"""
        direct = os.path.join(self.modules_root, self.module_id)
        resolved = direct if os.path.isdir(direct) else ""

        if not resolved:
            for name in os.listdir(self.modules_root):
                if name.startswith("."):
                    continue
                candidate = os.path.join(self.modules_root, name)
                if not os.path.isdir(candidate):
                    continue
                manifest_path = os.path.join(candidate, "manifest.yaml")
                if not os.path.exists(manifest_path):
                    continue
                try:
                    mf = load_manifest(candidate, lang=self.language)
                except Exception:
                    continue
                manifest_id = mf.get("module", {}).get("id")
                if manifest_id == self.module_id:
                    resolved = candidate
                    break

        if not resolved:
            raise FileNotFoundError(f"module not found: {self.module_id}")

        self.module_dir = resolved

        set_active_module(self.module_dir)
        set_active_language(self.language)

        self.manifest = load_manifest(self.module_dir, lang=self.language)
        self.story_data = load_story(self.module_dir, lang=self.language)
        self.all_npcs = load_npcs(self.module_dir, lang=self.language)
        register_known_npcs(set(self.all_npcs.keys()))

        module_info = self.manifest.get("module", {})
        self.game_mode = module_info.get("game_mode", "rpg")

        chapters = self.story_data.get("story", {}).get("chapters", [])
        self.entry_chapter = module_info.get("entry_chapter") or (chapters[0] if chapters else "chapter_1")

        self._load_chapter(self.entry_chapter)

    def _load_chapter(self, chapter_id: str) -> None:
        """加载指定章节数据。"""
        if not self.module_dir:
            raise RuntimeError("module is not loaded")
        self.chapter_data = load_chapter(chapter_id, module_dir=self.module_dir, lang=self.language)
        self._inject_npc_summary()

    def _inject_npc_summary(self) -> None:
        """为章节注入 NPC 摘要，供海龟汤裁定器上下文使用。"""
        chapter = self.chapter_data.setdefault("chapter", {})
        if chapter.get("npc_summary"):
            return

        npc_pool = chapter.get("npc_pool", [])
        names: list[str] = []
        if isinstance(npc_pool, list) and npc_pool:
            for item in npc_pool:
                if isinstance(item, dict) and item.get("name"):
                    names.append(str(item["name"]))
                elif isinstance(item, str):
                    names.append(item)
        else:
            names = list(self.all_npcs.keys())

        pieces = []
        for name in names:
            info = self.all_npcs.get(name, {})
            role = info.get("role", "")
            pieces.append(f"{name}({role})" if role else str(name))

        if pieces:
            chapter["npc_summary"] = "、".join(pieces)

    def _get_save_path(self) -> str:
        """返回当前模块的存档路径。"""
        manifest_id = self.manifest.get("module", {}).get("id", self.module_id)
        return os.path.join(self.data_dir, "saves", manifest_id, "save_game.json")

    def _get_memory_path(self) -> str:
        """返回当前模块的记忆文件路径。"""
        manifest_id = self.manifest.get("module", {}).get("id", self.module_id)
        return os.path.join(self.data_dir, "saves", manifest_id, "session_memory.json")

    def _init_memory_manager(self) -> None:
        """初始化记忆管理器。"""
        game_cfg = self.config.get("game", {})
        memory_cfg = self.config.get("memory", {})

        self.memory_manager = MemoryManager(
            memory_file=self._get_memory_path(),
            max_short_term_turns=game_cfg.get("short_term_memory_turns", 10),
            summary_trigger_turns=memory_cfg.get("summary_trigger_turns", 8),
            summary_min_turns=memory_cfg.get("summary_min_turns", 4),
        )

    @staticmethod
    def _ensure_lateral_progress(progress: dict[str, Any]) -> None:
        # 委托共享核心（D1 去重）
        ensure_lateral_progress(progress)

    def _build_module_info(self) -> dict[str, Any]:
        module = self.manifest.get("module", {})
        return {
            "id": module.get("id", self.module_id),
            "name": module.get("name", self.module_id),
            "description": module.get("description", ""),
            "game_mode": module.get("game_mode", "rpg"),
            "author": module.get("author", ""),
            "version": module.get("version", ""),
        }

    def _build_chapter_info(self) -> dict[str, Any]:
        chapter = self.chapter_data.get("chapter", {})
        return {
            "id": chapter.get("id", ""),
            "name": chapter.get("name", ""),
            "soup_text": chapter.get("soup_text", ""),
            "is_finale": bool(chapter.get("is_finale", False)),
            "transition": chapter.get("transition", {}),
        }

    def start_new_game(self, character_name: str | None = None) -> dict[str, Any]:
        """开始新游戏。返回 StartGameResponse 所需数据。"""
        self._load_module()

        self.game_state = new_game(self.story_data)
        self.game_state.setdefault("world", {})["current_chapter"] = self.entry_chapter

        progress = self.game_state.setdefault("progress", {})
        self._ensure_lateral_progress(progress)
        progress["ui_language"] = self.language

        self._init_memory_manager()
        if self.memory_manager is None:
            raise RuntimeError("memory manager init failed")
        self.memory_manager.reset()

        self._load_chapter(self.entry_chapter)
        save_game_state(self.game_state, self._get_save_path())
        
        # 创建数据库会话
        manifest_id = self.manifest.get("module", {}).get("id", self.module_id)
        self.session_id = self.game_db.create_session(
            manifest_id, 
            self.game_state.get("player", {}).get("name")
        )
        
        # 注册所有 NPC 到数据库
        self._register_npcs()

        # 若指定了 DnD 创建器角色，则注入到 game_state 并立即落快照
        if character_name:
            character = self._load_dnd_character(character_name)
            if character is None:
                raise ValueError(f"DnD 角色不存在: {character_name}")
            self._apply_dnd_character_to_state(character)
            save_game_state(
                self.game_state,
                self._get_save_path(),
                game_db=self.game_db,
                session_id=self.session_id,
            )

        return {
            "game_state": self.game_state,
            "chapter_info": self._build_chapter_info(),
            "gates_status": self.get_gates_status(),
            "module_info": self._build_module_info(),
        }

    def load_saved_game(self, use_backup: bool = False) -> dict[str, Any]:
        """加载已存在的存档。返回 StartGameResponse 所需数据。"""
        self._load_module()
        self._init_memory_manager()
        if self.memory_manager is None:
            raise RuntimeError("memory manager init failed")

        # 尝试加载或创建数据库会话
        manifest_id = self.manifest.get("module", {}).get("id", self.module_id)
        self.session_id = self.game_db.get_latest_session(manifest_id)

        primary_save_path = self._get_save_path()
        save_path = f"{primary_save_path}.bak" if use_backup and has_save(f"{primary_save_path}.bak") else primary_save_path
        fallback_path = primary_save_path if save_path.endswith(".bak") else f"{primary_save_path}.bak"

        if not has_save(save_path):
            return self.start_new_game()

        try:
            loaded = load_game_state_safe(save_path, fallback_path=fallback_path)
            if loaded is None:
                raise GameStateLoadError("save returned None")

            self.game_state = loaded
            # D&D 5e 字段规范化（旧档迁移，幂等）
            from engine.dnd5e.normalize import normalize_game_state
            self.game_state = normalize_game_state(self.game_state)
            progress = self.game_state.setdefault("progress", {})
            self._ensure_lateral_progress(progress)
            progress["ui_language"] = self.language

            chapter_id = (
                self.game_state.get("world", {}).get("current_chapter")
                or self.entry_chapter
            )
            self.game_state.setdefault("world", {})["current_chapter"] = chapter_id
            self._load_chapter(chapter_id)
            self.memory_manager.load()
            
            # 如果没有会话 ID，创建新的
            if self.session_id is None:
                self.session_id = self.game_db.create_session(
                    manifest_id, 
                    self.game_state.get("player", {}).get("name")
                )
            
            # 注册所有 NPC
            self._register_npcs()
        except (GameStateLoadError, Exception):
            self.game_state = new_game(self.story_data)
            self.game_state.setdefault("world", {})["current_chapter"] = self.entry_chapter
            progress = self.game_state.setdefault("progress", {})
            self._ensure_lateral_progress(progress)
            progress["ui_language"] = self.language
            self._load_chapter(self.entry_chapter)
            self.memory_manager.reset()
            save_game_state(self.game_state, primary_save_path)
            
            # 创建新会话
            if self.session_id is None:
                self.session_id = self.game_db.create_session(
                    manifest_id, 
                    self.game_state.get("player", {}).get("name")
                )
            
            # 注册所有 NPC
            self._register_npcs()

        return {
            "game_state": self.game_state,
            "chapter_info": self._build_chapter_info(),
            "gates_status": self.get_gates_status(),
            "module_info": self._build_module_info(),
        }

    def process_question(self, question: str) -> dict[str, Any]:
        """处理海龟汤玩家提问。核心游戏循环的单步执行。"""
        if self.game_mode != "lateral_thinking":
            raise ValueError("process_question only supports lateral_thinking mode")
        if not self.game_state:
            raise RuntimeError("game_state is not initialized")
        if self.memory_manager is None:
            raise RuntimeError("memory_manager is not initialized")

        player_question = (question or "").strip()
        player_question = player_question.replace("❓ 你的问题 >", "").strip()
        if len(player_question) < 2:
            raise ValueError("question is too short")

        progress = self.game_state.setdefault("progress", {})
        self._ensure_lateral_progress(progress)

        # 单回合核心逻辑（D1：CLI 与 API 共用）
        core = process_question_core(
            player_question=player_question,
            chapter_data=self.chapter_data,
            progress=progress,
            story_truth=self._get_story_truth(),
            memory_manager=self.memory_manager,
            language=self.language,
            temperature=self.config.get("llm", {}).get("temperature_checkpoint", 0.2),
            max_retries=self.config.get("game", {}).get("max_retries", 3),
        )

        if self.memory_manager.should_compress(progress.get("turn_count", 0)):
            self.memory_manager.compress_recent(use_llm=True, lang=self.language)

        save_game_state(self.game_state, self._get_save_path())
        self.memory_manager.save()

        return {
            "type": "game_response",
            "answer_code": core["answer_code"],
            "answer_text": core["answer_text"],
            "narration": core["narration"],
            "matched_rule_id": core["matched_rule_id"],
            "gate_triggered": core["gate_triggered"],
            "hint": core["hint"],
            "game_state": self.game_state,
            "gates_status": self.get_gates_status(),
            "chapter_clearable": core["chapter_clearable"],
        }

    def process_player_input(self, text: str, websocket=None) -> dict[str, Any]:
        """按 game_mode 分发玩家输入。websocket 可选：战斗暗骰/升级提示
        需要在 game_response 前单独推送。"""
        if self.game_mode == "lateral_thinking":
            return self.process_question(text)
        return self.process_rpg_turn(text, websocket=websocket)

    def process_rpg_turn(self, text: str, websocket=None) -> dict[str, Any]:
        """处理 RPG 单回合输入，返回统一 WS game_response 格式。"""
        if self.game_mode != "rpg":
            raise ValueError("process_rpg_turn only supports rpg mode")
        if not self.game_state:
            raise RuntimeError("game_state is not initialized")
        if self.memory_manager is None:
            raise RuntimeError("memory_manager is not initialized")

        player_input = (text or "").strip().replace("🎮 你的行动 >", "").strip()
        if len(player_input) < 2:
            raise ValueError("input is too short")

        chapter_before = self.game_state.get("world", {}).get("current_chapter", self.entry_chapter)
        chapter_data_before = self.chapter_data

        self._last_agent_trace: list[dict] = []
        narrative, game_state, chapter_data, cp_result, _should_save, info_str = run_game_loop(
            config=self.config,
            manifest=self.manifest,
            story_data=self.story_data,
            all_npcs=self.all_npcs,
            save_path=self._get_save_path(),
            memory_file=self._get_memory_path(),
            player_input=player_input,
            game_state=self.game_state,
            chapter_data=self.chapter_data,
            memory_manager=self.memory_manager,
            temperature=self.config.get("llm", {}).get("temperature", 0.8),
            max_retries=self.config.get("game", {}).get("max_retries", 3),
            checkpoint_temperature=self.config.get("llm", {}).get("temperature_checkpoint", 0.2),
            checkpoint_conf_threshold=self.config.get("game", {}).get("checkpoint_confidence_threshold", 0.6),
            summary_context_items=self.config.get("memory", {}).get("summary_context_items", 3),
            character_data=None,
            game_db=self.game_db,
            session_id=self.session_id,
            output_language=self.language,
            agent_trace=self._last_agent_trace,
        )

        self.game_state = game_state
        self.chapter_data = chapter_data

        chapter_after = self.game_state.get("world", {}).get("current_chapter", self.entry_chapter)
        chapter_changed = chapter_after != chapter_before
        hint = info_str.strip() if info_str else None

        # D&D 5e：本轮掷骰记录（secret 脱敏）+ 暗骰/升级附带 WS 消息。
        # 附带消息由 ws.py 在事件循环中发送（本方法运行于 to_thread）。
        # 注意：process_events 已把 turn_count +1，本轮掷骰记录在 turn-1。
        dice_log = []
        from engine.dnd5e.dice import RollLog
        roll_log = RollLog(entries=self.game_state.get("world", {}).get("roll_log", []))
        turn = max(0, int(self.game_state.get("progress", {}).get("turn_count", 0)) - 1)
        dice_log = roll_log.public_summary(turn=turn)

        pre_messages = []
        secrets = [e for e in roll_log.this_turn(turn) if e.visibility == "secret"]
        if secrets:
            label = secrets[0].label if len(secrets) == 1 else \
                f"DM 进行了 {len(secrets)} 次暗骰"
            pre_messages.append({
                "type": "secret_roll", "label": label, "count": len(secrets),
            })

        pending = (self.game_state.get("player", {}).get("level_up_pending") or {}).get("queue", [])
        post_messages = []
        if pending:
            post_messages.append({
                "type": "level_up_available", "pending": {"queue": pending},
            })

        # 下发状态脱敏（secret 掷骰结果不进玩家视图）
        from engine.dnd5e.normalize import sanitize_state_for_player
        player_safe_state = sanitize_state_for_player(self.game_state)

        response = {
            "type": "game_response",
            "answer_code": "NARRATIVE",
            "answer_text": narrative,
            "narration": "",
            "matched_rule_id": None,
            "gate_triggered": None,
            "hint": hint,
            "game_state": player_safe_state,
            "gates_status": self.get_gates_status(),
            "chapter_clearable": None,
            "agent_trace": self._last_agent_trace or [],
            "dice_log": dice_log,
            "_pre_messages": pre_messages,
            "_post_messages": post_messages,
        }

        if chapter_changed:
            response["chapter_info"] = self._build_chapter_info()
        elif chapter_data_before is not chapter_data:
            response["chapter_info"] = self._build_chapter_info()

        return response

    def advance_chapter(self) -> dict[str, Any]:
        """推进到下一章节。前端确认后调用。"""
        if not self.game_state:
            raise RuntimeError("game_state is not initialized")

        chapter = self.chapter_data.get("chapter", {})
        transition = chapter.get("transition", {})
        next_chapter = transition.get("next_chapter")
        if not next_chapter:
            raise ValueError("current chapter has no next_chapter")

        current_chapter_id = chapter.get("id", self.game_state.get("world", {}).get("current_chapter", self.entry_chapter))

        progress = self.game_state.setdefault("progress", {})
        self._ensure_lateral_progress(progress)

        progress["access_level"] = int(progress.get("access_level", 0)) + 1
        progress.setdefault("continue_decisions", []).append(
            {"day": current_chapter_id, "chose_continue": True}
        )

        self.game_state.setdefault("world", {})["current_chapter"] = next_chapter
        self._load_chapter(next_chapter)

        progress.setdefault("chapter_miss_streak", {})[next_chapter] = 0
        progress.setdefault("chapter_echo_index", {})[next_chapter] = 0
        progress.setdefault("chapter_question_count", {})[next_chapter] = 0

        self.save()

        return {
            "type": "chapter_advance",
            "next_chapter": next_chapter,
            "transition_text": transition.get("transition_text", ""),
            "new_chapter_info": self._build_chapter_info(),
            "game_state": self.game_state,
            "gates_status": self.get_gates_status(),
        }

    def save(self) -> None:
        """手动存档。"""
        if not self.game_state:
            raise RuntimeError("game_state is not initialized")
        save_game_state(
            self.game_state,
            self._get_save_path(),
            game_db=self.game_db,
            session_id=self.session_id,
        )
        if self.memory_manager is not None:
            self.memory_manager.save()
        
        # 保存 NPC 属性快照到数据库
        if self.session_id is not None:
            try:
                self._save_npc_snapshots()
            except Exception as e:
                print(f"[GameSession] 保存 NPC 快照失败: {e}")

    def get_state(self) -> dict[str, Any]:
        """返回 GameStateResponse 所需数据。"""
        if not self.game_state:
            raise RuntimeError("game_state is not initialized")

        current_chapter = self.game_state.get("world", {}).get("current_chapter", self.entry_chapter)
        return {
            "game_state": self.game_state,
            "state_summary": format_state_summary(self.game_state, lang=self.language),
            "current_chapter": current_chapter,
            "game_mode": self.game_mode,
            "module_id": self.manifest.get("module", {}).get("id", self.module_id),
        }

    # ------------------------------------------------------------------
    # D&D 5e：物品操作 / 升级向导 / DM 骰值日志
    # ------------------------------------------------------------------

    def handle_item_action(self, payload: dict) -> dict[str, Any]:
        """装备/卸下/使用物品（确定性引擎结算），返回 state_update。"""
        if not self.game_state:
            raise RuntimeError("game_state is not initialized")
        from engine.dnd5e import equipment as dnd_equipment
        from engine.dnd5e.normalize import normalize_game_state

        self.game_state = normalize_game_state(self.game_state)
        action = payload.get("action", "use")
        item = payload.get("item", "")
        if not item:
            return {"type": "error", "message": "item is required",
                    "error_code": ErrorCode.INVALID_ACTION.value}

        try:
            if action == "equip":
                result = dnd_equipment.equip_item(self.game_state, item)
            elif action == "unequip":
                result = dnd_equipment.unequip_item(self.game_state, item)
            else:
                from engine.dnd5e.dice import RollLog
                log = RollLog(entries=self.game_state.get("world", {}).get("roll_log", []))
                result = dnd_equipment.use_item(self.game_state, item, rng=log.rng, log=log)
                self.game_state["world"]["roll_log"] = log.to_state()
        except Exception as err:  # noqa: BLE001
            return {"type": "error", "message": f"item_action failed: {err}"}

        self.save()
        return {
            "type": "state_update",
            "game_state": self.game_state,
            "gates_status": self.get_gates_status(),
            "item_action": {"ok": result.get("ok", False),
                            "reason": result.get("reason", ""),
                            "slot": result.get("slot")},
        }

    def apply_level_up_choice(self, payload: dict) -> dict[str, Any]:
        """提交升级向导选择，返回 state_update。"""
        if not self.game_state:
            raise RuntimeError("game_state is not initialized")
        from engine.dnd5e.leveling import apply_level_up
        from engine.dnd5e.normalize import normalize_game_state

        self.game_state = normalize_game_state(self.game_state)
        try:
            result = apply_level_up(self.game_state, payload)
        except Exception as err:  # noqa: BLE001
            return {"type": "error", "message": f"level_up failed: {err}"}
        if not result.get("ok"):
            return {"type": "error", "message": result.get("reason", "level_up failed"),
                    "error_code": ErrorCode.INVALID_ACTION.value}

        self.save()
        return {
            "type": "state_update",
            "game_state": self.game_state,
            "gates_status": self.get_gates_status(),
            "level_up": result,
        }

    def get_roll_log(self) -> dict[str, Any]:
        """DM 视图：全量掷骰记录（含暗骰真值）。"""
        if not self.game_state:
            return {"rolls": []}
        entries = self.game_state.get("world", {}).get("roll_log", [])
        return {"rolls": entries}

    def get_gates_status(self) -> dict[str, Any]:
        """返回 GatesStatusResponse 所需数据。"""
        chapter = self.chapter_data.get("chapter", {})
        chapter_id = chapter.get("id", self.entry_chapter)
        gates = chapter.get("gates", [])

        unlocked_map = self._get_gates_unlocked().get(chapter_id, {})
        gate_rows = []
        total_required = 0
        unlocked_required = 0

        for gate in gates:
            required = bool(gate.get("required", False))
            unlocked = bool(unlocked_map.get(gate.get("id"), False))
            if required:
                total_required += 1
                if unlocked:
                    unlocked_required += 1
            gate_rows.append(
                {
                    "id": gate.get("id", ""),
                    "semantic_target": gate.get("semantic_target", ""),
                    "required": required,
                    "unlocked": unlocked,
                }
            )

        return {
            "chapter_id": chapter_id,
            "gates": gate_rows,
            "total_required": total_required,
            "unlocked_required": unlocked_required,
            "all_required_cleared": total_required == 0 or unlocked_required >= total_required,
        }

    def get_recent_history(self, limit: int = 10) -> list[dict[str, str]]:
        """返回最近若干条短期记忆（对应 CLI /history）。"""
        if self.memory_manager is None:
            raise RuntimeError("memory_manager is not initialized")

        rows = self.memory_manager.get_short_term()
        clipped = rows[-max(1, limit):]
        history: list[dict[str, str]] = []
        for item in clipped:
            history.append(
                {
                    "player_input": str(item.get("player_input", "")),
                    "dm_response": str(item.get("dm_response", "")),
                }
            )
        return history

    def _get_story_truth(self) -> str:
        """从 manifest.lateral_thinking.story_truth 提取。"""
        module = self.manifest.get("module", {})
        lt = module.get("lateral_thinking", {})
        return lt.get("story_truth", "")

    def _get_gates_unlocked(self) -> dict[str, Any]:
        """从 game_state.progress.gates_unlocked 提取。"""
        progress = self.game_state.get("progress", {})
        gates = progress.get("gates_unlocked", {})
        return gates if isinstance(gates, dict) else {}

    def _register_npcs(self) -> None:
        """注册所有 NPC 到数据库。"""
        if self.session_id is None:
            return
        
        for npc_name, npc_data in self.all_npcs.items():
            self.game_db.register_npc(
                self.session_id,
                npc_name,
                role=npc_data.get("role", ""),
                description=npc_data.get("description", ""),
                faction=npc_data.get("faction", ""),
                base_attitude=npc_data.get("base_attitude", ""),
            )

    def _save_npc_snapshots(self) -> None:
        """保存所有 NPC 属性快照到数据库。在每次 save() 时调用。"""
        if self.session_id is None:
            return
        
        turn = self.game_state.get("progress", {}).get("turn_count", 0)
        relationships = self.game_state.get("relationships", {})
        current_location = self.game_state.get("world", {}).get("current_location", "")
        
        for npc_name, rel_data in relationships.items():
            # 尝试从 all_npcs 获取额外信息
            npc_base = self.all_npcs.get(npc_name, {})
            
            # 提取态度和状态信息（向后兼容旧字段）
            attitude = rel_data.get("attitude_override") or rel_data.get("attitude") or npc_base.get("base_attitude", "neutral")
            status = rel_data.get("status", "alive")
            
            # 保存 NPC 属性快照（D&D 5e 完整属性）
            self.game_db.save_npc_attributes_snapshot(
                self.session_id,
                turn,
                npc_name,
                npc_id=rel_data.get("npc_id") or npc_base.get("npc_id"),
                race=rel_data.get("race") or npc_base.get("race"),
                class_=rel_data.get("class") or npc_base.get("class"),
                background=rel_data.get("background") or npc_base.get("background"),
                level=rel_data.get("level") or npc_base.get("level", 1),
                hp=rel_data.get("hp") or rel_data.get("hp_current"),
                max_hp=rel_data.get("max_hp") or rel_data.get("hp_max"),
                ac=rel_data.get("ac") or npc_base.get("ac", 10),
                strength=rel_data.get("strength") or npc_base.get("strength"),
                dexterity=rel_data.get("dexterity") or npc_base.get("dexterity"),
                constitution=rel_data.get("constitution") or npc_base.get("constitution"),
                intelligence=rel_data.get("intelligence") or npc_base.get("intelligence"),
                wisdom=rel_data.get("wisdom") or npc_base.get("wisdom"),
                charisma=rel_data.get("charisma") or npc_base.get("charisma"),
                skills=rel_data.get("skills") or npc_base.get("skills"),
                spells=rel_data.get("spells") or npc_base.get("spells"),
                spell_slots=rel_data.get("spell_slots") or npc_base.get("spell_slots"),
                conditions=rel_data.get("conditions") or npc_base.get("conditions"),
                status=status,
                current_location=current_location,
                attitude=attitude,
            )

