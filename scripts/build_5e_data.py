"""构建 2024 XPHB 结构化规则数据（data/5e/）。

从 reference/5etools-cn/data 提取 2024 版（XPHB / XMM / XDMG）结构化数据，
输出 engine/dnd5e 所需的全部数值表。所有规则数值只取 edition=="one" / source 含
XPHB/XMM/XDMG 的条目，2014 版数据一律忽略。

输出文件（data/5e/）：
  class_tables.json   12 职业：生命骰/法术位/每级特性/ASI/传奇恩惠/技能选择/护甲受训/起始装备
  backgrounds.json    16 背景：属性加成选项/技能/工具/起源专长/装备
  species.json        10 物种：体型/速度/特性摘要
  feats.json          XPHB 专长：起源(O)/通用(G)/战斗风格(FS)/传奇恩惠(EB)
  spells.json         391 法术：环位/学派/施法时间/射程/成分/时长/豁免/伤害/描述
  spell_lists.json    职业法术表（人工表 ∪ 特性自动引用，人工优先）
  items.json          2024 护甲/盾牌/武器(含武器精通)/药水/冒险装备
  monsters.json       503 怪物（XMM）：AC/HP/六维/CR/动作解析(命中/伤害)/XP
  conditions.json     15 状态 + surprised/bloodied
  rules_misc.json     XP 表/CR→XP 表/购点成本/标准数列/固定生命值/法术位三表/2024 DMG 预算表

用法:
  python scripts/build_5e_data.py [--out data/5e]
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(ROOT, "reference", "5etools-cn", "data")
DEFAULT_OUT = os.path.join(ROOT, "data", "5e")

# ---------------------------------------------------------------------------
# 规则常量（2024 XPHB；法术位表行数据在 CN 仓库 class JSON 中缺失，按官方表
# 硬编码并交由 tests/test_build_5e_data.py 锁定）
# ---------------------------------------------------------------------------

XP_TABLE = [
    0, 300, 900, 2700, 6500, 14000, 23000, 34000, 48000, 64000,
    85000, 100000, 120000, 140000, 165000, 195000, 225000, 265000, 305000, 355000,
]
EPIC_LEVEL_INTERVAL = 30000  # 20 级后每 30000 XP 可选一专长（book-xphb §106 p.43）

# 经典 CR→XP 表（2025 MM 怪物无 XP 字段；用户已批准按 CR 对应 XP 发放）
CR_XP = {
    "0": 10, "1/8": 25, "1/4": 50, "1/2": 100, "1": 200, "2": 450, "3": 700,
    "4": 1100, "5": 1800, "6": 2300, "7": 2900, "8": 3900, "9": 5000,
    "10": 5900, "11": 7200, "12": 8400, "13": 10000, "14": 11500, "15": 13000,
    "16": 15000, "17": 18000, "18": 20000, "19": 22000, "20": 25000,
    "21": 33000, "22": 41000, "23": 50000, "24": 62000, "25": 75000,
    "26": 90000, "27": 105000, "28": 120000, "29": 135000, "30": 155000,
}

POINT_BUY_COSTS = {8: 0, 9: 1, 10: 2, 11: 3, 12: 4, 13: 5, 14: 7, 15: 9}
STANDARD_ARRAY = [15, 14, 13, 12, 10, 8]

# 升级固定生命值（book-xphb §100 p.42）
FIXED_HP = {
    "野蛮人": 7, "战士": 6, "圣武士": 6, "游侠": 6,
    "吟游诗人": 5, "牧师": 5, "德鲁伊": 5, "武僧": 5, "游荡者": 5, "魔契师": 5,
    "奇械师": 5, "术士": 4, "法师": 4,
}

# 全施法者法术位表（9 环 × 20 级）
_FULL = [
    [2, 0, 0, 0, 0, 0, 0, 0, 0],
    [3, 0, 0, 0, 0, 0, 0, 0, 0],
    [4, 2, 0, 0, 0, 0, 0, 0, 0],
    [4, 3, 0, 0, 0, 0, 0, 0, 0],
    [4, 3, 2, 0, 0, 0, 0, 0, 0],
    [4, 3, 3, 0, 0, 0, 0, 0, 0],
    [4, 3, 3, 1, 0, 0, 0, 0, 0],
    [4, 3, 3, 2, 0, 0, 0, 0, 0],
    [4, 3, 3, 3, 1, 0, 0, 0, 0],
    [4, 3, 3, 3, 2, 0, 0, 0, 0],
    [4, 3, 3, 3, 2, 1, 0, 0, 0],
    [4, 3, 3, 3, 2, 1, 0, 0, 0],
    [4, 3, 3, 3, 2, 1, 1, 0, 0],
    [4, 3, 3, 3, 2, 1, 1, 0, 0],
    [4, 3, 3, 3, 2, 1, 1, 1, 0],
    [4, 3, 3, 3, 2, 1, 1, 1, 0],
    [4, 3, 3, 3, 2, 1, 1, 1, 1],
    [4, 3, 3, 3, 3, 1, 1, 1, 1],
    [4, 3, 3, 3, 3, 2, 1, 1, 1],
    [4, 3, 3, 3, 3, 2, 2, 1, 1],
]
_HALF = [
    [0, 0, 0, 0, 0, 0, 0, 0, 0],
    [2, 0, 0, 0, 0, 0, 0, 0, 0],
    [3, 0, 0, 0, 0, 0, 0, 0, 0],
    [3, 0, 0, 0, 0, 0, 0, 0, 0],
    [4, 2, 0, 0, 0, 0, 0, 0, 0],
    [4, 2, 0, 0, 0, 0, 0, 0, 0],
    [4, 3, 0, 0, 0, 0, 0, 0, 0],
    [4, 3, 0, 0, 0, 0, 0, 0, 0],
    [4, 3, 2, 0, 0, 0, 0, 0, 0],
    [4, 3, 2, 0, 0, 0, 0, 0, 0],
    [4, 3, 3, 0, 0, 0, 0, 0, 0],
    [4, 3, 3, 0, 0, 0, 0, 0, 0],
    [4, 3, 3, 1, 0, 0, 0, 0, 0],
    [4, 3, 3, 1, 0, 0, 0, 0, 0],
    [4, 3, 3, 2, 0, 0, 0, 0, 0],
    [4, 3, 3, 2, 0, 0, 0, 0, 0],
    [4, 3, 3, 3, 1, 0, 0, 0, 0],
    [4, 3, 3, 3, 1, 0, 0, 0, 0],
    [4, 3, 3, 3, 2, 0, 0, 0, 0],
    [4, 3, 3, 3, 2, 0, 0, 0, 0],
]
# 2024 圣武士/游侠/奇械师：1 级即获得法术位（向上取整半施法进度）
_ARTIFICER = [
    [2, 0, 0, 0, 0, 0, 0, 0, 0],
    [2, 0, 0, 0, 0, 0, 0, 0, 0],
    [3, 0, 0, 0, 0, 0, 0, 0, 0],
    [3, 0, 0, 0, 0, 0, 0, 0, 0],
    [4, 2, 0, 0, 0, 0, 0, 0, 0],
    [4, 2, 0, 0, 0, 0, 0, 0, 0],
    [4, 3, 0, 0, 0, 0, 0, 0, 0],
    [4, 3, 0, 0, 0, 0, 0, 0, 0],
    [4, 3, 2, 0, 0, 0, 0, 0, 0],
    [4, 3, 2, 0, 0, 0, 0, 0, 0],
    [4, 3, 3, 0, 0, 0, 0, 0, 0],
    [4, 3, 3, 0, 0, 0, 0, 0, 0],
    [4, 3, 3, 1, 0, 0, 0, 0, 0],
    [4, 3, 3, 1, 0, 0, 0, 0, 0],
    [4, 3, 3, 2, 0, 0, 0, 0, 0],
    [4, 3, 3, 2, 0, 0, 0, 0, 0],
    [4, 3, 3, 3, 1, 0, 0, 0, 0],
    [4, 3, 3, 3, 1, 0, 0, 0, 0],
    [4, 3, 3, 3, 2, 0, 0, 0, 0],
    [4, 3, 3, 3, 2, 0, 0, 0, 0],
]
# 邪术师契约魔法：每级法术位数量与法术位环位
_WARLOCK_SLOT_COUNT = [1, 2, 2, 2, 2, 2, 2, 2, 2, 2, 3, 3, 3, 3, 3, 3, 3, 4, 4, 4]
_WARLOCK_SLOT_LEVEL = [1, 1, 2, 2, 3, 3, 4, 4, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5]

SCHOOL_NAMES = {
    "A": "防护", "C": "咒法", "D": "预言", "E": "惑控",
    "I": "幻术", "N": "死灵", "T": "变化", "V": "塑能",
}

ABILITY_CN = {
    "str": "力量", "dex": "敏捷", "con": "体质",
    "int": "智力", "wis": "感知", "cha": "魅力",
}

# 5etools 武器属性代码 → 中文术语（引擎按中文名判定）
WEAPON_PROPERTY_CN = {
    "2H": "双手", "L": "轻型", "F": "娴熟", "V": "万能",
    "A": "弹药", "H": "重型", "R": "触及", "T": "投掷",
    "LD": "装填", "S": "特殊",
}

TAG_RE = re.compile(r"\{@[a-zA-Z]+ [^}]*\}")
ATK_RE = re.compile(r"\{@atk[rw]? ?[^}]*\}")
HIT_RE = re.compile(r"\{@hit\s+([+-]?\d+)\}")
DMG_RE = re.compile(r"\{@damage\s+([0-9d+\- x]+)\}")
H_MARK_RE = re.compile(r"\{@h\}")
SPELL_REF_RE = re.compile(r"\{@spell\s+([^}|]+)")

# 无 {@hit} 时的按 CR 推定（构建期兜底，标记 estimated）
CR_TO_HIT_FALLBACK = [
    (1.0, 3), (5.0, 5), (9.0, 7), (13.0, 9), (17.0, 11), (999.0, 13),
]


def _strip_tags(text: str) -> str:
    text = TAG_RE.sub("", text or "")
    text = text.replace("{@h}", "").replace("{@atk", "").replace("{@hit", "").replace("{@damage", "")
    return re.sub(r"\s+", " ", text).strip()


def _flatten(value, depth=0, max_len=600) -> str:
    """把 5etools 嵌套内容扁平为纯文本。"""
    if depth > 6:
        return ""
    parts = []
    if isinstance(value, str):
        parts.append(_strip_tags(value))
    elif isinstance(value, dict):
        for k in ("name", "entries", "items", "caption"):
            if k in value:
                parts.append(_flatten(value[k], depth + 1))
    elif isinstance(value, list):
        for item in value:
            parts.append(_flatten(item, depth + 1))
    out = " ".join(p for p in parts if p)
    return out[:max_len]


def _load_json(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


# ---------------------------------------------------------------------------
# 职业
# ---------------------------------------------------------------------------

def _xphb_classes():
    """遍历 class/*.json，返回 [(class_name, entry)]。"""
    out = []
    cls_dir = os.path.join(DATA_DIR, "class")
    for fname in sorted(os.listdir(cls_dir)):
        if not fname.startswith("class-") or not fname.endswith(".json"):
            continue
        if "sidekick" in fname or "mystic" in fname:
            continue
        try:
            data = _load_json(os.path.join(cls_dir, fname))
        except Exception as exc:  # noqa: BLE001
            print(f"[warn] 跳过 class/{fname}: {exc}")
            continue
        for c in data.get("class", []):
            if c.get("edition") == "one":
                out.append((fname, data, c))
    return out


def _slot_table_for(c) -> list | None:
    prog = c.get("casterProgression")
    if prog == "full":
        return {"type": "full", "slots": _FULL}
    if prog in ("half", "artificer"):
        # 2024：圣武士/游侠/奇械师 1 级即获得法术位
        return {"type": "artificer", "slots": _ARTIFICER}
    if prog == "pact":
        return {
            "type": "pact",
            "slot_count": _WARLOCK_SLOT_COUNT,
            "slot_level": _WARLOCK_SLOT_LEVEL,
        }
    return None


def _features_of(data: dict) -> list[dict]:
    """从 classFeature 数组取 XPHB 详细特性。"""
    feats = []
    for f in data.get("classFeature", []):
        if f.get("classSource") != "XPHB":
            continue
        level = f.get("level")
        name = f.get("name")
        if level is None or not name:
            continue
        feats.append({
            "level": int(level),
            "name": name,
            "desc": _flatten(f.get("entries", []), max_len=400),
        })
    feats.sort(key=lambda x: x["level"])
    return feats


def build_class_tables() -> list[dict]:
    tables = []
    for fname, data, c in _xphb_classes():
        features = _features_of(data)
        name = c.get("name", "")
        sp = c.get("startingProficiencies") or {}
        skills = sp.get("skills") or []
        skill_choice = None
        if skills and isinstance(skills[0], dict):
            ch = skills[0].get("choose", {})
            skill_choice = {"count": ch.get("count", 0), "from": ch.get("from", [])}
        feat_prog = []
        for fp in c.get("featProgression", []):
            for lvl in sorted(fp.get("progression", {}), key=lambda x: int(x)):
                feat_prog.append({
                    "name": fp.get("name", ""),
                    "category": "".join(fp.get("category", [])),
                    "level": int(lvl),
                })
        tables.append({
            "name": name,
            "eng_name": c.get("ENG_name", ""),
            "hit_die": {"number": (c.get("hd") or {}).get("number", 1),
                        "faces": (c.get("hd") or {}).get("faces", 6)},
            "primary_ability": list((c.get("primaryAbility") or [{}])[0].keys()) if c.get("primaryAbility") else [],
            "caster_progression": c.get("casterProgression"),
            "spellcasting_ability": c.get("spellcastingAbility"),
            "spell_slots": _slot_table_for(c),
            "cantrips_known": c.get("cantripProgression"),
            "spells_known": c.get("spellsKnownProgressionFixed"),
            "prepared_spells": c.get("preparedSpellsProgression"),
            "features": features,
            "asi_levels": [f["level"] for f in features if f["name"] == "属性值提升"],
            "feat_progression": feat_prog,
            "skill_choices": skill_choice,
            "armor_training": sp.get("armor") or [],
            "weapon_proficiencies": sp.get("weapons") or [],
            "starting_equipment": c.get("startingEquipment"),
            "subclass_title": c.get("subclassTitle"),
        })
    tables.sort(key=lambda x: x["name"])
    return tables


# ---------------------------------------------------------------------------
# 背景 / 物种 / 专长
# ---------------------------------------------------------------------------

def _parse_ability_options(ability):
    """背景 ability 字段 → [{kind: '2_1'|'1_1_1', from: [...]}]。"""
    out = []
    if not isinstance(ability, list):
        return out
    for entry in ability:
        weighted = (entry.get("choose") or {}).get("weighted") or {}
        weights = weighted.get("weights") or []
        opts = weighted.get("from") or []
        if weights == [2, 1]:
            out.append({"kind": "2_1", "from": opts})
        elif weights == [1, 1, 1]:
            out.append({"kind": "1_1_1", "from": opts})
    return out


def _prof_keys(profs):
    """[{key: true}] → [key]。"""
    out = []
    for p in profs or []:
        if isinstance(p, dict):
            out.extend(k for k, v in p.items() if v)
        elif isinstance(p, str):
            out.append(p)
    return out


def build_backgrounds() -> list[dict]:
    data = _load_json(os.path.join(DATA_DIR, "backgrounds.json"))
    out = []
    for b in data.get("background", []):
        if b.get("source") != "XPHB":
            continue
        feats = list((b.get("feats") or [{}])[0].keys()) if b.get("feats") else []
        origin_feat = feats[0].split("|")[0] if feats else None
        out.append({
            "name": b.get("name"),
            "eng_name": b.get("ENG_name", ""),
            "ability_options": _parse_ability_options(b.get("ability")),
            "skills": _prof_keys(b.get("skillProficiencies")),
            "tools": _prof_keys(b.get("toolProficiencies")),
            "origin_feat": origin_feat,
            "equipment": b.get("startingEquipment"),
        })
    out.sort(key=lambda x: x["name"])
    return out


def build_species() -> list[dict]:
    data = _load_json(os.path.join(DATA_DIR, "races.json"))
    out = []
    for r in data.get("race", []):
        if r.get("source") != "XPHB":
            continue
        speed = r.get("speed")
        if isinstance(speed, dict):
            speed = speed.get("walk", speed)
        out.append({
            "name": r.get("name"),
            "eng_name": r.get("ENG_name", ""),
            "size": r.get("size"),
            "speed": speed,
            "darkvision": r.get("darkvision"),
            "traits": _flatten(r.get("entries", []), max_len=500),
        })
    out.sort(key=lambda x: x["name"])
    return out


def _feat_category(cat) -> str:
    s = "".join(cat or [])
    return s


def build_feats() -> list[dict]:
    data = _load_json(os.path.join(DATA_DIR, "feats.json"))
    out = []
    for f in data.get("feat", []):
        if f.get("source") != "XPHB":
            continue
        prereq_level = None
        for p in f.get("prerequisite") or []:
            if isinstance(p, dict) and p.get("level"):
                prereq_level = p["level"]
        out.append({
            "name": f.get("name"),
            "eng_name": f.get("ENG_name", ""),
            "category": _feat_category(f.get("category")),
            "prereq_level": prereq_level,
            "repeatable": bool(f.get("repeatable")),
            "desc": _flatten(f.get("entries", []), max_len=500),
        })
    out.sort(key=lambda x: (x["category"], x["name"]))
    return out


# ---------------------------------------------------------------------------
# 法术
# ---------------------------------------------------------------------------

def _time_text(t) -> str:
    if not t:
        return ""
    parts = []
    for seg in t:
        n = seg.get("number")
        u = seg.get("unit")
        parts.append(f"{n}{u}" if n else str(u))
    return "/".join(parts)


def _range_text(r) -> str:
    if not r:
        return ""
    if r.get("type") == "point":
        d = r.get("distance") or {}
        amount = d.get("amount", "")
        unit = d.get("type", "")
        return f"{amount}{'尺' if unit == 'feet' else unit}"
    return r.get("type", "")


def _duration_text(d) -> str:
    if not d:
        return ""
    parts = []
    for seg in d:
        if seg.get("type"):
            parts.append(str(seg["type"]))
        elif seg.get("duration"):
            parts.append(_time_text([seg["duration"]]))
    return "/".join(parts)


def build_spells() -> list[dict]:
    data = _load_json(os.path.join(DATA_DIR, "spells", "spells-xphb.json"))
    out = []
    for s in data.get("spell", []):
        entries = s.get("entries", [])
        desc = _flatten(entries, max_len=1200)
        comps = s.get("components") or {}
        out.append({
            "name": s.get("name"),
            "eng_name": s.get("ENG_name", ""),
            "level": s.get("level"),
            "school": s.get("school"),
            "school_cn": SCHOOL_NAMES.get(s.get("school", ""), ""),
            "time": _time_text(s.get("time")),
            "range": _range_text(s.get("range")),
            "components": {"v": bool(comps.get("v")), "s": bool(comps.get("s")),
                           "m": bool(comps.get("m"))},
            "duration": _duration_text(s.get("duration")),
            "saving_throw": s.get("savingThrow"),
            "damage_types": s.get("damageInflict"),
            "ritual": bool(s.get("meta") and "R" in s["meta"] if s.get("meta") else False),
            "concentration": bool(s.get("duration") and any(
                isinstance(x, dict) and x.get("concentration") for x in s["duration"])),
            "description": desc,
        })
    out.sort(key=lambda x: (x["level"], x["name"]))
    return out


# ---------------------------------------------------------------------------
# 职业法术表：人工表 + 特性中的 {@spell} 自动引用
# ---------------------------------------------------------------------------

def _class_spell_refs() -> dict[str, set[str]]:
    """从 classFeature/subclassFeature 条目提取 {@spell 名|XPHB} 引用。"""
    refs: dict[str, set[str]] = {}
    cls_dir = os.path.join(DATA_DIR, "class")
    for fname in sorted(os.listdir(cls_dir)):
        if not fname.startswith("class-") or not fname.endswith(".json"):
            continue
        try:
            data = _load_json(os.path.join(cls_dir, fname))
        except Exception:  # noqa: BLE001
            continue
        for key in ("classFeature", "subclassFeature"):
            for f in data.get(key, []):
                if f.get("classSource") != "XPHB" and f.get("source") != "XPHB":
                    continue
                class_name = f.get("className", "")
                if not class_name:
                    continue
                for m in SPELL_REF_RE.finditer(json.dumps(f.get("entries", []), ensure_ascii=False)):
                    spell = m.group(1).split("|")[0].strip()
                    if spell:
                        refs.setdefault(class_name, set()).add(spell)
    return refs


def build_spell_lists(manual: dict, refs: dict[str, set[str]]) -> dict:
    merged = {}
    for cls, by_level in manual.items():
        if cls.startswith("_"):
            continue
        merged[cls] = {k: list(v) for k, v in by_level.items()}
    auto_added = {}
    for cls, names in refs.items():
        if cls not in merged:
            continue
        known = set()
        for v in merged[cls].values():
            known.update(v)
        extras = sorted(n for n in names if n not in known)
        if extras:
            auto_added[cls] = extras
    return {"by_class": merged, "auto_refs": auto_added}


# ---------------------------------------------------------------------------
# 物品
# ---------------------------------------------------------------------------

def _mastery_name(mastery) -> str | None:
    """['失衡|XPHB'] → '失衡'。"""
    if isinstance(mastery, list) and mastery:
        return mastery[0].split("|")[0]
    return None


def build_items() -> dict:
    base = _load_json(os.path.join(DATA_DIR, "items-base.json"))
    baseitems = base.get("baseitem", [])

    armor = []
    weapons = []
    gear = []
    for x in baseitems:
        src = x.get("source", "")
        if "XPHB" not in str(src):
            continue
        t = x.get("type", "")
        if t.startswith(("LA", "MA", "HA")):
            armor.append({
                "name": x.get("name"), "category": t.split("|")[0],
                "ac": x.get("ac"), "strength": x.get("strength"),
                "stealth_disadvantage": bool(x.get("stealth")),
                "weight": x.get("weight"), "value_cp": x.get("value"),
            })
        elif t.startswith("S|"):
            armor.append({
                "name": x.get("name"), "category": "S",
                "ac": x.get("ac"), "strength": None,
                "stealth_disadvantage": False,
                "weight": x.get("weight"), "value_cp": x.get("value"),
            })
        elif t.startswith(("M|", "R|")):
            props = []
            for p in (x.get("property") or []):
                code = ""
                if isinstance(p, str):
                    code = p.split("|")[0]
                elif isinstance(p, dict):
                    code = list(p.keys())[0].split("|")[0] if p else ""
                if code and code not in ("uid", "note"):
                    props.append(WEAPON_PROPERTY_CN.get(code, code))
            weapons.append({
                "name": x.get("name"), "kind": "melee" if t.startswith("M") else "ranged",
                "category": x.get("weaponCategory"),
                "damage": x.get("dmg1"), "damage_type": x.get("dmgType"),
                "properties": props,
                "mastery": _mastery_name(x.get("mastery")),
                "weight": x.get("weight"), "value_cp": x.get("value"),
            })
        elif t.startswith("AT|"):
            gear.append({
                "name": x.get("name"), "weight": x.get("weight"), "value_cp": x.get("value"),
            })

    # 药水（items.json，type "P|XPHB"）
    items = _load_json(os.path.join(DATA_DIR, "items.json"))
    potions = []
    for x in items.get("item", []):
        if x.get("type") != "P|XPHB":
            continue
        healing = ""
        m = re.search(r"\{@dice\s+([0-9d+\- x]+)\}", json.dumps(x.get("entries", []), ensure_ascii=False))
        if m:
            healing = m.group(1).replace(" ", "")
        potions.append({
            "name": x.get("name"), "rarity": x.get("rarity"),
            "value_cp": x.get("value"), "healing": healing,
            "desc": _flatten(x.get("entries", []), max_len=300),
        })
    potions.sort(key=lambda x: x["name"])

    masteries = []
    for m in base.get("itemMastery", []):
        if m.get("source") == "XPHB":
            masteries.append({"name": m.get("name"), "desc": _flatten(m.get("entries", []), max_len=400)})
    masteries.sort(key=lambda x: x["name"])

    return {
        "armor": sorted(armor, key=lambda x: (x["category"], x["name"])),
        "weapons": sorted(weapons, key=lambda x: x["name"]),
        "potions": potions,
        "gear": sorted(gear, key=lambda x: x["name"]),
        "masteries": masteries,
    }


# ---------------------------------------------------------------------------
# 怪物
# ---------------------------------------------------------------------------

def _cr_num(cr) -> float:
    if isinstance(cr, dict):
        cr = cr.get("cr", 0)
    try:
        if "/" in str(cr):
            a, b = str(cr).split("/")
            return float(a) / float(b)
        return float(cr)
    except (ValueError, ZeroDivisionError, TypeError):  # noqa: BLE001
        return 0.0


def _cr_to_hit_fallback(cr_num: float) -> int:
    for upper, bonus in CR_TO_HIT_FALLBACK:
        if cr_num < upper:
            return bonus
    return 13


def _parse_action_entries(entries: list) -> dict:
    """解析动作条目：命中加值与伤害表达式。"""
    text = json.dumps(entries, ensure_ascii=False)
    to_hit = None
    m = HIT_RE.search(text)
    if m:
        to_hit = int(m.group(1))
    dmg_exprs = [e.replace(" ", "") for e in DMG_RE.findall(text)]
    has_h_mark = bool(H_MARK_RE.search(text))
    is_attack = bool(to_hit is not None or dmg_exprs or ATK_RE.search(text))
    return {
        "to_hit": to_hit,
        "damage": dmg_exprs,
        "has_hit_mark": has_h_mark,
        "is_attack": is_attack,
        "raw_text": _strip_tags(text)[:200],
    }


def _monster_xp(cr: str) -> int:
    return CR_XP.get(str(cr), 0)


def _parse_spellcasting(sc) -> dict:
    out = {"will": [], "daily": {}, "spell_attack": None, "save_dc": None}
    if not isinstance(sc, list):
        return out
    for entry in sc:
        if not isinstance(entry, dict):
            continue
        header = json.dumps(entry.get("headerEntries", []), ensure_ascii=False)
        m = re.search(r"\{@dc\s+(\d+)\}", header)
        if m:
            out["save_dc"] = int(m.group(1))
        m = re.search(r"\{@atk\s+([+-]?\d+)\}", header)
        if m:
            out["spell_attack"] = int(m.group(1))
        for w in entry.get("will", []):
            if isinstance(w, str):
                out["will"].append(w.split("|")[0])
        for lvl, names in (entry.get("daily") or {}).items():
            if isinstance(names, list):
                out["daily"][str(lvl)] = [n.split("|")[0] for n in names if isinstance(n, str)]
    return out


def build_monsters() -> list[dict]:
    data = _load_json(os.path.join(DATA_DIR, "bestiary", "bestiary-xmm.json"))
    out = []
    for m in data.get("monster", []):
        cr = m.get("cr")
        cr_num = _cr_num(cr)
        ac_raw = m.get("ac") or [10]
        if isinstance(ac_raw, list):
            first = ac_raw[0]
            ac = first.get("ac") if isinstance(first, dict) else first
        else:
            ac = ac_raw
        speed = m.get("speed") or {}
        actions = []
        for a in m.get("action", []):
            parsed = _parse_action_entries(a.get("entries", []))
            if not parsed["is_attack"] and not parsed["raw_text"]:
                continue
            to_hit = parsed["to_hit"]
            estimated = False
            if parsed["is_attack"] and to_hit is None:
                to_hit = _cr_to_hit_fallback(cr_num)
                estimated = True
            usable = bool(parsed["damage"]) or not parsed["is_attack"]
            actions.append({
                "name": a.get("name", ""),
                "to_hit": to_hit,
                "to_hit_estimated": estimated,
                "damage": parsed["damage"],
                "usable": usable,
                "text": parsed["raw_text"],
            })
        out.append({
            "name": m.get("name"),
            "eng_name": m.get("ENG_name", ""),
            "type": m.get("type"),
            "size": m.get("size"),
            "cr": cr,
            "cr_num": cr_num,
            "xp": _monster_xp(cr),
            "ac": ac,
            "hp": {"average": (m.get("hp") or {}).get("average", 10),
                   "formula": (m.get("hp") or {}).get("formula", "")},
            "speed": {k: v for k, v in speed.items() if isinstance(v, (int, float))},
            "stats": {
                "str": m.get("str"), "dex": m.get("dex"), "con": m.get("con"),
                "int": m.get("int"), "wis": m.get("wis"), "cha": m.get("cha"),
            },
            "save": m.get("save") or {},
            "skill": m.get("skill") or {},
            "actions": actions,
            "spellcasting": _parse_spellcasting(m.get("spellcasting")),
        })
    out.sort(key=lambda x: x["name"])
    return out


# ---------------------------------------------------------------------------
# 状态
# ---------------------------------------------------------------------------

def build_conditions() -> list[dict]:
    data = _load_json(os.path.join(DATA_DIR, "conditionsdiseases.json"))
    out = []
    for c in data.get("condition", []):
        if c.get("source") != "XPHB":
            continue
        out.append({"name": c.get("name"), "desc": _flatten(c.get("entries", []), max_len=400)})
    for s in data.get("status", []):
        if s.get("source") == "XPHB" and s.get("name") in ("突袭", "浴血"):
            out.append({"name": s.get("name"), "desc": _flatten(s.get("entries", []), max_len=400)})
    out.sort(key=lambda x: x["name"])
    return out


# ---------------------------------------------------------------------------
# rules_misc
# ---------------------------------------------------------------------------

def _dmg_budget_table() -> dict:
    """从 book-xdmg.json 提取 2024 DMG 人均经验值预算表（低/中等/高等）。"""
    path = os.path.join(DATA_DIR, "book", "book-xdmg.json")
    if not os.path.isfile(path):
        return {}
    data = _load_json(path)
    try:
        table = (data["data"][3]["entries"][6]["entries"][8]["entries"][3]
                 ["entries"][2]["entries"][1])
        rows = table.get("rows", [])
        return {
            str(row[0]): {"low": _int_or(row[1], 0), "moderate": _int_or(row[2], 0),
                          "high": _int_or(row[3], 0)}
            for row in rows if len(row) >= 4
        }
    except (KeyError, IndexError, TypeError):  # noqa: BLE001
        print("[warn] 无法提取 2024 DMG 预算表，使用空表")
        return {}


def _int_or(v, default):
    try:
        return int(str(v).replace(",", ""))
    except (ValueError, TypeError):  # noqa: BLE001
        return default


def build_rules_misc() -> dict:
    return {
        "xp_table": XP_TABLE,
        "epic_level_interval": EPIC_LEVEL_INTERVAL,
        "cr_xp": CR_XP,
        "point_buy_costs": POINT_BUY_COSTS,
        "standard_array": STANDARD_ARRAY,
        "fixed_hp": FIXED_HP,
        "proficiency_bonus": [2, 2, 2, 2, 3, 3, 3, 3, 4, 4, 4, 4, 5, 5, 5, 5, 6, 6, 6, 6],
        "spell_slots_full": _FULL,
        "spell_slots_half": _HALF,
        "spell_slots_artificer": _ARTIFICER,
        "warlock_slot_count": _WARLOCK_SLOT_COUNT,
        "warlock_slot_level": _WARLOCK_SLOT_LEVEL,
        "school_names": SCHOOL_NAMES,
        "dmg_budget": _dmg_budget_table(),
    }


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------

def _write(out_dir: str, name: str, obj) -> None:
    path = os.path.join(out_dir, name)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=1)
    print(f"  写入 {name} ({os.path.getsize(path) / 1024:.0f} KB)")


def _report_coverage(spells: list[dict], spell_lists: dict) -> None:
    """打印法术表覆盖率：哪些法术未归属任何职业。"""
    assigned = set()
    for cls, by_level in spell_lists.get("by_class", {}).items():
        for names in by_level.values():
            assigned.update(names)
    missing = [s["name"] for s in spells if s["name"] not in assigned]
    print(f"[覆盖率] 法术归属: {len(spells) - len(missing)}/{len(spells)}")
    if missing:
        print(f"[覆盖率] 未归属法术 ({len(missing)}):")
        for name in missing:
            print(f"          - {name}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Build 2024 XPHB structured rules data")
    parser.add_argument("--out", default=DEFAULT_OUT)
    args = parser.parse_args()

    if not os.path.isdir(DATA_DIR):
        print(f"[error] 未找到 5etools-cn 数据目录: {DATA_DIR}")
        sys.exit(1)

    os.makedirs(args.out, exist_ok=True)

    print("[1/9] 职业表...")
    classes = build_class_tables()
    _write(args.out, "class_tables.json", classes)
    print(f"       职业: {len(classes)} | ASI/EpicBoon 检查: "
          f"{sum(1 for c in classes if c['asi_levels'])} 个有 ASI")

    print("[2/9] 背景/物种/专长...")
    backgrounds = build_backgrounds()
    species = build_species()
    feats = build_feats()
    _write(args.out, "backgrounds.json", backgrounds)
    _write(args.out, "species.json", species)
    _write(args.out, "feats.json", feats)
    print(f"       背景: {len(backgrounds)} | 物种: {len(species)} | 专长: {len(feats)}")

    print("[3/9] 法术...")
    spells = build_spells()
    _write(args.out, "spells.json", spells)
    print(f"       法术: {len(spells)}")

    print("[4/9] 职业法术表（人工表 ∪ 特性自动引用）...")
    manual_path = os.path.join(args.out, "manual", "spell_lists_manual.json")
    manual = {}
    if os.path.isfile(manual_path):
        manual = _load_json(manual_path)
    else:
        print("[warn] 未找到人工法术表 data/5e/manual/spell_lists_manual.json")
    refs = _class_spell_refs()
    spell_lists = build_spell_lists(manual, refs)
    _write(args.out, "spell_lists.json", spell_lists)
    spell_names = {s["name"] for s in spells}
    unknown = []
    for cls, by_level in manual.items():
        if cls.startswith("_"):
            continue
        for lvl, names in by_level.items():
            for n in names:
                if n not in spell_names:
                    unknown.append(f"{cls} L{lvl}: {n}")
    if unknown:
        print(f"[warn] 人工法术表含 {len(unknown)} 个不存在于 spells.json 的法术名:")
        for u in unknown:
            print(f"        {u}")
    _report_coverage(spells, spell_lists)

    print("[5/9] 物品...")
    items = build_items()
    _write(args.out, "items.json", items)
    print(f"       护甲+盾: {len(items['armor'])} | 武器: {len(items['weapons'])} "
          f"| 药水: {len(items['potions'])} | 冒险装备: {len(items['gear'])} | 精通: {len(items['masteries'])}")

    print("[6/9] 怪物（XMM）...")
    monsters = build_monsters()
    _write(args.out, "monsters.json", monsters)
    usable = sum(1 for m in monsters if any(a["usable"] for a in m["actions"]))
    est = sum(1 for m in monsters for a in m["actions"] if a.get("to_hit_estimated"))
    print(f"       怪物: {len(monsters)} | 至少1个可用动作: {usable} | 推定命中加值: {est}")

    print("[7/9] 状态...")
    conditions = build_conditions()
    _write(args.out, "conditions.json", conditions)
    print(f"       状态: {len(conditions)}")

    print("[8/9] 规则常量...")
    rules_misc = build_rules_misc()
    _write(args.out, "rules_misc.json", rules_misc)
    print(f"       DMG预算表行: {len(rules_misc['dmg_budget'])}")

    print("[9/9] 完成")


if __name__ == "__main__":
    main()
