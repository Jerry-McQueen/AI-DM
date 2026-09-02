"""战斗引擎 — 2024 XPHB 规则，单玩家 vs 敌对怪物。

数值全部由本模块纯函数计算；RollLog 记录每次掷骰（NPC 攻击明骰，
NPC 豁免/隐藏检定/生命值掷骰为暗骰）。

战斗状态存于 game_state["world"]["combat"]：
{
  "active": bool,
  "round": int,
  "rng_seed": int,
  "surprised": [名...],            # 2024：被突袭者先攻劣势（非跳过回合）
  "participants": [
    {"name", "side": "player"|"enemy", "hp", "max_hp", "ac", "dex",
     "conditions": [], "death_saves": {..} | None, "initiative": int,
     "monster_ref": str | None, "cr", "xp", "actions": [...]}
  ],
  "order": [名...],                # 按先攻降序
}
"""

from __future__ import annotations

import random

from engine.dnd5e import data_loader, equipment
from engine.dnd5e.core import modifier, proficiency_bonus
from engine.dnd5e.dice import RollLog, RollResult, roll, roll_d20

# 战斗内部统一用短键属性名（与怪物卡一致）
_FULL_TO_SHORT = {"strength": "str", "dexterity": "dex", "constitution": "con",
                  "intelligence": "int", "wisdom": "wis", "charisma": "cha"}


def _short_stats(stats: dict) -> dict:
    return {_FULL_TO_SHORT.get(k, k): int(v) for k, v in (stats or {}).items()}


# ---------------------------------------------------------------------------
# 战斗状态辅助
# ---------------------------------------------------------------------------

def is_combat_active(game_state: dict) -> bool:
    combat = game_state.get("world", {}).get("combat") or {}
    return bool(combat.get("active"))


def player_combatant(game_state: dict) -> dict | None:
    for p in _participants(game_state):
        if p.get("side") == "player":
            # 玩家参战条目 stats 统一为短键（兼容旧档全名键/缺失两种情况）
            stats = p.get("stats") or {}
            if not stats or "str" not in stats:
                source = stats if stats else game_state.get("player", {}).get("stats", {})
                p["stats"] = _short_stats(source)
            return p
    return None


def enemy_combatants(game_state: dict) -> list[dict]:
    return [p for p in _participants(game_state) if p.get("side") == "enemy" and p.get("hp", 0) > 0]


def _participants(game_state: dict) -> list[dict]:
    combat = game_state.get("world", {}).get("combat") or {}
    return combat.get("participants", [])


def _log(game_state: dict) -> RollLog:
    """从 world.roll_log 恢复日志；RNG 延续上次状态（避免每回合重复同骰）。"""
    entries = game_state.get("world", {}).get("roll_log", [])
    combat = game_state.get("world", {}).get("combat") or {}
    rng = random.Random()
    if combat.get("rng_state"):
        try:
            rng.setstate(combat["rng_state"])
        except Exception:  # noqa: BLE001 - 状态损坏则退回 seed
            rng = random.Random(combat.get("rng_seed"))
    elif combat.get("rng_seed") is not None:
        rng = random.Random(combat["rng_seed"])
    log = RollLog(entries=entries, rng=rng)
    game_state.setdefault("world", {}).setdefault("roll_log", [])
    return log


def _sync_log(game_state: dict, log: RollLog) -> None:
    game_state["world"]["roll_log"] = log.to_state()
    # 持久化 RNG 状态：下一回合继续序列而非重放
    combat = game_state.get("world", {}).get("combat")
    if combat:
        combat["rng_state"] = log.rng.getstate()


def _turn(game_state: dict) -> int:
    return game_state.get("progress", {}).get("turn_count", 0)


# ---------------------------------------------------------------------------
# 先攻 / 战斗开始
# ---------------------------------------------------------------------------

def roll_initiative(
    game_state: dict,
    name: str,
    dex_score: int,
    surprised: bool = False,
    log: RollLog | None = None,
    rng: random.Random | None = None,
) -> int:
    """先攻 = 1d20 + 敏捷修正；2024 突袭 → 先攻劣势。"""
    advantage = "dis" if surprised else None
    total, _ = roll_d20(
        label=f"{name}的先攻检定" + ("（突袭劣势）" if surprised else ""),
        actor=name, turn=_turn(game_state),
        modifier=modifier(dex_score),
        visibility="public",
        reason="2024 突袭：先攻检定劣势" if surprised else "战斗开始",
        advantage=advantage, log=log, rng=rng,
    )
    return total


