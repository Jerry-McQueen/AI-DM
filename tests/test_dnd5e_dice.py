"""骰子引擎单测：确定性/表达式解析/优势劣势/暗骰脱敏。"""

import unittest

from engine.dnd5e.dice import (
    RollLog,
    new_rng,
    parse_dice,
    roll,
    roll_d20,
)


class DiceTests(unittest.TestCase):
    def test_same_seed_same_sequence(self):
        r1, r2 = new_rng(42), new_rng(42)
        seq1 = [roll("1d20", rng=r1).total for _ in range(10)]
        seq2 = [roll("1d20", rng=r2).total for _ in range(10)]
        self.assertEqual(seq1, seq2)

    def test_parse_dice(self):
        self.assertEqual(parse_dice("2d6+3"), (2, 6, 3))
        self.assertEqual(parse_dice("1d4 + 2"), (1, 4, 2))  # 空格容错
        self.assertEqual(parse_dice("1d20"), (1, 20, 0))
        self.assertEqual(parse_dice("3d8-1"), (3, 8, -1))
        with self.assertRaises(ValueError):
            parse_dice("abc")

    def test_advantage_takes_higher(self):
        rng = new_rng(7)
        r = roll("1d20", advantage="adv", rng=rng)
        self.assertIsNotNone(r.dropped)
        self.assertGreaterEqual(r.total, sum(r.dropped) + r.modifier)

    def test_disadvantage_takes_lower(self):
        rng = new_rng(7)
        r = roll("1d20", advantage="dis", rng=rng)
        self.assertLessEqual(r.total, sum(r.dropped) + r.modifier)

    def test_double_dice(self):
        rng = new_rng(1)
        r = roll("1d6+2", double_dice=True, rng=rng)
        self.assertEqual(len(r.rolls), 2)  # 暴击：骰子翻倍

    def test_roll_log_secret_redaction(self):
        log = RollLog(rng=new_rng(1))
        roll("1d20", label="公开检定", actor="玩家", turn=1, log=log, rng=log.rng)
        roll("1d20", label="暗骰检定", actor="DM", turn=1, visibility="secret",
             reason="NPC 豁免", log=log, rng=log.rng)
        self.assertEqual(len(log.entries), 2)
        public = log.public_summary()
        self.assertIsNotNone(public[0]["result"])
        self.assertIsNone(public[1]["result"])  # secret 脱敏
        full = log.to_state()
        self.assertIsNotNone(full[1]["result"])  # 全量保留真值
        secrets = log.secret_this_turn(1)
        self.assertEqual(len(secrets), 1)
        self.assertEqual(secrets[0].label, "暗骰检定")

    def test_roll_d20_with_modifier(self):
        log = RollLog(rng=new_rng(5))
        total, result = roll_d20(label="攻击", actor="玩家", turn=1,
                                 modifier=5, log=log, rng=log.rng)
        # 修正烘入表达式：日志可读 "1d20+5"
        self.assertEqual(result.expr, "1d20+5")
        self.assertEqual(total, result.total)
        self.assertEqual(result.total, sum(result.rolls) + 5)

    def test_log_caps_at_500(self):
        log = RollLog(rng=new_rng(1))
        for i in range(600):
            log.record(roll("1d6", rng=log.rng), label="x", actor="a", turn=1)
        self.assertEqual(len(log.entries), 500)


if __name__ == "__main__":
    unittest.main()
