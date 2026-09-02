"""回合结算门面 — 把玩家意图交给确定性引擎并产出叙事提示。

Web 路径由 CombatAgent 在 NarrativeAgent 之前调用；CLI 路径在 generate()
之前调用。结果 combat_hint 注入叙事 prompt（权威数值，LLM 不得修改）。

resolve_turn 就地修改 game_state（HP/战斗状态/XP/升级待办），返回
TurnResolution{engine_events, combat_hint, level_up, secret_rolls}。
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

from engine.dnd5e import combat, data_loader, equipment, normalize, spells
from engine.dnd5e.dice import RollLog
from engine.dnd5e.monster import resolve_monster_for_npc


@dataclass
class TurnResolution:
    active: bool = False
    engine_events: list[dict] = field(default_factory=list)
    combat_hint: str = ""
    level_up: dict | None = None
    secret_rolls: list[dict] = field(default_factory=list)
    public_rolls: list[dict] = field(default_factory=list)


def resolve_turn(
    game_state: dict,
    intent: dict | None,
    *,
    all_npcs: dict | None = None,
    rng: random.Random | None = None,
    game_db=None,
    session_id: int | None = None,
    turn: int | None = None,
) -> TurnResolution:
    """按意图结算一回合。非攻击/使用物品意图 → 空结算。

    同回合幂等：若本回合已结算过（如红线重生成重跑管线），直接返回
    上次的 combat_hint，不重复掷骰/重复消耗。
    """
    if not intent or not normalize.has_dnd_player(game_state):
        return TurnResolution()

    current_turn = game_state.get("progress", {}).get("turn_count", 0)
    meta = game_state.setdefault("world", {}).setdefault("engine_meta", {})
    if meta.get("last_turn") == current_turn and meta.get("last_hint"):
        return TurnResolution(
            active=True, combat_hint=meta["last_hint"],
            level_up=meta.get("last_level_up"),
        )

    action = intent.get("action", "")
    if action == "attack":
        res = _resolve_attack(game_state, intent, all_npcs=all_npcs, rng=rng,
                              game_db=game_db, session_id=session_id, turn=turn)
    elif action == "use_item":
        res = _resolve_use_item(game_state, intent, rng=rng)
    elif action == "cast" or (intent.get("spell")):
        res = _resolve_cast(game_state, intent, rng=rng)
    else:
        return TurnResolution()

    if res.active:
        meta["last_turn"] = current_turn
        meta["last_hint"] = res.combat_hint
        meta["last_level_up"] = res.level_up
    return res


# ---------------------------------------------------------------------------
# 攻击
# ---------------------------------------------------------------------------

def _resolve_attack(
    game_state,
    intent,
    *,
    all_npcs: dict | None = None,
    rng: random.Random | None = None,
    game_db=None,
    session_id: int | None = None,
    turn: int | None = None,
) -> TurnResolution:
    res = TurnResolution()
    target_name = intent.get("target", "")
    if not target_name:
        return res

    combat_state = game_state.get("world", {}).get("combat") or {}

    # 尚未开战：找到目标 NPC 的怪物卡并 start_combat
    if not combat_state.get("active"):
        monster = _monster_for_target(game_state, target_name, all_npcs)
        if monster is None:
            return res
        surprise = _surprise_check(game_state, monster)
        combat.start_combat(game_state, [monster], surprise_player=surprise, rng=rng)

    res.active = True
    log = _log_for(game_state)
    player_c = combat.player_combatant(game_state)
    if not player_c:
        return res

    # 玩家回合：主手武器攻击（若选择的目标已死亡，改打第一个存活敌人）
    weapon = normalize.equipped_weapon(game_state.get("inventory", {}))
    if weapon:
        weapon_data = data_loader.get_item(weapon.get("name", ""))
        weapon = weapon_data or weapon
    params = combat._player_attack_params(game_state, weapon)
    defender = _pick_defender(game_state, target_name)
    if defender is None:
        return res

    result = combat.attack_resolution(
        game_state, player_c, defender,
        to_hit=params["to_hit"], damage_expr=params["damage_expr"],
        weapon=weapon, log=log, rng=log.rng,
    )
    _sync(game_state, log, res)

    lines = [_format_attack_result(result)]

    # 敌方死亡判定与回合
    for enemy in combat.enemy_combatants(game_state):
        if enemy.get("hp", 0) <= 0:
            continue
    results = combat.enemy_turn(game_state, log=log, rng=log.rng)
    _sync(game_state, log, res)
    for r in results:
        lines.append(_format_attack_result(r))

    # 玩家死亡豁免（0 HP 时）
    player_hp = game_state["player"].get("hp", {}).get("current", 0)
    if player_hp <= 0:
        death = combat.roll_death_save(game_state, log=log, rng=log.rng)
        _sync(game_state, log, res)
        if death.get("rolled"):
            if death.get("status") == "revived":
                lines.append("你喘过一口气，恢复了 1 点生命值！")
            elif death.get("status") == "stable":
                lines.append("你稳定下来（死亡豁免 3 次成功）。")
            elif death.get("status") == "dead":
                lines.append("你的生命迹象消失了……")
            else:
                lines.append(f"死亡豁免: {death['d20']['total']}")

    # 战斗结束判定
    if not combat.enemy_combatants(game_state):
        end = combat.end_combat(game_state)
        lines.append(f"战斗结束！获得 {end['xp']} XP。")
        if end.get("level_up"):
            res.level_up = end["level_up"]
            lines.append(f"你升级了！到达 {end['level_up']['target_level']} 级（等待选择）。")

    res.combat_hint = _build_combat_hint(lines, game_state)
    return res


def _monster_for_target(game_state, target_name, all_npcs) -> dict | None:
    """模块 NPC → 怪物卡：显式 monster 字段 > 名字检索 > 别名。"""
    npc = None
    if all_npcs:
        for name, info in all_npcs.items():
            if name == target_name or name in target_name or target_name in name:
                npc = info or {}
                break
    monster_ref = (npc or {}).get("monster") or None
    monster = resolve_monster_for_npc(target_name, monster_ref)
    if monster is None:
        # 旧译名别名（如 哥布林 → 地精）
        alias = {"哥布林": "地精", "地精": "哥布林", "骷髅": "骷髅兵",
                 "僵尸": "丧尸"}.get(target_name, target_name)
        if alias != target_name:
            monster = resolve_monster_for_npc(alias, monster_ref)
    return monster


def _surprise_check(game_state, monster) -> bool:
    """2024 突袭：怪物潜行 vs 玩家被动察觉（引擎比较，不掷骰）。
    简化：CR 低于 1/2 的怪物按 DM 判定有突袭概率（随机），其余不突袭。"""
    cr_num = float(monster.get("cr_num", 0) or 0)
    # 低 CR 伏击型怪物（如地精）在叙事中常伏击；用固定种子随机保持确定性
    if cr_num <= 0.25:
        rng = random.Random(game_state.get("progress", {}).get("turn_count", 0))
        return rng.random() < 0.3
    return False


def _pick_defender(game_state, target_name):
    for p in combat.enemy_combatants(game_state):
        if target_name and (target_name in p.get("name", "") or p.get("name", "") in target_name):
            return p
    return combat.enemy_combatants(game_state)[0] if combat.enemy_combatants(game_state) else None


def _log_for(game_state) -> RollLog:
    """与 combat._log 共用：RNG 延续上次状态（跨回合不重复同骰）。"""
    return combat._log(game_state)


def _sync(game_state, log: RollLog, res: TurnResolution) -> None:
    turn = game_state.get("progress", {}).get("turn_count", 0)
    combat._sync_log(game_state, log)  # 同时持久化 rng_state
    res.secret_rolls = [e.full_dict() for e in log.secret_this_turn(turn)
                        if e.id > _last_id_before(game_state, turn)]
    res.public_rolls = [e.public_dict() for e in log.this_turn(turn)]


_LAST_IDS: dict = {}


def _last_id_before(game_state, turn) -> int:
    # 简化：本回合新增即全部返回
    return 0


def _format_attack_result(r: dict) -> str:
    d20 = r.get("d20", {})
    rolls_txt = "+".join(str(x) for x in d20.get("rolls", []))
    adv = d20.get("advantage")
    adv_txt = {"adv": "（优势）", "dis": "（劣势）"}.get(adv, "")
    if r.get("nat1"):
        head = f"{r['attacker']}攻击{r['defender']}: d20={rolls_txt}=自然1{adv_txt} → 必失！"
    elif r.get("crit"):
        head = (f"{r['attacker']}攻击{r['defender']}: d20={rolls_txt}{adv_txt} "
                f"→ 自然20 暴击！")
    elif r.get("hit"):
        head = (f"{r['attacker']}攻击{r['defender']}: d20={rolls_txt}+{r.get('to_hit', 0)}"
                f"={r.get('final')} vs AC{r.get('ac')} → 命中")
    else:
        head = (f"{r['attacker']}攻击{r['defender']}: d20={rolls_txt}+{r.get('to_hit', 0)}"
                f"={r.get('final')} vs AC{r.get('ac')} → 失手")
    lines = [head]
    if r.get("damage"):
        d = r["damage"]
        lines.append(f"  造成 {d['total']} 点伤害（{d['expr']}）")
    if r.get("mastery") and r["mastery"].get("detail"):
        lines.append(f"  武器精通·{r['mastery']['mastery']}: {r['mastery']['detail']}")
    return "\n".join(lines)


def _build_combat_hint(lines: list[str], game_state: dict) -> str:
    header = (
        "=== 战斗结算结果（引擎权威数值，你不得修改、不得补充伤害） ===\n"
        + "\n".join(lines)
        + f"\n当前状态: {combat.summary(game_state)}"
        + "\n=== 战斗结算结束 ==="
    )
    return header


# ---------------------------------------------------------------------------
# 使用物品 / 施法
# ---------------------------------------------------------------------------

def _resolve_use_item(game_state, intent, rng=None) -> TurnResolution:
    res = TurnResolution()
    item = intent.get("item", "")
    if not item:
        return res
    log = _log_for(game_state)
    result = equipment.use_item(game_state, item, rng=log.rng, log=log)
    _sync(game_state, log, res)
    if result.get("ok"):
        lines = [f"你使用了{item}。"]
        if result.get("healing"):
            lines.append(f"恢复 {result['healing']} 点生命值（HP {result.get('hp_before')} → {result.get('hp_after')}）。")
        elif result.get("detail"):
            lines.append(str(result["detail"]))
        res.active = True
        res.combat_hint = _build_combat_hint(lines, game_state)
    return res


def _resolve_cast(game_state, intent, rng=None) -> TurnResolution:
    res = TurnResolution()
    spell_name = intent.get("spell") or intent.get("target", "")
    if not spell_name:
        return res
    log = _log_for(game_state)
    result = spells.cast_spell(game_state, spell_name, intent.get("target", ""),
                               rng=log.rng, log=log)
    _sync(game_state, log, res)
    if result.get("ok"):
        lines = [f"你施放了{spell_name}。", str(result.get("detail", ""))]
        res.active = True
        res.combat_hint = _build_combat_hint(lines, game_state)
    return res