def start_combat(
    game_state: dict,
    enemies: list[dict],
    *,
    surprise_player: bool = False,
    rng: random.Random | None = None,
) -> dict:
    """开始战斗：写 world.combat；玩家被突袭时先攻劣势（2024）。

    enemies: monsters.json 条目列表（含 ac/hp/stats/actions/cr/xp）。
    """
    import random as _random
    seed = rng.randint(0, 2**31 - 1) if rng is not None else _random.randint(0, 2**31 - 1)
    combat_rng = random.Random(seed)
    combat = {
        "active": True,
        "round": 1,
        "rng_seed": seed,
        "surprised": [],
        "participants": [],
        "order": [],
    }
    game_state.setdefault("world", {})["combat"] = combat
    log = _log(game_state)

    player = game_state.get("player", {})
    stats = player.get("stats", {})
    hp = player.get("hp", {})
    player_p = {
        "name": player.get("name", "玩家"),
        "side": "player",
        "hp": hp.get("current", 1),
        "max_hp": hp.get("max", 1),
        "ac": player.get("ac", 10),
        "dex": int(stats.get("dexterity", 10)),
        "stats": _short_stats(stats),
        "conditions": list(player.get("conditions", [])),
        "death_saves": {"successes": 0, "failures": 0},
        "initiative": 0,
        "monster_ref": None,
    }
    combat["participants"].append(player_p)

    if surprise_player:
        combat["surprised"].append(player_p["name"])

    for monster in enemies:
        stats_m = monster.get("stats", {})
        hp_avg = int((monster.get("hp") or {}).get("average", 10))
        combat["participants"].append({
            "name": monster.get("name", "怪物"),
            "side": "enemy",
            "hp": hp_avg,
            "max_hp": hp_avg,
            "ac": monster.get("ac", 10),
            "dex": int(stats_m.get("dex", 10)),
            "conditions": [],
            "death_saves": None,  # 怪物 0 HP 即死
            "initiative": 0,
            "monster_ref": monster.get("name", ""),
            "cr": monster.get("cr", ""),
            "xp": monster.get("xp", 0),
            "actions": monster.get("actions", []),
            "stats": stats_m,
        })

    for p in combat["participants"]:
        surprised = p["name"] in combat["surprised"]
        p["initiative"] = roll_initiative(
            game_state, p["name"], p.get("dex", 10),
            surprised=surprised, log=log, rng=combat_rng,
        )

    combat["order"] = [p["name"] for p in
                       sorted(combat["participants"], key=lambda x: -x["initiative"])]
    _sync_log(game_state, log)
    return combat


# ---------------------------------------------------------------------------
# 攻击结算
# ---------------------------------------------------------------------------

def _attack_advantage(attacker: dict, defender: dict, weapon: dict | None = None) -> str | None:
    """由状态与武器精通派生的优势/劣势。返回 None|'adv'|'dis'。"""
    adv = None
    ac_conds = attacker.get("conditions", [])
    dc_conds = defender.get("conditions", [])

    # 攻击者不利
    if any(c in ("中毒", "恐慌", "束缚", "目盲", "失能") for c in ac_conds):
        adv = "dis"
    # 目标倒地：5尺内近战优势 / 远程劣势
    if "倒地" in dc_conds and weapon:
        if weapon.get("kind") == "melee":
            adv = "adv"
        else:
            adv = "dis"
    # 侵扰 Vex：玩家上次命中后对目标优势
    if defender.get("vexed_by") == attacker.get("name"):
        adv = "adv"
    # 削弱 Sap：被削弱者攻击劣势（下一击）
    if attacker.get("sapped"):
        adv = "dis"
    # 重武器属性门槛（2024）：力量<13 用重型近战 / 敏捷<13 用重型远程
    if weapon and "重型" in weapon.get("properties", []):
        stats = attacker.get("stats") or {}
        if weapon.get("kind") == "melee" and int(stats.get("str", 10)) < 13:
            adv = "dis"
        if weapon.get("kind") == "ranged" and int(stats.get("dex", 10)) < 13:
            adv = "dis"
    return adv


