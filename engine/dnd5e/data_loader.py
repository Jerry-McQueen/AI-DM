"""data/5e/*.json 结构化规则数据懒加载（模块级缓存）。

数据由 scripts/build_5e_data.py 从 reference/5etools-cn 构建（2024 XPHB/XMM）。
"""

from __future__ import annotations

import json
import os
import threading

from engine.app_paths import resource_dir

DATA_DIR = os.path.join(resource_dir(), "data", "5e")

_FILES = (
    "class_tables", "backgrounds", "species", "feats", "spells",
    "spell_lists", "items", "monsters", "conditions", "rules_misc",
)

_cache: dict | None = None
_lock = threading.Lock()


def load_5e_data() -> dict:
    """懒加载 data/5e/ 全部 JSON。"""
    global _cache
    if _cache is not None:
        return _cache
    with _lock:
        if _cache is not None:
            return _cache
        data: dict = {}
        for name in _FILES:
            path = os.path.join(DATA_DIR, f"{name}.json")
            if not os.path.isfile(path):
                data[name] = _default_for(name)
                continue
            with open(path, encoding="utf-8") as fh:
                data[name] = json.load(fh)
        _cache = data
        return _cache


def _default_for(name: str):
    if name in ("class_tables", "backgrounds", "species", "feats", "spells",
                "monsters", "conditions"):
        return []
    if name == "spell_lists":
        return {"by_class": {}, "auto_refs": {}}
    if name == "items":
        return {"armor": [], "weapons": [], "potions": [], "gear": [], "masteries": []}
    return {}


def reload_5e_data() -> dict:
    """清缓存并重载（构建脚本/测试用）。"""
    global _cache
    with _lock:
        _cache = None
    return load_5e_data()


def _by_name(records: list[dict], name: str) -> dict | None:
    for r in records:
        if r.get("name") == name:
            return r
    return None


def get_class_table(class_name: str) -> dict | None:
    return _by_name(load_5e_data()["class_tables"], class_name)


def get_monster(name: str) -> dict | None:
    return _by_name(load_5e_data()["monsters"], name)


def find_monster(name: str) -> dict | None:
    """精确名 → 子串匹配（含中英文名）。"""
    data = load_5e_data()["monsters"]
    exact = _by_name(data, name)
    if exact:
        return exact
    lowered = name.lower()
    for m in data:
        if lowered and (lowered in m["name"] or lowered in m.get("eng_name", "").lower()
                        or m["name"] in name or (m.get("eng_name") and m["eng_name"].lower() in name)):
            return m
    return None


def get_item(name: str) -> dict | None:
    """在护甲/武器/药水/冒险装备中查找物品。"""
    items = load_5e_data()["items"]
    for key in ("armor", "weapons", "potions", "gear"):
        found = _by_name(items[key], name)
        if found:
            return {"kind": key, **found}
    return None


def get_spell(name: str) -> dict | None:
    return _by_name(load_5e_data()["spells"], name)


def get_feat(name: str) -> dict | None:
    return _by_name(load_5e_data()["feats"], name)


def get_condition(name: str) -> dict | None:
    return _by_name(load_5e_data()["conditions"], name)


def xp_for_cr(cr: str) -> int:
    return load_5e_data()["rules_misc"].get("cr_xp", {}).get(str(cr), 0)


def spell_list_for(class_name: str) -> dict:
    """职业法术表 {环位(str): [法术名]}。"""
    return load_5e_data()["spell_lists"].get("by_class", {}).get(class_name, {})


def rules_misc() -> dict:
    return load_5e_data()["rules_misc"]
