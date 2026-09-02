"""骰子引擎 — 确定性、可审计。

设计：
- 所有掷骰经 roll() 产生 RollResult，并写入 RollLog（可审计记录）。
- RNG 可注入：战斗开始时生成 rng_seed 并随存档持久化，同 seed 回放一致。
- 每条记录带 visibility（public/secret）：secret 记录对外（玩家视图）脱敏
  result=None，仅 DM 视图（roll_log 端点）可见真值。

2024 规则：优势/劣势 = 掷 2d20 取高/低；暴击 = 伤害骰掷两次（由战斗引擎
按需要传 double_dice=True 实现）。
"""

from __future__ import annotations

import random
import re
from dataclasses import dataclass, field

_EXPR_RE = re.compile(r"^\s*(\d*)d(\d+)\s*([+-]\s*\d+)?\s*$")


@dataclass
class RollResult:
    expr: str                 # 原始表达式，如 "2d6+3"
    rolls: list[int]          # 各骰面值（优势时含两列各骰）
    modifier: int = 0
    total: int = 0
    advantage: str | None = None   # None | "adv" | "dis"
    dropped: list[int] | None = None  # 优势/劣势时被丢弃的一组骰

    def to_dict(self) -> dict:
        return {
            "expr": self.expr,
            "rolls": self.rolls,
            "modifier": self.modifier,
            "total": self.total,
            "advantage": self.advantage,
            "dropped": self.dropped,
        }


@dataclass
class RollEntry:
    id: int
    turn: int
    actor: str                # 掷骰者（玩家名 / NPC 名 / "DM"）
    label: str                # 中文短标签，如 "哥布林的攻击检定"
    expr: str
    result: RollResult | None  # secret 对外为 None
    visibility: str = "public"  # public | secret
    reason: str = ""          # 触发原因（暗骰分类理由）

    def public_dict(self) -> dict:
        """玩家视图：secret 的 result 脱敏。"""
        d = {
            "id": self.id,
            "turn": self.turn,
            "actor": self.actor,
            "label": self.label,
            "expr": self.expr,
            "visibility": self.visibility,
            "result": None if self.visibility == "secret" else (
                self.result.to_dict() if self.result else None),
        }
        return d

    def full_dict(self) -> dict:
        """DM 视图：全量。"""
        d = self.public_dict()
        d["result"] = self.result.to_dict() if self.result else None
        d["reason"] = self.reason
        return d


def new_rng(seed: int | None = None) -> random.Random:
    return random.Random(seed)


def parse_dice(expr: str) -> tuple[int, int, int]:
    """解析 '2d6+3' / '1d4 + 2' / '1d20' → (数量, 面数, 修正)。"""
    m = _EXPR_RE.match(expr or "")
    if not m:
        raise ValueError(f"无法解析骰子表达式: {expr!r}")
    count = int(m.group(1)) if m.group(1) else 1
    sides = int(m.group(2))
    mod = 0
    if m.group(3):
        mod = int(str(m.group(3)).replace(" ", ""))
    return count, sides, mod


def roll(
    expr: str,
    *,
    label: str = "",
    actor: str = "",
    turn: int = 0,
    visibility: str = "public",
    reason: str = "",
    advantage: str | None = None,
    double_dice: bool = False,
    log: "RollLog | None" = None,
    rng: random.Random | None = None,
) -> RollResult:
    """掷一次骰。advantage: None|"adv"|"dis"；double_dice: 暴击伤害骰翻倍。"""
    rng = rng or random.Random()
    count, sides, modifier = parse_dice(expr)
    if advantage not in (None, "adv", "dis"):
        raise ValueError(f"advantage 只能是 None/'adv'/'dis': {advantage!r}")

    if double_dice:
        count *= 2

    dropped: list[int] | None = None
    if advantage in ("adv", "dis"):
        a = [rng.randint(1, sides) for _ in range(count)]
        b = [rng.randint(1, sides) for _ in range(count)]
        total_a = sum(a) + modifier
        total_b = sum(b) + modifier
        if advantage == "adv":
            keep, drop = (a, b) if total_a >= total_b else (b, a)
        else:
            keep, drop = (a, b) if total_a <= total_b else (b, a)
        result = RollResult(
            expr=expr, rolls=keep, modifier=modifier,
            total=sum(keep) + modifier, advantage=advantage, dropped=drop,
        )
    else:
        rolls_ = [rng.randint(1, sides) for _ in range(count)]
        result = RollResult(
            expr=expr, rolls=rolls_, modifier=modifier,
            total=sum(rolls_) + modifier, advantage=None, dropped=None,
        )

    if log is not None:
        log.record(result=result, label=label, actor=actor, turn=turn,
                   visibility=visibility, reason=reason)
    return result


def roll_d20(
    *,
    label: str,
    actor: str,
    turn: int,
    modifier: int = 0,
    visibility: str = "public",
    reason: str = "",
    advantage: str | None = None,
    log: "RollLog | None" = None,
    rng: random.Random | None = None,
) -> tuple[int, RollResult]:
    """掷攻击/豁免/检定 d20，返回 (最终值含修正, RollResult)。

    修正烘入表达式（如 "1d20+5"），日志可读：d20=[12]+5=17。
    """
    expr = f"1d20+{modifier}" if modifier else "1d20"
    result = roll(
        expr, label=label, actor=actor, turn=turn,
        visibility=visibility, reason=reason, advantage=advantage,
        log=log, rng=rng,
    )
    return result.total, result


class RollLog:
    """回合内掷骰审计日志，可持久化到 world.roll_log。"""

    MAX_ENTRIES = 500

    def __init__(self, entries: list[dict] | None = None, rng: random.Random | None = None):
        self.rng = rng or random.Random()
        self.entries: list[RollEntry] = []
        self._next_id = 1
        if entries:
            for e in entries:
                result = None
                if isinstance(e.get("result"), dict):
                    result = RollResult(**e["result"])
                self.entries.append(RollEntry(
                    id=int(e.get("id", self._next_id)),
                    turn=int(e.get("turn", 0)),
                    actor=e.get("actor", ""),
                    label=e.get("label", ""),
                    expr=e.get("expr", ""),
                    result=result,
                    visibility=e.get("visibility", "public"),
                    reason=e.get("reason", ""),
                ))
                self._next_id = max(self._next_id, int(e.get("id", 0)) + 1)

    def record(
        self,
        result: RollResult,
        *,
        label: str,
        actor: str,
        turn: int,
        visibility: str = "public",
        reason: str = "",
    ) -> RollEntry:
        entry = RollEntry(
            id=self._next_id, turn=turn, actor=actor, label=label,
            expr=result.expr, result=result, visibility=visibility, reason=reason,
        )
        self._next_id += 1
        self.entries.append(entry)
        if len(self.entries) > self.MAX_ENTRIES:
            self.entries = self.entries[-self.MAX_ENTRIES:]
        return entry

    def this_turn(self, turn: int) -> list[RollEntry]:
        return [e for e in self.entries if e.turn == turn]

    def to_state(self) -> list[dict]:
        """全量持久化（含 secret 真值，仅存于存档与 DM 视图）。"""
        return [e.full_dict() for e in self.entries]

    def public_summary(self, turn: int | None = None) -> list[dict]:
        """玩家视图（secret 脱敏）。"""
        entries = self.this_turn(turn) if turn is not None else self.entries
        return [e.public_dict() for e in entries]

    def secret_this_turn(self, turn: int) -> list[RollEntry]:
        return [e for e in self.this_turn(turn) if e.visibility == "secret"]
