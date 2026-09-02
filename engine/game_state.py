"""
游戏状态管理 — 加载、保存、创建新游戏。
game_state 是整个系统的结构化数据核心，所有模块通过它共享信息。
"""

import json
import os
import copy
import shutil
from typing import Callable


DEFAULT_SAVE = os.path.join(
    os.path.dirname(__file__), "..", "data", "save_game.json"
)


class GameStateLoadError(Exception):
    """游戏状态加载失败。"""


def load_game_state(path: str = DEFAULT_SAVE) -> dict:
    """从 JSON 文件加载游戏状态。"""
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def load_game_state_safe(
    path: str,
    fallback_path: str | None = None,
    on_error: Callable[[str, Exception], dict | None] | None = None,
) -> dict | None:
    """
    安全加载游戏状态。
    优先加载主存档，失败后尝试加载备份；仍失败则交由回调决定降级策略。
    """
    main_error: Exception | None = None
    backup_error: Exception | None = None

    try:
        return load_game_state(path)
    except Exception as err:  # noqa: BLE001 - 需要兜住 JSON/IO 等加载失败
        main_error = err

    if fallback_path:
        try:
            return load_game_state(fallback_path)
        except Exception as err:  # noqa: BLE001 - 继续进入回调处理
            backup_error = err

    if on_error:
        return on_error(path, main_error or backup_error or Exception("unknown load error"))

    if backup_error is not None:
        raise GameStateLoadError(
            f"load failed: main={main_error!r}; backup={backup_error!r}"
        ) from backup_error
    raise GameStateLoadError(f"load failed: main={main_error!r}") from main_error


def save_game_state(
    state: dict,
    path: str = DEFAULT_SAVE,
    *,
    game_db=None,
    session_id: int | None = None,
) -> None:
    """将游戏状态写回 JSON 文件，并可选地同步快照到 SQLite 数据库。"""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)

    if game_db is not None and session_id is not None:
        try:
            game_db.save_character_snapshot(session_id, state)
        except Exception as e:
            print(f"[DB] 人物快照写入失败: {e}")

    backup_path = f"{path}.bak"
    try:
        shutil.copy2(path, backup_path)
    except Exception as err:  # noqa: BLE001 - 备份失败不影响主流程
        print(f"[Warning] save backup failed: {err}")


def new_game(story_data: dict) -> dict:
    """
    从 story.yaml 中定义的默认数据创建新游戏状态。
    game_state 结构保持不变，仅初始值来源改为 YAML。
    """
    story = story_data.get("story", {})
    chapters = story.get("chapters", [])

    default_player = copy.deepcopy(story_data.get("default_player", {}))
    default_inventory = copy.deepcopy(story_data.get("default_inventory", {}))
    default_world = copy.deepcopy(story_data.get("default_world", {}))
    default_relationships = copy.deepcopy(story_data.get("default_relationships", {}))
    default_progress = copy.deepcopy(story_data.get("default_progress", {}))

    # world 默认值兜底
    default_world.setdefault("current_location", "未知地点")
    default_world.setdefault("time_of_day", "白天")
    default_world.setdefault("visited_locations", [])
    default_world.setdefault("discovered_locations", [default_world["current_location"]])
    default_world.setdefault("active_effects", [])
    if not default_world.get("current_chapter"):
        default_world["current_chapter"] = chapters[0] if chapters else "chapter_1"

    # progress 默认值兜底
    default_progress.setdefault("checkpoints", {})
    default_progress.setdefault("active_quests", [])
    default_progress.setdefault("story_flags", [])
    default_progress.setdefault("turn_count", 0)

    state = {
        "player": default_player,
        "inventory": default_inventory,
        "world": default_world,
        "relationships": default_relationships,
        "progress": default_progress,
    }
    # D&D 5e 字段规范化（幂等；海龟汤等非 D&D 模块字段补全纯防御性）
    from engine.dnd5e.normalize import normalize_game_state
    return normalize_game_state(state)


def has_save(path: str = DEFAULT_SAVE) -> bool:
    """检查是否存在已有存档。"""
    return os.path.exists(path)


