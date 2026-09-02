"""公共数值辅助（避免 combat/leveling/equipment 循环导入）。"""

from __future__ import annotations


def modifier(score: int) -> int:
    """属性修正 = (属性值 - 10) // 2（向下取整）。"""
    return (int(score) - 10) // 2


def proficiency_bonus(level: int) -> int:
    """熟练加值：L1-4 +2，L5-8 +3，L9-12 +4，L13-16 +5，L17-20 +6。"""
    return 2 + (int(level) - 1) // 4


ALL_STATS = ("strength", "dexterity", "constitution", "intelligence", "wisdom", "charisma")
