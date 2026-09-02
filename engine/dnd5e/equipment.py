"""装备引擎 — 2024 XPHB 规则。

装备栏规范位置：game_state["inventory"]["equipped"] =
  {main_hand, off_hand, armor, attuned[≤3], worn{}}（normalize 保证新格式）

- 2024 护甲 AC 公式；护甲受训（Armor Training）取代熟练
- 双手武器占两手；双持两把轻型；盾牌占副手
- 同调上限 3（book-xphb §718）；负重 = 力量×15 磅
- 药水 = 附赠动作（book-xdmg §41a）；治疗药水 2d4+2
- 武器精通：需玩家 weapon_masteries 解锁
"""

from __future__ import annotations

import random

from engine.dnd5e import data_loader
from engine.dnd5e.core import modifier
from engine.dnd5e.dice import RollLog, roll

ATTUNEMENT_MAX = 3  # 2024 同调上限（book-xphb §718）
ARMOR_CATEGORY_CN = {"LA": "轻甲", "MA": "中甲", "HA": "重甲", "S": "盾牌"}
# items.json 护甲分类 → 职业数据 armor_training 术语
ARMOR_CATEGORY_TO_TRAINING = {"LA": "light", "MA": "medium", "HA": "heavy", "S": "shield"}
WEAPON_KINDS = ("melee", "ranged", "weapons")


def equipped_of(game_state: dict) -> dict:
    return game_state.setdefault("inventory", {}).setdefault(
        "equipped", {"main_hand": None, "off_hand": None, "armor": None,
                     "attuned": [], "worn": {}})


def compute_ac(game_state: dict) -> int:
    """2024 护甲 AC 公式。"""
    stats = game_state.get("player", {}).get("stats", {})
    dex_mod = modifier(int(stats.get("dexterity", 10)))
    equipped = equipped_of(game_state)
    armor = equipped.get("armor") or {}
    shield = equipped.get("off_hand") or {}
    ac = 10 + dex_mod
    if armor:
        base = int(armor.get("ac", 0) or 0)
        category = armor.get("category", "")
        if base > 0:
            if category == "LA":
                ac = base + dex_mod
            elif category == "MA":
                ac = base + min(dex_mod, 2)
            else:  # HA
                ac = base
    if shield and shield.get("category") == "S":
        ac += int(shield.get("ac", 2) or 0)
    return ac


def has_armor_training(game_state: dict, armor: dict | None) -> bool:
    """2024 护甲受训校验。armor=None → 无甲不校验。"""
    if not armor:
        return True
    category = armor.get("category", "")
    trained = game_state.get("player", {}).get("armor_training", [])
    expected = ARMOR_CATEGORY_TO_TRAINING.get(category, category)
    return expected in trained or category in trained


def armor_training_penalty(game_state: dict) -> bool:
    """无受训穿甲 → 力量/敏捷 d20 劣势 + 不能施法。"""
    armor = equipped_of(game_state).get("armor")
    return bool(armor) and not has_armor_training(game_state, armor)


def validate_equip(game_state: dict, item: dict, target_slot: str) -> tuple[bool, str]:
    """装备合法性校验（2024）。item 为 data_loader.get_item 返回结构。"""
    equipped = equipped_of(game_state)
    kind = item.get("kind")
    category = item.get("category", "")

    if target_slot == "armor":
        if category not in ("LA", "MA", "HA"):
            return False, "该物品不是护甲"
        if not has_armor_training(game_state, item):
            return False, "你未受训于该类护甲（装备会导致力量/敏捷检定劣势且无法施法）"
        return True, ""

    if target_slot in ("main_hand", "off_hand"):
        if kind not in WEAPON_KINDS and category != "S":
            return False, "该物品不能装备在手部"
        if category == "S" and target_slot == "main_hand":
            return False, "盾牌请装备到副手"
        props = item.get("properties", [])
        if "双手" in props:
            if equipped.get("off_hand") or equipped.get("main_hand"):
                return False, "双手武器需要空出双手"
        else:
            if equipped.get("main_hand") and target_slot == "main_hand":
                return False, "主手已占用"
        if target_slot == "off_hand":
            main = equipped.get("main_hand") or {}
            if "双手" in main.get("properties", []):
                return False, "主手武器是双手武器，副手无法持用"
            if category != "S" and "轻型" not in props:
                return False, "双持副手必须是轻型武器"
            if category != "S" and "轻型" not in (main.get("properties", [])):
                return False, "双持需要主手也是轻型武器"
            if equipped.get("off_hand"):
                return False, "副手已占用"
        return True, ""

    if target_slot == "attuned":
        if len(equipped.get("attuned", [])) >= ATTUNEMENT_MAX:
            return False, f"同调槽位已满（最多 {ATTUNEMENT_MAX} 件）"
        return True, ""

    if target_slot == "worn":
        return True, ""
    return False, f"未知槽位: {target_slot}"


def equip_item(game_state: dict, item_name: str) -> dict:
    """装备物品（自动选择槽位）。返回 {ok, reason, slot}。"""
    item = data_loader.get_item(item_name)
    if not item:
        return {"ok": False, "reason": f"未知物品: {item_name}"}
    equipped = equipped_of(game_state)
    category = item.get("category", "")
    kind = item.get("kind")

    if category in ("LA", "MA", "HA"):
        slot = "armor"
    elif category == "S":
        slot = "off_hand"
    elif kind in WEAPON_KINDS:
        props = item.get("properties", [])
        if "双手" in props:
            if equipped.get("main_hand") or equipped.get("off_hand"):
                return {"ok": False, "reason": "需要空出双手才能装备双手武器"}
            slot = "main_hand"
        elif not equipped.get("main_hand"):
            slot = "main_hand"
        elif not equipped.get("off_hand"):
            slot = "off_hand"
        else:
            return {"ok": False, "reason": "双手均已占用"}
    else:
        return {"ok": False, "reason": "该物品不可装备"}

    ok, reason = validate_equip(game_state, item, slot)
    if not ok:
        return {"ok": False, "reason": reason}

    if slot == "attuned":
        equipped.setdefault("attuned", []).append(item)
    elif slot == "worn":
        equipped.setdefault("worn", {})[item_name] = item
    else:
        equipped[slot] = item
    game_state["player"]["ac"] = compute_ac(game_state)
    return {"ok": True, "slot": slot}


