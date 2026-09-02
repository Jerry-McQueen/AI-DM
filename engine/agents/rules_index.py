"""5e 规则 RAG 检索索引（基于 reference/5etools-cn）。

- 倒排索引：拉丁词 + CJK 二元组（轻量中文检索，无需分词库）
- 懒加载 + 缓存：首次 search 时加载 data/rules_index.json
- search(query, types, k): TF 求和评分 + 名称命中加权
"""

from __future__ import annotations

import json
import os
import re
import threading

from engine.app_paths import resource_dir

_CJK_RE = re.compile(r"[一-鿿]+")
_WORD_RE = re.compile(r"[a-z0-9]+")

DEFAULT_INDEX = os.path.join(resource_dir(), "data", "rules_index.json")

# 名称命中的加权（比文本词频更重要）
_NAME_BONUS = 5.0
_NAME_EXACT_BONUS = 30.0  # 查询词是记录名子串时的高额加成
_META_BONUS = 2.0

# 模块词汇 ↔ 5e 数据集命名 的常用翻译差异桥接（查询词扩展）
_ALIASES = {
    "哥布林": ["地精"],
    "地精": ["哥布林"],
    "狗头人": ["犬人"],
    "骷髅": ["骷髅兵"],
    "僵尸": ["丧尸"],
    "吸血鬼": ["血族"],
    "狼人": ["狼化人"],
    "德鲁伊": ["德鲁依"],
    "魔法": ["法术"],
    "药水": ["魔药"],
    "诅咒": ["附魔诅咒"],
}


def _expand(query: str) -> list[str]:
    """查询扩展：返回原始查询 + 别名词。"""
    out = [query]
    for src, dst in _ALIASES.items():
        if src in query:
            out.append(query.replace(src, dst[0]))
    return out


def tokenize(text: str) -> list[str]:
    """拉丁词 + CJK 二元组。"""
    text = (text or "").lower()
    tokens = _WORD_RE.findall(text)
    for run in _CJK_RE.findall(text):
        if len(run) >= 2:
            tokens.extend(run[i : i + 2] for i in range(len(run) - 1))
        else:
            tokens.append(run)
    return tokens


class RulesIndex:
    """5e 规则索引：懒加载，线程安全缓存。"""

    _instance: "RulesIndex | None" = None
    _lock = threading.Lock()

    def __init__(self, index_path: str = DEFAULT_INDEX):
        self.index_path = index_path
        self.records: list[dict] = []
        self._inv: dict[str, dict[int, int]] = {}
        self._loaded = False

    @classmethod
    def get(cls, index_path: str = DEFAULT_INDEX) -> "RulesIndex":
        with cls._lock:
            if cls._instance is None or cls._instance.index_path != index_path:
                cls._instance = cls(index_path)
            return cls._instance

    def _load(self) -> None:
        if self._loaded:
            return
        with open(self.index_path, encoding="utf-8") as fh:
            self.records = json.load(fh)
        self._inv = {}
        for rid, rec in enumerate(self.records):
            text = rec.get("text", "")
            name = f"{rec.get('name', '')} {rec.get('eng_name', '')}".lower()
            for term in set(tokenize(text)):
                self._inv.setdefault(term, {})[rid] = self._inv.get(term, {}).get(rid, 0) + 1
            # 名称 token 额外加权（存为独立的名称分）
            for term in set(tokenize(name)):
                self._inv.setdefault(term, {})[rid] = (
                    self._inv.get(term, {}).get(rid, 0) + _NAME_BONUS
                )
        self._loaded = True

    def search(self, query: str, types: list[str] | None = None, k: int = 5) -> list[dict]:
        """检索 top-k 条记录（含命中分数）。

        评分 = Σ(idf × tf) + 名称精确命中加成 + 别名扩展查询取最大分。
        """
        self._load()
        n = max(len(self.records), 1)
        type_filter = set(types) if types else None

        scores: dict[int, float] = {}
        for q in _expand(query):
            terms = set(tokenize(q))
            if not terms:
                continue
            for term in terms:
                postings = self._inv.get(term, {})
                idf = 1.0 + __import__("math").log(n / (len(postings) + 1))
                for rid, tf in postings.items():
                    if type_filter is not None and self.records[rid].get("type") not in type_filter:
                        continue
                    scores[rid] = scores.get(rid, 0.0) + idf * tf

        if not scores:
            return []

        # 名称精确命中加成（整个查询是记录名的子串 → 高额加分）
        q_names = set(q.strip() for q in _expand(query) if q.strip())
        for rid in list(scores.keys()):
            rec = self.records[rid]
            name = f"{rec.get('name', '')}{rec.get('eng_name', '')}"
            if any(nm and nm in name for nm in q_names):
                scores[rid] += _NAME_EXACT_BONUS

        ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)[:k]
        results = []
        for rid, score in ranked:
            rec = dict(self.records[rid])
            rec["_score"] = round(score, 2)
            results.append(rec)
        return results

    def count(self, type_name: str | None = None) -> int:
        self._load()
        if type_name is None:
            return len(self.records)
        return sum(1 for r in self.records if r.get("type") == type_name)

    def by_name(self, name: str, type_name: str | None = None) -> list[dict]:
        """按精确名称（或子串）查找记录。"""
        self._load()
        out = []
        for rec in self.records:
            if type_name and rec.get("type") != type_name:
                continue
            if name and (name in rec.get("name", "") or name in rec.get("eng_name", "")):
                out.append(rec)
        return out[:10]


def format_records(records: list[dict], max_text: int = 160) -> str:
    """把检索结果格式化为给 LLM 的设定参考块。"""
    lines = []
    for r in records:
        text = (r.get("text") or "").replace("\n", " ").strip()
        if len(text) > max_text:
            text = text[:max_text] + "…"
        meta = f"（{r.get('meta')}）" if r.get("meta") else ""
        lines.append(f"- [{r.get('type')}] {r.get('name')}{meta}: {text}")
    return "\n".join(lines)
