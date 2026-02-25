"""
剧本数据加载 — 读取 YAML 格式的故事骨架、章节、NPC 数据。
负责 NPC 态度规则匹配（层叠顺序 + 动态覆盖）。
"""

import os
import yaml
from types import SimpleNamespace


SCRIPT_DIR = os.path.join(os.path.dirname(__file__), "..", "scripts")


def load_story(path: str | None = None) -> dict:
    """加载故事骨架（story.yaml）。"""
    path = path or os.path.join(SCRIPT_DIR, "story.yaml")
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def load_chapter(chapter_id: str, script_dir: str | None = None) -> dict:
    """加载指定章节的演绎指南和 checkpoint 定义。"""
    script_dir = script_dir or SCRIPT_DIR
    path = os.path.join(script_dir, "chapters", f"{chapter_id}.yaml")
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def load_npcs(path: str | None = None) -> dict:
    """加载 NPC 数据库，返回 {npc_name: npc_data} 字典。"""
    path = path or os.path.join(SCRIPT_DIR, "npcs.yaml")
    with open(path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f)
    return data.get("npcs", {})


def _eval_condition(condition: str, game_state: dict) -> bool:
    """
    安全地求值条件表达式。
    只暴露 game_state 中的只读视图，禁用所有内置函数。
    """
    player = game_state.get("player", {})
    inventory_names = [
        item["name"]
        for item in game_state.get("inventory", {}).get("backpack", [])
    ]
    equipped = game_state.get("inventory", {}).get("equipped", {})

    safe_namespace = {
        "player": _to_namespace(player),
        "inventory": inventory_names,
        "equipped": equipped,
        "world": game_state.get("world", {}),
        "story_flags": game_state.get("progress", {}).get("story_flags", []),
        "relationships": game_state.get("relationships", {}),
        "progress": game_state.get("progress", {}),
    }
    try:
        return bool(eval(condition, {"__builtins__": {}}, safe_namespace))
    except Exception:
        return False


def _to_namespace(value):
    """递归将 dict 转为支持点语法的命名空间。"""
    if isinstance(value, dict):
        return SimpleNamespace(**{k: _to_namespace(v) for k, v in value.items()})
    if isinstance(value, list):
        return [_to_namespace(v) for v in value]
    return value


def resolve_npc_attitude(npc_name: str, npc_data: dict, game_state: dict) -> tuple[str, str]:
    """
    解析 NPC 当前态度。优先级：动态覆盖 > 规则匹配（后者覆盖前者） > base_attitude。

    Returns
    -------
    (attitude, reason) 二元组
    """
    rels = game_state.get("relationships", {})
    dynamic = rels.get(npc_name, {})
    if dynamic.get("attitude_override"):
        return dynamic["attitude_override"], dynamic.get("reason", "动态更新")

    attitude = npc_data.get("base_attitude", "neutral")
    reason = "默认态度"

    for rule in npc_data.get("attitude_rules", []):
        if _eval_condition(rule["condition"], game_state):
            attitude = rule["attitude"]
            reason = rule.get("reason", "")

    return attitude, reason


def get_chapter_npcs(chapter_data: dict, all_npcs: dict, game_state: dict) -> list[dict]:
    """
    获取当前章节中相关 NPC 的信息（含实时态度）。
    只返回存活的 NPC。
    """
    chapter_npc_pool = chapter_data.get("chapter", {}).get("npc_pool", [])
    pool_names = {npc["name"] for npc in chapter_npc_pool}

    result = []
    for name in pool_names:
        npc_data = all_npcs.get(name)
        if npc_data is None:
            continue

        rel = game_state.get("relationships", {}).get(name, {})
        if rel.get("status") == "dead":
            continue

        attitude, reason = resolve_npc_attitude(name, npc_data, game_state)
        result.append({
            "name": name,
            "role": npc_data.get("role", ""),
            "attitude": attitude,
            "reason": reason,
            "dm_note": npc_data.get("dm_note", ""),
        })

    return result


def check_hard_conditions(conditions: list[str], game_state: dict) -> bool:
    """检查 checkpoint 的硬条件是否全部满足。"""
    return all(_eval_condition(cond, game_state) for cond in conditions)
