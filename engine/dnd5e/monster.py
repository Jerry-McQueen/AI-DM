"""怪物卡 — 从 data/5e/monsters.json 取数，产出战斗/DB 兼容结构。

monsters.json 已由构建脚本解析 {@hit}/{@damage} 标签；本模块负责运行时
形态转换：生命值掷骰、npc_attributes 兼容结构、AI 动作选择辅助。
"""

from __future__ import annotations

import random
import re

from engine.dnd5e import data_loader
from engine.dnd5e.dice import RollLog, roll

_HP_FORMULA_RE = re.compile(r"^\s*(\d+)d(\d+)\s*([+-]\s*\d+)?\s*$")


def roll_monster_hp(
    monster: dict,
    rng: random.Random | None = None,
    log: RollLog | None = None,
    turn: int = 0,
    visibility: str = "secret",
) -> int:
    """按 hp.formula 掷怪物 HP（如 '12d8 + 12'）；解析失败用 average。"""
    formula = (monster.get("hp") or {}).get("formula", "")
    m = _HP_FORMULA_RE.match(formula or "")
    if m:
        count = int(m.group(1))
        sides = int(m.group(2))
        mod = int(str(m.group(3) or "+0").replace(" ", ""))
        result = roll(
            f"{count}d{sides}{'+' + str(mod) if mod >= 0 else mod}",
            label=f"{monster.get('name', '怪物')}的生命值",
            actor=monster.get("name", "DM"), turn=turn,
            visibility=visibility, reason="怪物生命值（暗骰）",
            log=log, rng=rng,
        )
        return max(1, result.total)
    return int((monster.get("hp") or {}).get("average", 10))


def to_npc_state(
    monster: dict,
    hp_current: int | None = None,
    hp_max: int | None = None,
) -> dict:
    """产出 npc_attributes 兼容结构（供 GameDB.save_npc_attributes_snapshot
    与 game_state.relationships 合并）。"""
    stats = monster.get("stats", {})
    hp_max = hp_max or int((monster.get("hp") or {}).get("average", 10))
    return {
        "name": monster.get("name", ""),
        "hp": hp_current if hp_current is not None else hp_max,
        "max_hp": hp_max,
        "ac": monster.get("ac", 10),
        "strength": stats.get("str", 10),
        "dexterity": stats.get("dex", 10),
        "constitution": stats.get("con", 10),
        "intelligence": stats.get("int", 10),
        "wisdom": stats.get("wis", 10),
        "charisma": stats.get("cha", 10),
        "skills": monster.get("skill") or {},
        "saves": monster.get("save") or {},
        "spells": (monster.get("spellcasting") or {}).get("will", []),
        "spell_slots": {},
        "conditions": [],
        "cr": monster.get("cr", ""),
        "cr_num": monster.get("cr_num", 0.0),
        "xp": monster.get("xp", 0),
        "monster_ref": monster.get("name", ""),
        "actions": monster.get("actions", []),
    }


def best_action(monster: dict) -> dict | None:
    """AI：从可用动作中选期望伤害最高者（不含多重攻击类文本动作）。"""
    actions = [a for a in monster.get("actions", []) if a.get("usable")]
    attacks = [a for a in actions if a.get("damage")]
    if not attacks:
        return None
    return max(attacks, key=_expected_damage)


def _expected_damage(action: dict) -> float:
    total = 0.0
    for expr in action.get("damage", []):
        try:
            from engine.dnd5e.dice import parse_dice
            count, sides, mod = parse_dice(expr)
            total += count * (sides + 1) / 2 + mod
        except ValueError:
            total += 0
    return total


def resolve_monster_for_npc(
    npc_name: str,
    monster_ref: str | None = None,
) -> dict | None:
    """模块 NPC → 怪物卡：显式 monster_ref > 名字检索 > 无。

    名字检索依赖 data/5e/monsters.json 中文名；模块若用旧译名（如
    "哥布林"），调用方应传 monster_ref="地精武者" 或扩展别名表。
    """
    if monster_ref:
        found = data_loader.find_monster(monster_ref)
        if found:
            return found
    return data_loader.find_monster(npc_name)
