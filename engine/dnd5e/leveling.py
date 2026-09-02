"""升级引擎 — 2024 XPHB 规则。

- XP 表与 2014 相同；20 级后每 30000 XP 可选一专长（book-xphb §106 p.43）
- 升级五步：生命值（固定值表或掷生命骰）→ 职业特性 → 法术位/已知法术 →
  ASI（4/8/12/16，战士+6/14，游荡者+10）→ 19 级传奇恩惠
- 需要玩家选择的步骤写入 player.level_up_pending（升级向导状态机），
  引擎预生成候选列表，前端零规则知识。
"""

from __future__ import annotations

import random

from engine.dnd5e import data_loader
from engine.dnd5e.combat import modifier, proficiency_bonus
from engine.dnd5e.dice import RollLog, roll

XP_TABLE = data_loader.rules_misc().get("xp_table") or [
    0, 300, 900, 2700, 6500, 14000, 23000, 34000, 48000, 64000,
    85000, 100000, 120000, 140000, 165000, 195000, 225000, 265000, 305000, 355000,
]
EPIC_LEVEL_INTERVAL = data_loader.rules_misc().get("epic_level_interval", 30000)
MAX_LEVEL = len(XP_TABLE)

# 升级步骤内环位上限：全施法者奇数级解锁新环；半/契约另算
_FULL_CASTER_NEW_CIRCLE = {3: 2, 5: 3, 7: 4, 9: 5, 11: 6, 13: 7, 15: 8, 17: 9}
_ARTIFICER_NEW_CIRCLE = {5: 2, 9: 3, 13: 4, 17: 5}


def level_for_xp(xp: int) -> int:
    level = 1
    for i, threshold in enumerate(XP_TABLE):
        if xp >= threshold:
            level = i + 1
    return level


def xp_progress(xp: int) -> dict:
    level = level_for_xp(xp)
    if level >= MAX_LEVEL:
        return {"xp": xp, "level": level, "next_threshold": None, "remaining": 0,
                "beyond": xp - XP_TABLE[-1]}
    return {"xp": xp, "level": level, "next_threshold": XP_TABLE[level],
            "remaining": max(0, XP_TABLE[level] - xp), "beyond": 0}


def award_xp(game_state: dict, amount: int) -> dict | None:
    """发放 XP；跨级时返回 LevelUpPlan（并写 level_up_pending）。"""
    if amount <= 0:
        return None
    player = game_state.setdefault("player", {})
    old_level = int(player.get("level", 1))
    xp = int(player.get("xp", 0)) + amount
    player["xp"] = xp
    new_level = level_for_xp(xp)
    plan = None
    if new_level > old_level:
        plan = build_level_up_plan(game_state, new_level)
        queue = player.setdefault("level_up_pending", {"queue": []})
        queue["queue"].append(plan)
    return plan


def build_level_up_plan(game_state: dict, new_level: int) -> dict:
    """生成升级待办：{target_level, steps:[...]}，候选列表预生成。"""
    player = game_state.get("player", {})
    class_name = player.get("class", "")
    class_table = data_loader.get_class_table(class_name) or {}
    steps = []

    # 1. 生命值
    hit_die = class_table.get("hit_die", {"faces": 8})
    con_mod = modifier(int(player.get("stats", {}).get("constitution", 10)))
    fixed = _fixed_hp_for(class_name) + con_mod
    steps.append({
        "step": "hit_points",
        "roll_allowed": True,
        "fixed": max(1, fixed),
        "hit_die": f"1d{hit_die['faces']}",
    })

    # 2. 法术（若为施法职业且新等级需学/换法术）
    spell_steps = _spell_learning_steps(player, class_table, new_level)
    steps.extend(spell_steps)

    # 3. ASI / 传奇恩惠
    if new_level in class_table.get("asi_levels", []):
        steps.append({"step": "asi", "candidates": ["属性值提升"]})
    for fp in class_table.get("feat_progression", []):
        if fp.get("level") == new_level:
            steps.append({"step": "feat", "feat_name": fp.get("name"),
                          "candidates": _feat_candidates(fp.get("name"))})

    return {"target_level": new_level, "steps": steps}


def _fixed_hp_for(class_name: str) -> int:
    return data_loader.rules_misc().get("fixed_hp", {}).get(class_name, 5)


def _feat_candidates(feat_name: str) -> list[str]:
    feats = data_loader.load_5e_data()["feats"]
    if feat_name == "传奇恩惠":
        return [f["name"] for f in feats if f.get("category") == "EB"]
    if feat_name == "战斗风格":
        return [f["name"] for f in feats if f.get("category") in ("FS", "FS:P", "FS:R")]
    return [f["name"] for f in feats if f.get("category") == "G" and f["name"] != "属性值提升"]


def _spell_learning_steps(player: dict, class_table: dict, new_level: int) -> list[dict]:
    """施法职业升级时的法术步骤：已知施法者学新法术/可替换；法师自动抄 2 个。"""
    prog = class_table.get("caster_progression")
    if not prog:
        return []
    class_name = player.get("class", "")
    max_circle = _max_circle_for(class_table, new_level)
    candidates = _known_spell_candidates(class_name, max_circle)
    steps = []
    if prog in ("full", "pact"):
        # 已知施法者：升级时学 1 个 + 可替换 1 个；法师走法术书规则
        if class_name == "法师":
            steps.append({
                "step": "spells", "gained": 2,
                "note": "法师：升级自动抄录 2 个新法术入法术书",
                "candidates": candidates, "max_choice": 2,
            })
        else:
            steps.append({
                "step": "spells", "gained": 1,
                "note": "升级时可学习 1 个新法术，并可将 1 个旧法术替换",
                "candidates": candidates, "max_choice": 1, "replace_allowed": True,
            })
    elif prog in ("half", "artificer"):
        # 半施法者：每级可学 1 个（从已有环位）
        steps.append({
            "step": "spells", "gained": 1,
            "note": "升级时可学习 1 个新法术",
            "candidates": candidates, "max_choice": 1,
        })
    return steps


