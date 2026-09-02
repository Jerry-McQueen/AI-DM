"""game_state 规范化与旧档迁移（幂等）。

所有新引擎读取点都应先经 normalize_game_state；旧格式兼容只在此出现一次。
- 旧 equipped{weapon,armor,accessory} → {main_hand,off_hand,armor,attuned,worn}
- 旧 3 属性 stats → 六维补全（缺省 10）
- 补 xp/proficiency_bonus/hit_dice/class_features/known_spells/spell_slots_max/
  attuned/death_saves/exhaustion/armor_training/weapon_masteries/level_up_pending
- bai_zheng（海龟汤）等无 D&D 角色档：字段补全纯防御性，不参与逻辑
"""

from __future__ import annotations

FORMAT_VERSION = 2

_ALL_STATS = ("strength", "dexterity", "constitution", "intelligence", "wisdom", "charisma")


def normalize_game_state(state: dict) -> dict:
    """幂等规范化：加载/新建后必调。"""
    state["format_version"] = FORMAT_VERSION
    _normalize_player(state)
    _normalize_inventory(state)
    _normalize_world(state)
    _normalize_progress(state)
    return state


def has_dnd_player(state: dict) -> bool:
    """是否有可用 D&D 角色（海龟汤等模块返回 False）。"""
    player = state.get("player", {})
    return bool(player.get("class")) and bool(player.get("stats", {}).get("strength") is not None)


def equipped_weapon(inventory: dict) -> dict | None:
    """统一读取主手武器（兼容新旧格式）。"""
    equipped = (inventory or {}).get("equipped", {})
    if "main_hand" in equipped:
        return equipped.get("main_hand")
    return equipped.get("weapon")


def _normalize_player(state: dict) -> None:
    player = state.setdefault("player", {})
    player.setdefault("name", "冒险者")

    stats = player.setdefault("stats", {})
    for s in _ALL_STATS:
        if s not in stats or stats[s] is None:
            stats[s] = 10

    level = int(player.get("level", 1) or 1)
    player.setdefault("xp", 0)
    if not player.get("proficiency_bonus"):
        player["proficiency_bonus"] = 2 + (level - 1) // 4

    player.setdefault("class_features", [])
    player.setdefault("feats", [])
    player.setdefault("known_spells", [])
    if player.get("spells") and not player.get("known_spells"):
        player["known_spells"] = list(player["spells"])
    player.setdefault("prepared_spells", [])
    player.setdefault("spell_slots", [0] * 9)
    player.setdefault("spell_slots_max", [0] * 9)
    player.setdefault("conditions", [])
    player.setdefault("death_saves", {"successes": 0, "failures": 0})
    player.setdefault("exhaustion", 0)
    player.setdefault("armor_training", [])
    player.setdefault("weapon_masteries", [])
    player.setdefault("level_up_pending", {"queue": []})

    if "hit_dice" not in player:
        sides = _hit_die_sides(player.get("class"))
        player["hit_dice"] = {"current": level, "max": level, "sides": sides}

    hp = player.setdefault("hp", {})
    hp.setdefault("current", 1)
    hp.setdefault("max", 1)
    if not player.get("ac"):
        player["ac"] = _base_ac(player)


def _hit_die_sides(class_name) -> int:
    from engine.dnd5e import data_loader
    class_table = data_loader.get_class_table(class_name or "") or {}
    return class_table.get("hit_die", {}).get("faces", 8)


def _base_ac(player: dict) -> int:
    """无数据时的兜底 AC（无甲 10+DEX）。"""
    dex_mod = (int(player.get("stats", {}).get("dexterity", 10)) - 10) // 2
    return 10 + dex_mod


def _normalize_equipped(player: dict) -> dict:
    equipped = player.get("equipped")
    if equipped and "main_hand" in equipped:
        # 已是新格式
        equipped.setdefault("attuned", [])
        equipped.setdefault("worn", {})
        return equipped
    # 旧格式 {weapon, armor, accessory} → 新格式
    new_eq = {
        "main_hand": equipped.get("weapon") if equipped else None,
        "off_hand": None,
        "armor": equipped.get("armor") if equipped else None,
        "attuned": [],
        "worn": {},
    }
    accessory = equipped.get("accessory") if equipped else None
    if accessory:
        new_eq["worn"]["accessory"] = accessory
    return new_eq


def _normalize_inventory(state: dict) -> None:
    inv = state.setdefault("inventory", {})
    inv.setdefault("backpack", [])
    inv.setdefault("gold", 0)
    equipped = inv.get("equipped")
    if equipped and "main_hand" in equipped:
        equipped.setdefault("attuned", [])
        equipped.setdefault("worn", {})
    else:
        # 旧格式 {weapon, armor, accessory} → 新格式
        old = equipped or {}
        inv["equipped"] = {
            "main_hand": old.get("weapon"),
            "off_hand": None,
            "armor": old.get("armor"),
            "attuned": [],
            "worn": {},
        }
        accessory = old.get("accessory")
        if accessory:
            inv["equipped"]["worn"]["accessory"] = accessory
    for item in inv["backpack"]:
        item.setdefault("quantity", 1)
        item.setdefault("effect", "")
        item.setdefault("tags", [])
        item.setdefault("weight", 0)


def _normalize_world(state: dict) -> None:
    world = state.setdefault("world", {})
    world.setdefault("current_location", "未知地点")
    world.setdefault("time_of_day", "白天")
    world.setdefault("visited_locations", [])
    world.setdefault("discovered_locations", [])
    world.setdefault("active_effects", [])
    world.setdefault("combat", None)
    world.setdefault("roll_log", [])


def _normalize_progress(state: dict) -> None:
    progress = state.setdefault("progress", {})
    progress.setdefault("checkpoints", {})
    progress.setdefault("active_quests", [])
    progress.setdefault("story_flags", [])
    progress.setdefault("turn_count", 0)


def roll_log_from_state(state: dict) -> list[dict]:
    return state.get("world", {}).get("roll_log", [])


def sanitize_state_for_player(state: dict) -> dict:
    """WS game_response 下发前脱敏：roll_log 中 secret 条目 result=None。"""
    import copy
    out = copy.deepcopy(state)
    log = out.get("world", {}).get("roll_log", [])
    for entry in log:
        if entry.get("visibility") == "secret":
            entry["result"] = None
    return out