def _player_attack_params(game_state: dict, weapon: dict | None) -> dict:
    """玩家攻击参数：命中加值/伤害表达式/主属性。"""
    player = game_state.get("player", {})
    stats = player.get("stats", {})
    level = player.get("level", 1)
    prof = player.get("proficiency_bonus") or proficiency_bonus(level)

    # 擅长武器才有熟练加值（简化：职业武器熟练包含简易/军用则视为擅长）
    weapon_prof = bool(weapon)
    class_table = data_loader.get_class_table(player.get("class", ""))
    if class_table and weapon:
        profs = class_table.get("weapon_proficiencies", [])
        category = weapon.get("category", "")
        weapon_prof = any(p in profs or "简易" in profs or "军用" in profs for p in [category, ""])
        if category == "简易" and "简易" in profs:
            weapon_prof = True
        if category == "军用" and "军用" in profs:
            weapon_prof = True

    if weapon:
        kind = weapon.get("kind", "melee")
        is_finesse = "娴熟" in weapon.get("properties", [])
        if kind == "melee":
            ability = "strength"
            if is_finesse and stats.get("dexterity", 10) > stats.get("strength", 10):
                ability = "dexterity"
        else:
            ability = "dexterity"
        dmg_expr, dmg_mod = equipment.weapon_damage(game_state, weapon)
        return {
            "to_hit": (prof if weapon_prof else 0) + modifier(int(stats.get(ability, 10))),
            "damage_expr": dmg_expr,
            "ability": ability,
        }
    # 徒手：2024 徒手打击 = 1 + 力量修正（1d1 保证骰子引擎可解析）
    return {
        "to_hit": (prof if _unarmed_prof(game_state) else 0) + modifier(int(stats.get("strength", 10))),
        "damage_expr": f"1d1+{modifier(int(stats.get('strength', 10)))}",
        "ability": "strength",
    }


def _unarmed_prof(game_state: dict) -> bool:
    class_table = data_loader.get_class_table(game_state.get("player", {}).get("class", ""))
    if not class_table:
        return False
    return "武僧" == class_table.get("name")


def attack_resolution(
    game_state: dict,
    attacker: dict,
    defender: dict,
    *,
    to_hit: int,
    damage_expr: str,
    weapon: dict | None = None,
    advantage: str | None = None,
    log: RollLog | None = None,
    rng: random.Random | None = None,
) -> dict:
    """一次攻击的完整结算。直接修改 attacker/defender 的 HP 与状态。"""
    if log is None:
        log = _log(game_state)
    turn = _turn(game_state)
    visibility = "public"

    if advantage is None:
        advantage = _attack_advantage(attacker, defender, weapon)

    d20_total, d20_result = roll_d20(
        label=f"{attacker['name']}对{defender['name']}的攻击检定",
        actor=attacker["name"], turn=turn,
        modifier=to_hit, visibility=visibility, reason="攻击检定",
        advantage=advantage, log=log, rng=rng,
    )
    natural = d20_result.rolls[-1]  # 优势时保留组最后一颗（两组同分布，取代表值）
    if advantage in ("adv", "dis"):
        natural = max(d20_result.rolls) if advantage == "adv" else min(d20_result.rolls)

    ac = defender.get("ac", 10)
    hit = d20_total >= ac
    crit = natural == 20
    nat1 = natural == 1
    if nat1:
        hit = False

    out = {
        "attacker": attacker["name"],
        "defender": defender["name"],
        "d20": d20_result.to_dict(),
        "to_hit": to_hit,
        "final": d20_total,
        "ac": ac,
        "hit": hit,
        "crit": crit,
        "nat1": nat1,
        "damage": None,
        "defender_hp_before": defender.get("hp", 0),
        "defender_hp_after": defender.get("hp", 0),
        "mastery": None,
    }

    if hit:
        dmg_result = roll(
            damage_expr, label=f"{attacker['name']}的伤害掷骰",
            actor=attacker["name"], turn=turn,
            visibility=visibility, reason="伤害",
            double_dice=crit, log=log, rng=rng,
        )
        out["damage"] = dmg_result.to_dict()
        out["defender_hp_after"] = max(0, out["defender_hp_before"] - dmg_result.total)
        defender["hp"] = out["defender_hp_after"]
        out["mastery"] = _apply_mastery_on_hit(
            game_state, attacker, defender, weapon, log, rng, turn)
    else:
        out["mastery"] = _apply_mastery_on_miss(attacker, defender, weapon, log, rng, turn)

    _clear_vex(attacker)
    return out