def unequip_item(game_state: dict, item_name: str) -> dict:
    """卸下装备。"""
    equipped = equipped_of(game_state)
    for slot in ("main_hand", "off_hand", "armor"):
        item = equipped.get(slot)
        if item and item.get("name") == item_name:
            equipped[slot] = None
            game_state["player"]["ac"] = compute_ac(game_state)
            return {"ok": True, "slot": slot}
    attuned = equipped.get("attuned", [])
    for i, item in enumerate(attuned):
        if item.get("name") == item_name:
            attuned.pop(i)
            return {"ok": True, "slot": "attuned"}
    worn = equipped.get("worn", {})
    if item_name in worn:
        worn.pop(item_name)
        return {"ok": True, "slot": "worn"}
    return {"ok": False, "reason": f"未装备: {item_name}"}


def weapon_damage(game_state: dict, weapon: dict) -> tuple[str, int]:
    """武器伤害表达式与属性修正。近战=力量（娴熟可取敏捷），远程=敏捷；
    双持副手不加属性伤害（调用方在攻击结算时决定）。返回 (expr, modifier)。"""
    stats = game_state.get("player", {}).get("stats", {})
    kind = weapon.get("kind", "melee")
    props = weapon.get("properties", [])
    dmg = weapon.get("damage", "1d6")
    if kind == "melee":
        if "娴熟" in props and int(stats.get("dexterity", 10)) > int(stats.get("strength", 10)):
            mod = modifier(int(stats.get("dexterity", 10)))
        else:
            mod = modifier(int(stats.get("strength", 10)))
    else:
        mod = modifier(int(stats.get("dexterity", 10)))
    return f"{dmg}+{mod}" if mod >= 0 else f"{dmg}{mod}", mod


def mastery_of_weapon(game_state: dict, attacker: dict, weapon: dict | None) -> str | None:
    """攻击者可用精通（玩家需已解锁；怪物无精通）。"""
    if not weapon or attacker.get("side") != "player":
        return None
    mastery = weapon.get("mastery")
    unlocked = game_state.get("player", {}).get("weapon_masteries", [])
    if mastery and mastery in unlocked:
        return mastery
    return None


def mastery_of_weapon_raw(weapon: dict | None) -> str | None:
    return weapon.get("mastery") if weapon else None


def carry_weight(inventory: dict) -> int:
    """背包+装备总重（磅）。"""
    total = 0
    for item in (inventory or {}).get("backpack", []):
        try:
            total += int(item.get("weight", 0) or 0) * int(item.get("quantity", 1))
        except (ValueError, TypeError):  # noqa: BLE001
            pass
    equipped = (inventory or {}).get("equipped", {})
    for slot in ("main_hand", "off_hand", "armor"):
        item = equipped.get(slot)
        if item:
            total += int(item.get("weight", 0) or 0)
    return total


def carrying_capacity(game_state: dict) -> int:
    return int(game_state.get("player", {}).get("stats", {}).get("strength", 10)) * 15


def use_item(game_state: dict, item_name: str, rng: random.Random | None = None,
             log: RollLog | None = None) -> dict:
    """使用物品。药水：按 items.json 治疗骰，2024 附赠动作。"""
    inventory = game_state.setdefault("inventory", {})
    backpack = inventory.get("backpack", [])
    item_entry = None
    for i, entry in enumerate(backpack):
        if entry.get("name") == item_name:
            item_entry = (i, entry)
            break
    if item_entry is None:
        return {"ok": False, "reason": f"背包中没有: {item_name}"}

    idx, entry = item_entry
    item_data = data_loader.get_item(item_name)
    out = {"ok": True, "item": item_name, "consumed": False}

    if item_data and item_data.get("kind") == "potions":
        healing_expr = item_data.get("healing") or "2d4+2"
        result = roll(
            healing_expr, label=f"饮用{item_name}",
            actor=game_state.get("player", {}).get("name", "玩家"),
            turn=game_state.get("progress", {}).get("turn_count", 0),
            visibility="public", reason="药水治疗（2024：附赠动作）",
            log=log, rng=rng,
        )
        hp = game_state["player"].setdefault("hp", {"current": 0, "max": 1})
        before = hp.get("current", 0)
        hp["current"] = min(hp.get("max", 1), before + result.total)
        out.update({"healing": result.total, "hp_before": before, "hp_after": hp["current"]})
        _consume(backpack, idx, entry)
        out["consumed"] = True
    elif item_data and item_data.get("kind") in WEAPON_KINDS:
        out["detail"] = "装备类物品请使用装备命令"
    else:
        effect = entry.get("effect", "")
        out["detail"] = effect or f"你使用了{item_name}，但似乎没有明显效果"
        if "消耗品" in entry.get("tags", []) or item_data is None:
            _consume(backpack, idx, entry)
            out["consumed"] = True
    return out


def _consume(backpack: list, idx: int, entry: dict) -> None:
    qty = int(entry.get("quantity", 1))
    if qty <= 1:
        backpack.pop(idx)
    else:
        entry["quantity"] = qty - 1
