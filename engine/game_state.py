"""
游戏状态管理 — 加载、保存、创建新游戏。
game_state 是整个系统的结构化数据核心，所有模块通过它共享信息。
"""

import json
import os
import copy


DEFAULT_TEMPLATE = os.path.join(
    os.path.dirname(__file__), "..", "data", "game_state_template.json"
)
DEFAULT_SAVE = os.path.join(
    os.path.dirname(__file__), "..", "data", "save_game.json"
)


def load_game_state(path: str = DEFAULT_SAVE) -> dict:
    """从 JSON 文件加载游戏状态。"""
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def save_game_state(state: dict, path: str = DEFAULT_SAVE) -> None:
    """将游戏状态写回 JSON 文件。"""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)


def new_game(template_path: str = DEFAULT_TEMPLATE) -> dict:
    """从模板创建全新的游戏状态（深拷贝，防止模板被修改）。"""
    with open(template_path, "r", encoding="utf-8") as f:
        template = json.load(f)
    return copy.deepcopy(template)


def has_save(path: str = DEFAULT_SAVE) -> bool:
    """检查是否存在已有存档。"""
    return os.path.exists(path)


def format_state_summary(state: dict) -> str:
    """将 game_state 格式化为简短的中文摘要，供 prompt 注入。"""
    p = state["player"]
    inv = state["inventory"]
    w = state["world"]
    prog = state["progress"]

    weapon = inv["equipped"].get("weapon")
    weapon_name = weapon["name"] if weapon else "无"
    armor = inv["equipped"].get("armor")
    armor_name = armor["name"] if armor else "无"

    backpack_items = ", ".join(
        f'{item["name"]}×{item["quantity"]}' for item in inv["backpack"]
    )
    if not backpack_items:
        backpack_items = "空"

    flags = ", ".join(prog["story_flags"]) if prog["story_flags"] else "无"

    quests = "; ".join(
        f'{q["name"]}({q["stage"]})' for q in prog["active_quests"]
    )

    lines = [
        f"【玩家】{p['name']} | {p['race']} {p['class']} Lv.{p['level']}",
        f"  HP: {p['hp']['current']}/{p['hp']['max']}  MP: {p['mp']['current']}/{p['mp']['max']}",
        f"  力量:{p['stats']['strength']} 敏捷:{p['stats']['dexterity']} 智慧:{p['stats']['wisdom']}",
        f"  技能: {', '.join(p['skills'])}",
        f"【装备】武器: {weapon_name} | 防具: {armor_name}",
        f"【背包】{backpack_items} | 金币: {inv['gold']}",
        f"【位置】{w['current_location']} | 时间: {w['time_of_day']}",
        f"【任务】{quests}",
        f"【剧情标记】{flags}",
    ]

    rels = state.get("relationships", {})
    if rels:
        rel_lines = []
        for name, info in rels.items():
            status = info.get("status", "未知")
            attitude = info.get("attitude", info.get("attitude_override", "未知"))
            rel_lines.append(f"  {name}: {attitude} ({status})")
        lines.append("【NPC关系】")
        lines.extend(rel_lines)

    return "\n".join(lines)