def _apply_mastery_on_hit(game_state, attacker, defender, weapon, log, rng, turn):
    mastery = equipment.mastery_of_weapon(game_state, attacker, weapon)
    if not mastery:
        return None
    player = game_state.get("player", {})
    unlocked = player.get("weapon_masteries", [])
    if attacker.get("side") != "player" or mastery not in unlocked:
        return None
    effect = {"mastery": mastery}
    if mastery == "削弱":      # Sap：目标下一次攻击劣势
        defender["sapped"] = True
        effect["detail"] = f"{defender['name']}的下一次攻击检定获得劣势"
    elif mastery == "推离":    # Push：推离 10 尺
        effect["detail"] = f"{defender['name']}被推离 10 尺"
    elif mastery == "缓速":    # Slow：目标速度 -10 尺
        defender.setdefault("slowed", True)
        effect["detail"] = f"{defender['name']}的速度降低 10 尺"
    elif mastery == "侵扰":    # Vex：你下次对其攻击优势
        defender["vexed_by"] = attacker["name"]
        effect["detail"] = f"你下一次对{defender['name']}的攻击检定获得优势"
    elif mastery == "失衡":    # Topple：力量豁免 DC=8+熟练+力量，败则倒地
        stats = game_state["player"].get("stats", {})
        prof = player.get("proficiency_bonus") or proficiency_bonus(player.get("level", 1))
        dc = 8 + prof + modifier(int(stats.get("strength", 10)))
        save, _ = roll_d20(
            label=f"{defender['name']}的力量豁免（失衡）",
            actor=defender["name"], turn=turn,
            modifier=modifier(int((defender.get("stats") or {}).get("str", 10))),
            visibility="secret", reason="NPC 豁免（暗骰）",
            log=log, rng=rng,
        )
        if save < dc:
            defender.setdefault("conditions", [])
            if "倒地" not in defender["conditions"]:
                defender["conditions"].append("倒地")
            effect["detail"] = f"{defender['name']}豁免失败（{save} < DC{dc}），倒地"
        else:
            effect["detail"] = f"{defender['name']}豁免成功（{save} ≥ DC{dc}）"
    elif mastery == "横扫":    # Cleave：对 5 尺内另一敌人追加一次攻击
        effect["detail"] = "横扫可对另一敌人追加攻击"
    return effect


def _apply_mastery_on_miss(attacker, defender, weapon, log, rng, turn):
    mastery = equipment.mastery_of_weapon_raw(weapon)
    if not mastery or mastery != "擦掠":  # Graze：失手仍造成能力修正伤害
        return None
    return {"mastery": "擦掠", "detail": "失手仍造成属性修正伤害"}


def _clear_vex(attacker):
    attacker.pop("sapped", None)


# ---------------------------------------------------------------------------
# 死亡豁免 / 力竭 / 伤害
# ---------------------------------------------------------------------------

def roll_death_save(
    game_state: dict,
    log: RollLog | None = None,
    rng: random.Random | None = None,
) -> dict:
    """玩家死亡豁免：≥10 成功，<10 失败；自然20=回1HP，自然1=两次失败。
    3 成功=稳定，3 失败=死亡。"""
    if log is None:
        log = _log(game_state)
    combatant = player_combatant(game_state)
    player = game_state.get("player", {})
    if not combatant:
        return {"rolled": False}
    total, result = roll_d20(
        label="死亡豁免", actor=combatant["name"], turn=_turn(game_state),
        visibility="public", reason="濒死：每回合开始掷死亡豁免",
        log=log, rng=rng,
    )
    natural = result.rolls[-1]
    saves = combatant.setdefault("death_saves", {"successes": 0, "failures": 0})
    out = {"rolled": True, "d20": result.to_dict(), "natural": natural,
           "status": "ongoing"}
    if natural == 20:
        combatant["hp"] = 1
        player["hp"]["current"] = 1
        saves["successes"] = 0
        saves["failures"] = 0
        _remove_unconscious(game_state)
        out["status"] = "revived"
    elif natural == 1:
        saves["failures"] += 2
    elif total >= 10:
        saves["successes"] += 1
    else:
        saves["failures"] += 1
    if saves["failures"] >= 3:
        out["status"] = "dead"
        combatant["hp"] = 0
    elif saves["successes"] >= 3:
        out["status"] = "stable"
    return out


