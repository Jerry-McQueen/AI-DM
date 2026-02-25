import unittest
from unittest.mock import patch

from engine.checkpoint import maybe_trigger_checkpoint


class CheckpointTests(unittest.TestCase):
    def _base_state(self):
        return {
            "player": {},
            "inventory": {"backpack": [], "equipped": {}},
            "world": {"current_chapter": "chapter_1"},
            "relationships": {},
            "progress": {"story_flags": [], "checkpoints": {}},
        }

    def _chapter_data(self):
        return {
            "checkpoint": {
                "id": "CP1",
                "trigger": {"hard_conditions": ["'go' in story_flags"]},
                "states": {
                    "EXPLORED": "探索了区域",
                    "OTHER": "其他情况",
                },
                "other_fallback": "OTHER",
                "consequences": {
                    "EXPLORED": "获得线索，解锁chapter_2",
                    "OTHER": "暂无推进",
                },
                "next_chapter": {
                    "EXPLORED": "chapter_2",
                    "OTHER": None,
                },
            }
        }

    def test_checkpoint_not_triggered_when_hard_condition_fails(self):
        state = self._base_state()
        chapter_data = self._chapter_data()

        new_state, result = maybe_trigger_checkpoint(
            game_state=state,
            chapter_data=chapter_data,
            recent_history=[],
        )

        self.assertIsNone(result)
        self.assertEqual(new_state["progress"]["checkpoints"]["CP1"]["status"], "pending")

    def test_checkpoint_updates_state_and_chapter(self):
        state = self._base_state()
        state["progress"]["story_flags"].append("go")
        chapter_data = self._chapter_data()

        with patch("engine.checkpoint.decide_checkpoint_state") as mocked:
            mocked.return_value = ("EXPLORED", "命中探索分支", 0.92)
            new_state, result = maybe_trigger_checkpoint(
                game_state=state,
                chapter_data=chapter_data,
                recent_history=[{"player_input": "进入密道", "dm_response": "你发现入口"}],
            )

        self.assertIsNotNone(result)
        self.assertEqual(new_state["progress"]["checkpoints"]["CP1"]["status"], "completed")
        self.assertEqual(new_state["progress"]["checkpoints"]["CP1"]["result"], "EXPLORED")
        self.assertEqual(new_state["world"]["current_chapter"], "chapter_2")
        self.assertIn("checkpoint:CP1:EXPLORED", new_state["progress"]["story_flags"])

    def test_checkpoint_will_not_retrigger_after_completed(self):
        state = self._base_state()
        state["progress"]["story_flags"].append("go")
        state["progress"]["checkpoints"]["CP1"] = {
            "status": "completed",
            "result": "OTHER",
            "completed_at": "2026-01-01T00:00:00",
        }

        with patch("engine.checkpoint.decide_checkpoint_state") as mocked:
            _, result = maybe_trigger_checkpoint(
                game_state=state,
                chapter_data=self._chapter_data(),
                recent_history=[],
            )
            mocked.assert_not_called()

        self.assertIsNone(result)

    def test_checkpoint_blocked_by_soft_condition(self):
        state = self._base_state()
        state["progress"]["story_flags"].append("go")
        chapter_data = self._chapter_data()
        chapter_data["checkpoint"]["trigger"]["soft_condition"] = "玩家是否已经进入密道"

        with patch("engine.checkpoint.call_llm") as mocked_llm, patch(
            "engine.checkpoint.decide_checkpoint_state"
        ) as mocked_decide:
            mocked_llm.return_value = '{"satisfied": false}'
            _, result = maybe_trigger_checkpoint(
                game_state=state,
                chapter_data=chapter_data,
                recent_history=[{"player_input": "我在附近搜索", "dm_response": "你还未找到入口"}],
            )

            mocked_decide.assert_not_called()

        self.assertIsNone(result)

    def test_checkpoint_passes_soft_condition(self):
        state = self._base_state()
        state["progress"]["story_flags"].append("go")
        chapter_data = self._chapter_data()
        chapter_data["checkpoint"]["trigger"]["soft_condition"] = "玩家是否已经进入密道"

        with patch("engine.checkpoint.call_llm") as mocked_llm, patch(
            "engine.checkpoint.decide_checkpoint_state"
        ) as mocked_decide:
            mocked_llm.return_value = '{"satisfied": true}'
            mocked_decide.return_value = ("EXPLORED", "reason", 0.9)
            new_state, result = maybe_trigger_checkpoint(
                game_state=state,
                chapter_data=chapter_data,
                recent_history=[{"player_input": "我进入密道", "dm_response": "你看到了古老石门"}],
            )

        self.assertIsNotNone(result)
        self.assertEqual(new_state["progress"]["checkpoints"]["CP1"]["result"], "EXPLORED")


if __name__ == "__main__":
    unittest.main()
