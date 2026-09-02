"""最小施法集 — 2024 XPHB。

- 豁免 DC = 8 + 熟练 + 施法主属性修正
- 攻击法术：d20 + 熟练 + 主属性 vs AC（明骰）
- 豁免法术：目标 d20 + 对应属性 vs DC（NPC 豁免 = 暗骰）
- 法术位消耗与校验；专注规则标注后续扩展
"""

from __future__ import annotations

import random

from engine.dnd5e import data_loader
from engine.dnd5e.combat import modifier, proficiency_bonus
from engine.dnd5e.dice import RollLog, roll, roll_d20

_ABILITY_BY_CN = {"力量": "strength", "敏捷": "dexterity", "体质": "constitution",
                  "智力": "intelligence", "感知": "wisdom", "魅力": "charisma"}

_SAVE_CN_TO_EN = {"strength": "str", "dexterity": "dex", "constitution": "con",
                  "intelligence": "int", "wisdom": "wis", "charisma": "cha"}

# 短键 → game_state 属性全名
_SHORT_TO_FULL = {"str": "strength", "dex": "dexterity", "con": "constitution",
                  "int": "intelligence", "wis": "wisdom", "cha": "charisma"}


def spellcasting_ability(player: dict) -> str:
    """返回 game_state 属性全名（如 'intelligence'）。"""
    class_table = data_loader.get_class_table(player.get("class", "")) or {}
    ab = class_table.get("spellcasting_ability")
    if ab:
        ab = ab[0] if isinstance(ab, list) else ab
        return _SHORT_TO_FULL.get(ab, ab)
    # 兜底：按职业主属性
    primary = class_table.get("primary_ability") or []
    if primary:
        return _SHORT_TO_FULL.get(primary[0], primary[0])
    return "intelligence"


def spell_save_dc(player: dict) -> int:
    prof = player.get("proficiency_bonus") or proficiency_bonus(player.get("level", 1))
    ab = spellcasting_ability(player)
    stats = player.get("stats", {})
    return 8 + prof + modifier(int(stats.get(ab, 10)))


def spell_attack_bonus(player: dict) -> int:
    prof = player.get("proficiency_bonus") or proficiency_bonus(player.get("level", 1))
    ab = spellcasting_ability(player)
    return prof + modifier(int(player.get("stats", {}).get(ab, 10)))


def get_castable(player: dict, spell_name: str) -> tuple[bool, str]:
    """已知/准备校验 + 法术位充足校验。"""
    spell = data_loader.get_spell(spell_name)
    if not spell:
        return False, f"未知法术: {spell_name}"
    known = player.get("known_spells", []) or player.get("spells", []) or []
    prepared = player.get("prepared_spells", [])
    if spell_name not in known and spell_name not in prepared:
        return False, f"你并未习得或准备 {spell_name}"
    circle = int(spell.get("level", 0))
    if circle == 0:
        return True, ""
    slots = player.get("spell_slots") or [0] * 9
    if len(slots) <= circle - 1 or int(slots[circle - 1]) <= 0:
        return False, f"没有可用的 {circle} 环法术位"
    return True, ""


def spend_slot(player: dict, circle: int) -> None:
    slots = player.setdefault("spell_slots", [0] * 9)
    if 1 <= circle <= 9:
        slots[circle - 1] = max(0, int(slots[circle - 1]) - 1)


def cast_spell(
    game_state: dict,
    spell_name: str,
    target_name: str = "",
    rng: random.Random | None = None,
    log: RollLog | None = None,
) -> dict:
    """施放法术：攻击法术 vs AC；豁免法术 → 目标暗骰。"""
    player = game_state.get("player", {})
    ok, reason = get_castable(player, spell_name)
    if not ok:
        return {"ok": False, "reason": reason}
    spell = data_loader.get_spell(spell_name)
    circle = int(spell.get("level", 0))
    spend_slot(player, circle)

    out = {"ok": True, "spell": spell_name, "circle": circle}
    target = _find_combat_target(game_state, target_name)
    if target is None:
        out["detail"] = "目标不在战斗中"
        return out

    if spell.get("saving_throw"):
        save_attr = _SAVE_CN_TO_EN.get(spell["saving_throw"][0], "dex")
        stats = target.get("stats") or {}
        save_total, save_result = roll_d20(
            label=f"{target['name']}对抗{spell_name}的豁免",
            actor=target["name"], turn=game_state.get("progress", {}).get("turn_count", 0),
            modifier=modifier(int(stats.get(save_attr, 10))),
            visibility="secret", reason="NPC 豁免（暗骰）",
            log=log, rng=rng,
        )
        dc = spell_save_dc(player)
        success = save_total >= dc
        out.update({"kind": "save", "dc": dc, "save_total": save_total,
                    "save_success": success,
                    "detail": f"{target['name']}豁免{'成功' if success else '失败'}（{save_total} vs DC{dc}）"})
        if not success:
            dmg = _spell_damage(spell, game_state, target, log, rng)
            out.update(dmg)
    else:
        atk_bonus = spell_attack_bonus(player)
        total, result = roll_d20(
            label=f"{spell_name}的法术攻击检定",
            actor=player.get("name", "玩家"),
            turn=game_state.get("progress", {}).get("turn_count", 0),
            modifier=atk_bonus, visibility="public", reason="法术攻击检定",
            log=log, rng=rng,
        )
        natural = result.rolls[-1]
        ac = target.get("ac", 10)
        hit = total >= ac and natural != 1
        crit = natural == 20
        out.update({"kind": "attack", "attack_roll": result.to_dict(),
                    "ac": ac, "hit": hit, "crit": crit,
                    "detail": f"法术攻击{'命中' if hit else '失手'}（{total} vs AC{ac}）"})
        if hit:
            dmg = _spell_damage(spell, game_state, target, log, rng, crit=crit)
            out.update(dmg)
    return out


def _spell_damage(spell, game_state, target, log, rng, crit=False):
    expr = _damage_expr_from_spell(spell)
    if not expr:
        return {}
    result = roll(
        expr, label=f"{spell.get('name', '法术')}的伤害",
        actor=game_state.get("player", {}).get("name", "玩家"),
        turn=game_state.get("progress", {}).get("turn_count", 0),
        visibility="public", reason="法术伤害",
        double_dice=crit, log=log, rng=rng,
    )
    target["hp"] = max(0, target.get("hp", 0) - result.total)
    if target.get("side") == "player":
        from engine.dnd5e.combat import apply_damage_to_player
        apply_damage_to_player(game_state, result.total)
    return {"damage": result.to_dict(), "target_hp_after": target["hp"]}


def _damage_expr_from_spell(spell) -> str | None:
    import re
    desc = spell.get("description", "")
    m = re.search(r"(\d+d\d+([+\-]\s*\d+)?)", desc)
    return m.group(1).replace(" ", "") if m else None


def _find_combat_target(game_state, target_name: str) -> dict | None:
    combat = game_state.get("world", {}).get("combat") or {}
    for p in combat.get("participants", []):
        if p.get("side") == "enemy" and p.get("hp", 0) > 0:
            if not target_name or target_name in p.get("name", ""):
                return p
    return None