def _remove_unconscious(game_state) -> None:
    player = game_state.get("player", {})
    conds = [c for c in player.get("conditions", []) if c != "昏迷"]
    player["conditions"] = conds
    for p in _participants(game_state):
        if p.get("side") == "player":
            p["conditions"] = [c for c in p.get("conditions", []) if c != "昏迷"]


def apply_damage_to_player(game_state: dict, amount: int) -> dict:
    """对玩家造成伤害：0 HP → 昏迷；已昏迷 → 死亡豁免失败×1（暴击×2 由调用方决定）。"""
    player = game_state.get("player", {})
    hp = player.setdefault("hp", {"current": 1, "max": 1})
    combatant = player_combatant(game_state)
    before = hp.get("current", 0)
    hp["current"] = max(0, hp["current"] - amount)
    out = {"before": before, "after": hp["current"], "amount": amount,
           "unconscious": False, "death_save_failures": 0}
    if combatant:
        combatant["hp"] = hp["current"]
    if hp["current"] <= 0:
        conds = player.setdefault("conditions", [])
        if "昏迷" not in conds:
            conds.append("昏迷")
        if combatant and combatant.get("death_saves"):
            combatant["death_saves"]["failures"] += 1
            out["death_save_failures"] = 1
        out["unconscious"] = True
    return out


def set_exhaustion(game_state: dict, level: int) -> dict:
    """2024 力竭：d20 −2×级、速度 −5尺×级、6 级死亡。"""
    player = game_state.get("player", {})
    level = max(0, min(6, int(level)))
    player["exhaustion"] = level
    out = {"level": level, "dead": False}
    if level >= 6:
        hp = player.setdefault("hp", {})
        hp["current"] = 0
        out["dead"] = True
    return out


# ---------------------------------------------------------------------------
# 敌方回合 / 战斗结束
# ---------------------------------------------------------------------------

def enemy_turn(
    game_state: dict,
    log: RollLog | None = None,
    rng: random.Random | None = None,
) -> list[dict]:
    """每个存活敌人攻击玩家一次（明骰），返回结算列表。"""
    if log is None:
        log = _log(game_state)
    player_c = player_combatant(game_state)
    if not player_c or player_c.get("hp", 0) <= 0:
        return []
    results = []
    for enemy in enemy_combatants(game_state):
        action = _enemy_action(enemy)
        if action is None:
            continue
        to_hit = action.get("to_hit") or 0
        dmg_exprs = action.get("damage") or ["1d4"]
        damage_expr = dmg_exprs[0]
        results.append(attack_resolution(
            game_state, enemy, player_c,
            to_hit=to_hit, damage_expr=damage_expr,
            advantage=None, log=log, rng=rng,
        ))
        if results[-1]["hit"]:
            apply_damage_to_player(game_state, results[-1]["damage"]["total"])
            results[-1]["defender_hp_after"] = game_state["player"]["hp"]["current"]
    return results


def _enemy_action(enemy: dict) -> dict | None:
    from engine.dnd5e.monster import best_action
    return best_action({"actions": enemy.get("actions", [])})


def end_combat(game_state: dict) -> dict:
    """战斗结束：结算 XP（CR 表全额，单玩家），清 world.combat。"""
    combat = game_state.get("world", {}).get("combat") or {}
    xp_total = 0
    for p in combat.get("participants", []):
        if p.get("side") == "enemy":
            xp_total += int(p.get("xp", 0))
    combat["active"] = False
    combat["ended"] = True
    combat["xp_awarded"] = xp_total
    out = {"xp": xp_total}
    if xp_total > 0:
        from engine.dnd5e import leveling
        out["level_up"] = leveling.award_xp(game_state, xp_total)
    return out


def summary(game_state: dict) -> str:
    """战斗状态中文摘要（注入叙事/前端用）。"""
    combat = game_state.get("world", {}).get("combat") or {}
    if not combat.get("active"):
        return "当前无战斗"
    lines = [f"第 {combat.get('round', 1)} 轮"]
    for p in combat.get("participants", []):
        lines.append(f"{p['name']}: HP {p.get('hp', 0)}/{p.get('max_hp', 0)}"
                     f"{'（昏迷）' if '昏迷' in p.get('conditions', []) else ''}")
    return " | ".join(lines)
