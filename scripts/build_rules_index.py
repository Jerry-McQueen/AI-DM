"""构建 5e 规则 RAG 索引。

扫描 reference/5etools-cn/data/ 中的 SRD JSON，提取记录并输出到 data/rules_index.json。

记录 schema:
  {type, name, eng_name, source, meta, text}
  - type: monster | race | background | class | spell | item | feat | condition | language
  - meta: 一句话元信息（类型/等级/体型等），供 LLM 快速理解
  - text: 扁平化可搜索文本（去 {@...} 标记，条目扁平化，限长）

用法:
  python scripts/build_rules_index.py [--out data/rules_index.json]
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(ROOT, "reference", "5etools-cn", "data")
DEFAULT_OUT = os.path.join(ROOT, "data", "rules_index.json")

META_KEYS = {"_meta", "date", "dip", "addons", "invertedHeaderSuffixes"}
TAG_RE = re.compile(r"\{@[a-zA-Z]+ [^}]*\}")  # 5etools {@tag content} 标记
_EMPTY = {"", " ", "-", "无", None}


def _strip_tags(text: str) -> str:
    text = TAG_RE.sub("", text or "")
    text = text.replace("{@h}", "").replace("{@damage", "").replace("{@hit", "")
    return text.strip()


def _flatten(value, depth=0) -> str:
    """把 5etools 嵌套内容（字符串/字典 entries/列表）扁平为纯文本。"""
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
    return " ".join(p for p in parts if p)


def _entries_text(obj: dict, keys=("entries", "trait", "action", "legendary", "reaction", "bonus",
                                   "regionalEffects", "lairActions", "description", "spellcasting")) -> str:
    """从对象中提取常见文本字段（扁平化）。"""
    parts = []
    for key in keys:
        val = obj.get(key)
        if isinstance(val, list):
            for item in val:
                if isinstance(item, dict) and item.get("name") and item.get("entries"):
                    parts.append(f"{item.get('name')}: {_flatten(item.get('entries'))}")
                else:
                    parts.append(_flatten(item))
        elif isinstance(val, dict):
            parts.append(_flatten(val))
        elif isinstance(val, str):
            parts.append(_strip_tags(val))
    return " ".join(p for p in parts if p)


def _stats_line(obj: dict) -> str:
    """怪物统计速览。"""
    bits = []
    if obj.get("type"):
        bits.append(f"类型:{obj['type']}")
    if obj.get("size"):
        bits.append(f"体型:{'/'.join(obj['size']) if isinstance(obj['size'], list) else obj['size']}")
    if obj.get("cr") is not None:
        bits.append(f"挑战等级:{obj['cr']}")
    for k in ("ac", "hp", "speed"):
        if obj.get(k):
            bits.append(f"{k}:{json.dumps(obj[k], ensure_ascii=False)}")
    if obj.get("languages"):
        bits.append(f"语言:{obj['languages']}")
    return " ".join(bits)


def _load_json(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def collect_bestiary() -> list[dict]:
    records = []
    bestiary_dir = os.path.join(DATA_DIR, "bestiary")
    if not os.path.isdir(bestiary_dir):
        return records
    for fname in sorted(os.listdir(bestiary_dir)):
        if not fname.endswith(".json"):
            continue
        try:
            data = _load_json(os.path.join(bestiary_dir, fname))
        except Exception as exc:  # noqa: BLE001
            print(f"[warn] 跳过 {fname}: {exc}")
            continue
        for m in data.get("monster", []):
            name = m.get("name", "")
            if not name:
                continue
            body = _entries_text(m)
            records.append({
                "type": "monster",
                "name": name,
                "eng_name": m.get("ENG_name", ""),
                "source": m.get("source", ""),
                "meta": _stats_line(m),
                "text": f"{name} {body}".strip(),
            })
    return records


def collect_simple(rel_path, type_name, meta_fn) -> list[dict]:
    """处理单文件集合：{type_name}_key = [...]。"""
    records = []
    path = os.path.join(DATA_DIR, rel_path)
    if not os.path.isfile(path):
        return records
    try:
        data = _load_json(path)
    except Exception as exc:  # noqa: BLE001
        print(f"[warn] 跳过 {rel_path}: {exc}")
        return records
    keys = [k for k in data.keys() if k not in META_KEYS and isinstance(data[k], list)]
    if not keys:
        return records
    for item in data[keys[0]]:
        name = item.get("name", "")
        if not name:
            continue
        text = _entries_text(item)
        meta = meta_fn(item) if meta_fn else ""
        records.append({
            "type": type_name,
            "name": name,
            "eng_name": item.get("ENG_name", ""),
            "source": item.get("source", ""),
            "meta": meta,
            "text": f"{name} {text}".strip(),
        })
    return records


def collect_classes() -> list[dict]:
    records = []
    cls_dir = os.path.join(DATA_DIR, "class")
    if not os.path.isdir(cls_dir):
        return records
    for fname in sorted(os.listdir(cls_dir)):
        if not fname.startswith("class-") or not fname.endswith(".json"):
            continue
        try:
            data = _load_json(os.path.join(cls_dir, fname))
        except Exception as exc:  # noqa: BLE001
            print(f"[warn] 跳过 class/{fname}: {exc}")
            continue
        for c in data.get("class", []):
            name = c.get("name", "")
            if not name:
                continue
            body = _entries_text(c, keys=("entries", "classFeatures"))
            hd = c.get("hd", {})
            meta = f"生命骰:{hd.get('number', '')}d{hd.get('faces', '')} 职业特性" if hd else "职业"
            records.append({
                "type": "class",
                "name": name,
                "eng_name": c.get("ENG_name", ""),
                "source": c.get("source", ""),
                "meta": meta,
                "text": f"{name} {body}".strip(),
            })
    return records


def collect_spells() -> list[dict]:
    records = []
    spell_dir = os.path.join(DATA_DIR, "spells")
    if not os.path.isdir(spell_dir):
        return records
    for fname in sorted(os.listdir(spell_dir)):
        if not fname.startswith("spells-") or not fname.endswith(".json"):
            continue
        try:
            data = _load_json(os.path.join(spell_dir, fname))
        except Exception as exc:  # noqa: BLE001
            print(f"[warn] 跳过 spells/{fname}: {exc}")
            continue
        for s in data.get("spell", []):
            name = s.get("name", "")
            if not name:
                continue
            body = _entries_text(s)
            school = s.get("school", "")
            lvl = s.get("level")
            meta = " ".join(filter(None, [
                f"{lvl}环" if isinstance(lvl, int) else (f"{lvl}环" if lvl else ""),
                f"学派:{school}" if school else "",
                s.get("time", "") and f"施法:{json.dumps(s['time'], ensure_ascii=False)}",
                s.get("range", "") and f"距离:{json.dumps(s['range'], ensure_ascii=False)}",
                s.get("duration", "") and f"持续:{json.dumps(s['duration'], ensure_ascii=False)}",
            ]))
            records.append({
                "type": "spell",
                "name": name,
                "eng_name": s.get("ENG_name", ""),
                "source": s.get("source", ""),
                "meta": meta,
                "text": f"{name} {body}".strip(),
            })
    return records


def main() -> None:
    parser = argparse.ArgumentParser(description="Build 5e rules RAG index")
    parser.add_argument("--out", default=DEFAULT_OUT)
    args = parser.parse_args()

    if not os.path.isdir(DATA_DIR):
        print(f"[error] 未找到 5etools-cn 数据目录: {DATA_DIR}\n请先克隆: "
              f"git clone --depth 1 --branch cn2.0 https://github.com/tjliqy/5etools-cn.git reference/5etools-cn")
        sys.exit(1)

    t0 = time.time()
    print(f"[1/8] bestiary (怪物)...")
    records = collect_bestiary()
    print(f"       +{len(records)}")

    def _race_meta(i):
        return f"体型:{i.get('size', '')} 速度:{i.get('speed', '')}"

    records += collect_simple("races.json", "race", _race_meta)
    records += collect_simple("backgrounds.json", "background", None)
    records += collect_simple("feats.json", "feat", None)
    records += collect_simple("conditionsdiseases.json", "condition", None)
    records += collect_simple("languages.json", "language", lambda i: f"使用生物:{i.get('typicalSpeakers', '')}")
    print(f"[2/8] races/backgrounds/feats/conditions/languages 完成")

    print(f"[3/8] classes (职业)...")
    c = collect_classes()
    records += c
    print(f"       +{len(c)}")

    print(f"[4/8] spells (法术)...")
    s = collect_spells()
    records += s
    print(f"       +{len(s)}")

    print(f"[5/8] items (物品)...")
    items = collect_simple("items.json", "item",
                           lambda i: f"类型:{i.get('type', '')} 稀有度:{i.get('rarity', '')}")
    records += items
    print(f"       +{len(items)}")

    # 记录级文本限长，控制索引体积
    for r in records:
        if len(r["text"]) > 1200:
            r["text"] = r["text"][:1200]

    print(f"[6/8] 统计...")
    by_type: dict[str, int] = {}
    for r in records:
        by_type[r["type"]] = by_type.get(r["type"], 0) + 1
    for t, n in sorted(by_type.items()):
        print(f"       {t}: {n}")

    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(records, fh, ensure_ascii=False)
    size_mb = os.path.getsize(args.out) / 1024 / 1024
    print(f"[7/8] 已写入 {args.out} ({size_mb:.1f} MB)")
    print(f"[8/8] 完成，耗时 {time.time() - t0:.1f}s")


if __name__ == "__main__":
    main()