def _max_circle_for(class_table: dict, level: int) -> int:
    prog = class_table.get("caster_progression")
    if prog == "full":
        max_c = 1
        for lvl, circle in sorted(_FULL_CASTER_NEW_CIRCLE.items()):
            if level >= lvl:
                max_c = circle
        return max_c
    if prog in ("half", "artificer"):
        max_c = 1 if level >= 2 else 1
        for lvl, circle in sorted(_ARTIFICER_NEW_CIRCLE.items()):
            if level >= lvl:
                max_c = circle
        return max_c
    if prog == "pact":
        slot_levels = class_table.get("spell_slots", {}).get("slot_level", [1] * 20)
        return slot_levels[min(level, 20) - 1]
    return 1


def _known_spell_candidates(class_name: str, max_circle: int) -> list[dict]:
    """职业法术表 ∩ 可学环位 → 候选列表（含环位/学派/简介）。"""
    spell_list = data_loader.spell_list_for(class_name)
    spells = {s["name"]: s for s in data_loader.load_5e_data()["spells"]}
    out = []
    for circle in range(0, max_circle + 1):
        for name in spell_list.get(str(circle), []):
            s = spells.get(name)
            if s:
                out.append({
                    "name": name, "level": circle,
                    "school_cn": s.get("school_cn", ""),
                    "summary": s.get("description", "")[:80],
                })
    return out


def apply_level_up(game_state: dict, choices: dict, rng: random.Random | None = None) -> dict:
    """应用一次升级（玩家已完成向导选择）。

    choices: {"hit_points": "roll"|"fixed", "spells": [名...], "asi": "专长名",
              "feat": "专长名", "replace_spell": 旧名|None}
    """
    rng = rng or random.Random()
    player = game_state.setdefault("player", {})
    queue = player.setdefault("level_up_pending", {"queue": []})
    if not queue["queue"]:
        return {"ok": False, "reason": "没有待处理的升级"}
    plan = queue["queue"].pop(0)
    new_level = int(plan["target_level"])
    class_name = player.get("class", "")
    class_table = data_loader.get_class_table(class_name) or {}
    con_mod = modifier(int(player.get("stats", {}).get("constitution", 10)))

    # 1. 生命值
    hit_die = class_table.get("hit_die", {"faces": 8})
    fixed = max(1, _fixed_hp_for(class_name) + con_mod)
    if choices.get("hit_points") == "roll":
        from engine.dnd5e.dice import roll
        result = roll(f"1d{hit_die['faces']}", label="升级生命值掷骰",
                      actor=player.get("name", "玩家"), turn=0, rng=rng)
        gained = max(1, result.total + con_mod)
    else:
        gained = fixed
    hp = player.setdefault("hp", {"current": 0, "max": 0})
    hp["max"] += gained
    hp["current"] += gained

    # 2. 生命骰 +1
    hd = player.setdefault("hit_dice", {"current": 1, "max": 1, "sides": hit_die["faces"]})
    hd["max"] = int(hd.get("max", 1)) + 1
    hd["current"] = int(hd.get("current", 1)) + 1
    hd["sides"] = hit_die["faces"]

    # 3. 等级与熟练加值
    player["level"] = new_level
    player["proficiency_bonus"] = proficiency_bonus(new_level)

    # 4. 职业特性（追加本等级新特性名）
    features = player.setdefault("class_features", [])
    for f in class_table.get("features", []):
        if f.get("level") == new_level and f["name"] not in features:
            features.append(f["name"])

    # 5. 法术位
    slot_table = class_table.get("spell_slots")
    if slot_table:
        player["spell_slots_max"] = _slots_at(slot_table, new_level)
        # 升级补满法术位
        player["spell_slots"] = list(player["spell_slots_max"])

    # 6. 法术选择
    known = player.setdefault("known_spells", [])
    for spell in choices.get("spells", []) or []:
        if spell and spell not in known:
            known.append(spell)
    replace = choices.get("replace_spell")
    if replace and replace in known:
        known.remove(replace)
        if choices.get("spells"):
            known.append(choices["spells"][0])

    # 7. ASI / 传奇恩惠 / 专长
    feat_name = choices.get("asi") or choices.get("feat")
    if feat_name:
        feats = player.setdefault("feats", [])
        if feat_name not in feats:
            feats.append(feat_name)

    result = {
        "ok": True, "level": new_level, "hp_gained": gained,
        "hit_dice": hd["max"],
        "remaining_in_queue": len(queue["queue"]),
    }
    return result


def _slots_at(slot_table: dict, level: int) -> list[int]:
    if slot_table.get("type") == "pact":
        return [slot_table["slot_count"][min(level, 20) - 1]] + [0] * 8
    return list(slot_table["slots"][min(level, 20) - 1])


def spell_slots_for(class_name: str, level: int) -> list[int]:
    class_table = data_loader.get_class_table(class_name) or {}
    slot_table = class_table.get("spell_slots")
    if not slot_table:
        return [0] * 9
    return _slots_at(slot_table, level)