_STATE_LABELS = {
    "zh-Hans": {
        "player": "玩家", "none": "无", "unknown": "未知", "empty": "空",
        "skills": "技能", "equipment": "装备", "weapon": "武器", "armor": "防具",
        "backpack": "背包", "gold": "金币", "location": "位置", "time": "时间",
        "quests": "任务", "flags": "剧情标记", "npc_relations": "NPC关系",
        "str": "力量", "dex": "敏捷", "wis": "智慧", "unknown_task": "未知任务",
        "not_started": "未开始",
    },
    "zh-Hant": {
        "player": "玩家", "none": "無", "unknown": "未知", "empty": "空",
        "skills": "技能", "equipment": "裝備", "weapon": "武器", "armor": "防具",
        "backpack": "背包", "gold": "金幣", "location": "位置", "time": "時間",
        "quests": "任務", "flags": "劇情標記", "npc_relations": "NPC關係",
        "str": "力量", "dex": "敏捷", "wis": "智慧", "unknown_task": "未知任務",
        "not_started": "未開始",
    },
    "en-US": {
        "player": "Player", "none": "none", "unknown": "unknown", "empty": "empty",
        "skills": "Skills", "equipment": "Equipment", "weapon": "Weapon", "armor": "Armor",
        "backpack": "Backpack", "gold": "Gold", "location": "Location", "time": "Time",
        "quests": "Quests", "flags": "Story flags", "npc_relations": "NPC relations",
        "str": "STR", "dex": "DEX", "wis": "WIS", "unknown_task": "unknown quest",
        "not_started": "not started",
    },
}


def format_state_summary(state: dict, lang: str = "zh-Hans") -> str:
    """将 game_state 格式化为简短摘要（按语言），供 prompt 注入。"""
    L = _STATE_LABELS.get(lang, _STATE_LABELS["zh-Hans"])
    p = state.get("player", {})
    inv = state.get("inventory", {})
    w = state.get("world", {})
    prog = state.get("progress", {})

    equipped = inv.get("equipped", {})
    weapon = equipped.get("main_hand") or equipped.get("weapon")
    weapon_name = weapon.get("name", L["none"]) if isinstance(weapon, dict) else L["none"]
    armor = equipped.get("armor")
    armor_name = armor.get("name", L["none"]) if isinstance(armor, dict) else L["none"]

    backpack = inv.get("backpack", [])
    backpack_items = ", ".join(
        f'{item.get("name", L["unknown"])}×{item.get("quantity", 1)}' for item in backpack
    )
    if not backpack_items:
        backpack_items = L["empty"]

    story_flags = prog.get("story_flags", [])
    flags = ", ".join(story_flags) if story_flags else L["none"]

    quests_data = prog.get("active_quests", [])
    quests = "; ".join(
        f'{q.get("name", L["unknown_task"])}({q.get("stage", L["not_started"])})' for q in quests_data
    ) if quests_data else L["none"]

    name = p.get("name", L["unknown"])
    race = p.get("race", L["unknown"])
    clazz = p.get("class", L["unknown"])
    level = p.get("level", 1)
    xp = p.get("xp")
    xp_txt = f" XP:{xp}" if isinstance(xp, int) else ""
    ac = p.get("ac")
    ac_txt = f" AC:{ac}" if isinstance(ac, int) else ""
    lines = [f"【{L['player']}】{name} | {race} {clazz} Lv.{level}{ac_txt}{xp_txt}"]

    hp = p.get("hp")
    mp = p.get("mp")
    stats = p.get("stats", {})
    if isinstance(hp, dict) and isinstance(mp, dict):
        lines.append(
            f"  HP: {hp.get('current', 0)}/{hp.get('max', 0)}  "
            f"MP: {mp.get('current', 0)}/{mp.get('max', 0)}"
        )
    if isinstance(stats, dict) and stats:
        lines.append(
            f"  {L['str']}:{stats.get('strength', 0)} {L['dex']}:{stats.get('dexterity', 0)} "
            f"{L['wis']}:{stats.get('wisdom', 0)}"
        )

    skills = p.get("skills", [])
    if skills:
        lines.append(f"  {L['skills']}: {', '.join(skills)}")

    lines.extend(
        [
            f"【{L['equipment']}】{L['weapon']}: {weapon_name} | {L['armor']}: {armor_name}",
            f"【{L['backpack']}】{backpack_items} | {L['gold']}: {inv.get('gold', 0)}",
            f"【{L['location']}】{w.get('current_location', L['unknown'])} | "
            f"{L['time']}: {w.get('time_of_day', L['unknown'])}",
            f"【{L['quests']}】{quests}",
            f"【{L['flags']}】{flags}",
        ]
    )

    rels = state.get("relationships", {})
    if rels:
        rel_lines = []
        for name, info in rels.items():
            status = info.get("status", L["unknown"])
            attitude = info.get("attitude", info.get("attitude_override", L["unknown"]))
            rel_lines.append(f"  {name}: {attitude} ({status})")
        lines.append(f"【{L['npc_relations']}】")
        lines.extend(rel_lines)

    return "\n".join(lines)
