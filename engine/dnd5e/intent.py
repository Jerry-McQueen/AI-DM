"""CLI 路径的轻量意图推断（无 LLM）。

Web 路径由 ActionAnalysisAgent（LLM）解析意图；CLI legacy 路径没有它，
用关键词规则推断。低置信度返回 None（跳过结算，仅叙事放行）。
"""

from __future__ import annotations

_ATTACK_WORDS = ("攻击", "砍", "劈", "射", "刺", "打", "揍", "挥", "冲锋", "射击", "射击")
_USE_WORDS = ("喝", "饮用", "使用", "服用", "涂抹", "服下", "灌下")
_CAST_WORDS = ("施放", "施展", "释放", "施法", "念咒")


def infer_intent(player_input: str, game_state: dict) -> dict | None:
    """从玩家自由文本推断 {action, target, item, spell, confidence}。

    返回 None = 无法可靠推断（不结算）。
    """
    text = player_input or ""
    if not text.strip():
        return None

    inventory = game_state.get("inventory", {})
    backpack_names = [i.get("name", "") for i in inventory.get("backpack", [])]
    equipped = inventory.get("equipped", {})
    equipped_names = [n for n in (
        (equipped.get("main_hand") or {}).get("name"),
        (equipped.get("off_hand") or {}).get("name"),
    ) if n]

    known_spells = (game_state.get("player", {}).get("known_spells", [])
                    or game_state.get("player", {}).get("spells", []) or [])

    # 施法
    for spell in known_spells:
        if spell and spell in text:
            return {"action": "cast", "target": "", "item": "", "spell": spell,
                    "confidence": 0.9}
    if any(w in text for w in _CAST_WORDS):
        for spell in known_spells:
            if spell and spell in text:
                return {"action": "cast", "target": "", "item": "", "spell": spell,
                        "confidence": 0.8}
        return None

    # 使用物品
    for item in backpack_names:
        if item and item in text and any(w in text for w in _USE_WORDS):
            return {"action": "use_item", "target": "", "item": item, "confidence": 0.8}
    if any(w in text for w in _USE_WORDS):
        for item in backpack_names + equipped_names:
            if item and item in text:
                return {"action": "use_item", "target": "", "item": item, "confidence": 0.7}
        return None

    # 攻击：关键词 + 战斗对象（参战敌人或已知 NPC）
    if not any(w in text for w in _ATTACK_WORDS):
        return None

    combat_state = game_state.get("world", {}).get("combat") or {}
    enemy_names = [p.get("name", "") for p in combat_state.get("participants", [])
                   if p.get("side") == "enemy"]
    npc_names = [k for k in game_state.get("relationships", {}).keys()]
    targets = list(dict.fromkeys(enemy_names + npc_names))
    target = ""
    for name in targets:
        if name and name in text:
            target = name
            break
    if not target and enemy_names:
        target = enemy_names[0]  # 战斗中无目标名 → 打第一个敌人

    if target:
        return {"action": "attack", "target": target, "item": "", "confidence": 0.85}
    # 有攻击词但无目标：战斗中默认打第一个敌人，战斗外放弃
    if enemy_names:
        return {"action": "attack", "target": enemy_names[0], "item": "", "confidence": 0.6}
    return None
