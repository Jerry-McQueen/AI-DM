"""D1 测试：海龟汤共享核心 process_question_core（CLI/API 共用逻辑）。"""

import unittest
from unittest.mock import patch

from engine.turtle_soup_core import ensure_lateral_progress, process_question_core


def _chapter(gates=None, hint_system=None):
    return {"chapter": {
        "id": "day_1",
        "gates": gates or [],
        "hint_system": hint_system or {},
    }}


class FakeMemory:
    def __init__(self):
        self.turns = []

    def add_turn(self, player_input, dm_response):
        self.turns.append((player_input, dm_response))


class ProcessQuestionCoreTests(unittest.TestCase):
    @patch("engine.turtle_soup_core.judge_question")
    def test_updates_progress_and_memory(self, mock_judge):
        mock_judge.return_value = {
            "answer_code": "NO", "answer_text": "不是", "narration": "",
            "matched_rule_id": None, "gate_triggered": None,
        }
        progress = {}
        ensure_lateral_progress(progress)
        mem = FakeMemory()

        core = process_question_core("这是真的吗？", _chapter(), progress, "真相", mem)

        self.assertEqual(core["answer_code"], "NO")
        self.assertEqual(progress["turn_count"], 1)
        self.assertEqual(len(progress["qa_log"]), 1)
        self.assertEqual(progress["chapter_question_count"]["day_1"], 1)
        self.assertEqual(progress["chapter_miss_streak"]["day_1"], 1)  # 未解锁 → 失配+1
        self.assertEqual(len(mem.turns), 1)

    @patch("engine.turtle_soup_core.judge_question")
    def test_gate_newly_unlocked(self, mock_judge):
        mock_judge.return_value = {
            "answer_code": "YES", "answer_text": "是", "narration": "",
            "matched_rule_id": None, "gate_triggered": "g1",
        }
        chapter = _chapter(gates=[{"id": "g1", "required": True, "expected_answer_code": "YES"}])
        progress = {}
        ensure_lateral_progress(progress)

        core = process_question_core("答案是吗？", chapter, progress, "真相", FakeMemory())

        self.assertTrue(core["newly_unlocked"])
        self.assertTrue(core["gate_triggered"] == "g1")
        self.assertTrue(core["chapter_clearable"])
        self.assertTrue(progress["gates_unlocked"]["day_1"]["g1"])
        self.assertEqual(progress["chapter_miss_streak"]["day_1"], 0)

    @patch("engine.turtle_soup_core.judge_question")
    def test_gate_already_unlocked_not_newly(self, mock_judge):
        mock_judge.return_value = {
            "answer_code": "YES", "answer_text": "是", "narration": "",
            "matched_rule_id": None, "gate_triggered": "g1",
        }
        chapter = _chapter(gates=[{"id": "g1", "required": True, "expected_answer_code": "YES"}])
        progress = {}
        ensure_lateral_progress(progress)

        process_question_core("答案是吗？", chapter, progress, "真相", FakeMemory())
        core2 = process_question_core("还是吗？", chapter, progress, "真相", FakeMemory())

        self.assertTrue(core2["unlocked_gate_this_turn"])
        self.assertFalse(core2["newly_unlocked"])  # 已解锁 → 非新解锁

    @patch("engine.turtle_soup_core.judge_question")
    def test_soft_refusal_hint(self, mock_judge):
        mock_judge.return_value = {
            "answer_code": "BLOCK", "answer_text": "现在不能说", "narration": "",
            "matched_rule_id": None, "gate_triggered": None,
        }
        chapter = _chapter(hint_system={"soft_refusal": ["你再好好想想"]})
        progress = {}
        ensure_lateral_progress(progress)

        core = process_question_core("秘密是什么？", chapter, progress, "真相", FakeMemory())

        self.assertIn("你再好好想想", core["hint"])

    @patch("engine.turtle_soup_core.judge_question")
    def test_adaptive_hint_after_misses(self, mock_judge):
        mock_judge.return_value = {
            "answer_code": "NO", "answer_text": "不是", "narration": "",
            "matched_rule_id": None, "gate_triggered": None,
        }
        chapter = _chapter(
            gates=[{"id": "g1", "required": True, "expected_answer_code": "YES"}],
            hint_system={"echo_hints": ["线索回音A"]},
        )
        progress = {}
        ensure_lateral_progress(progress)

        process_question_core("A？", chapter, progress, "真相", FakeMemory())
        core2 = process_question_core("B？", chapter, progress, "真相", FakeMemory())
        core3 = process_question_core("C？", chapter, progress, "真相", FakeMemory())

        # 连续 2 次失配 → 触发回音；连续 3 次 → 走强提示/默认分支
        self.assertIn("线索回音A", core2["hint"])
        self.assertIsNotNone(core3["hint"])


if __name__ == "__main__":
    unittest.main()
