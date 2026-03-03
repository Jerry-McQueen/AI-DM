import unittest
from unittest.mock import patch

from engine.turtle_soup_agent import judge_question


class TurtleSoupAgentTests(unittest.TestCase):
    def _minimal_chapter(self):
        return {
            "chapter": {
                "id": "day_1",
                "soup_text": "测试汤面",
                "answer_rules": {"can_answer": [], "cannot_answer": []},
                "gates": [
                    {
                        "id": "G1",
                        "required": True,
                        "semantic_target": "测试目标",
                        "expected_answer_code": "YES",
                    }
                ],
            }
        }

    @patch("engine.turtle_soup_agent.call_llm")
    def test_judge_returns_yes(self, mocked_call):
        mocked_call.return_value = (
            '{"answer_code":"YES","answer_text":"是","narration":"墙后传来轻响。",'
            '"matched_rule_id":"r1","gate_triggered":null}'
        )
        result = judge_question(
            player_question="这是关键线索吗？",
            chapter_data=self._minimal_chapter(),
            qa_history=[],
        )
        self.assertEqual(result["answer_code"], "YES")

    @patch("engine.turtle_soup_agent.call_llm")
    def test_judge_returns_no(self, mocked_call):
        mocked_call.return_value = (
            '{"answer_code":"NO","answer_text":"不是","narration":"铃声沉默。",'
            '"matched_rule_id":"r2","gate_triggered":null}'
        )
        result = judge_question(
            player_question="这是真相吗？",
            chapter_data=self._minimal_chapter(),
            qa_history=[],
        )
        self.assertEqual(result["answer_code"], "NO")

    @patch("engine.turtle_soup_agent.call_llm")
    def test_judge_returns_block(self, mocked_call):
        mocked_call.return_value = (
            '{"answer_code":"BLOCK","answer_text":"现在不能说","narration":"纸页发黑。",'
            '"matched_rule_id":"r3","gate_triggered":null}'
        )
        result = judge_question(
            player_question="谁是凶手？",
            chapter_data=self._minimal_chapter(),
            qa_history=[],
        )
        self.assertEqual(result["answer_code"], "BLOCK")

    @patch("engine.turtle_soup_agent.call_llm")
    def test_judge_falls_back_on_invalid_code(self, mocked_call):
        mocked_call.return_value = (
            '{"answer_code":"MAYBE","answer_text":"是","narration":"墨迹晕开。",'
            '"matched_rule_id":null,"gate_triggered":null}'
        )
        result = judge_question(
            player_question="你能确认吗？",
            chapter_data=self._minimal_chapter(),
            qa_history=[],
        )
        self.assertEqual(result["answer_code"], "YES")

    @patch("engine.turtle_soup_agent.call_llm")
    def test_judge_fallback_on_exception(self, mocked_call):
        mocked_call.side_effect = Exception("llm error")
        result = judge_question(
            player_question="现在能说吗？",
            chapter_data=self._minimal_chapter(),
            qa_history=[],
        )
        self.assertEqual(result["answer_code"], "BLOCK")
        self.assertTrue(result["narration"])
        self.assertIsNone(result["matched_rule_id"])

    @patch("engine.turtle_soup_agent.call_llm")
    def test_judge_gate_triggered(self, mocked_call):
        mocked_call.return_value = (
            '{"answer_code":"YES","answer_text":"是","narration":"纸页翻动。",'
            '"matched_rule_id":"r1","gate_triggered":"G1"}'
        )
        result = judge_question(
            player_question="这就是测试目标吗？",
            chapter_data=self._minimal_chapter(),
            qa_history=[],
        )
        self.assertEqual(result["gate_triggered"], "G1")


if __name__ == "__main__":
    unittest.main()
