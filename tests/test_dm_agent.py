import unittest
from unittest.mock import patch

from engine.dm_agent import _build_context, generate


class DMAgentTests(unittest.TestCase):
    def _minimal_state(self):
        return {
            "player": {
                "name": "测试者",
                "race": "人类",
                "class": "战士",
                "level": 1,
                "hp": {"current": 50, "max": 50},
                "mp": {"current": 20, "max": 20},
                "stats": {"strength": 10, "dexterity": 10, "wisdom": 10},
                "skills": ["剑术"],
            },
            "inventory": {
                "equipped": {"weapon": {"name": "铁剑"}, "armor": None},
                "backpack": [],
                "gold": 10,
            },
            "world": {
                "current_location": "测试区",
                "current_chapter": "ch_1",
                "time_of_day": "白天",
                "visited_locations": [],
                "discovered_locations": ["测试区"],
                "active_effects": [],
            },
            "relationships": {},
            "progress": {
                "checkpoints": {},
                "active_quests": [],
                "story_flags": [],
                "turn_count": 0,
            },
        }

    def _minimal_chapter(self):
        return {
            "chapter": {
                "name": "测试章节",
                "setting": "空旷原野",
                "atmosphere": "宁静",
                "time_of_day": "白天",
                "dm_notes": "自由发挥",
                "guardrails": [],
                "npc_pool": [],
            }
        }

    def test_build_context_uses_world_setting(self):
        context = _build_context(
            self._minimal_state(),
            self._minimal_chapter(),
            {},
            [],
            world_setting="科幻废土",
            technology_level="高科技+异能",
        )
        self.assertIn("科幻废土", context)
        self.assertIn("高科技+异能", context)
        self.assertNotIn("中世纪奇幻", context)
        self.assertNotIn("冷兵器+魔法", context)

    def test_build_context_default_world_setting(self):
        context = _build_context(
            self._minimal_state(),
            self._minimal_chapter(),
            {},
            [],
        )
        self.assertIn("奇幻世界", context)
        self.assertIn("未知", context)

    @patch("engine.dm_agent.call_llm")
    def test_generate_parses_valid_json(self, mocked_call):
        mocked_call.return_value = (
            '{"narrative":"你挥剑前进。","events":[{"type":"item_gain","target":"钥匙","value":1}]}'
        )

        narrative, events = generate(
            player_input="我向前探索",
            game_state=self._minimal_state(),
            chapter_data=self._minimal_chapter(),
            all_npcs={},
            conversation_history=[],
        )

        self.assertEqual(narrative, "你挥剑前进。")
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["type"], "item_gain")

    @patch("engine.dm_agent.call_llm")
    def test_generate_retries_on_bad_json(self, mocked_call):
        mocked_call.side_effect = [
            "not json",
            '{"narrative":"重试成功。","events":[]}',
        ]

        narrative, events = generate(
            player_input="继续",
            game_state=self._minimal_state(),
            chapter_data=self._minimal_chapter(),
            all_npcs={},
            conversation_history=[],
            max_retries=3,
        )

        self.assertEqual(narrative, "重试成功。")
        self.assertEqual(events, [])
        self.assertEqual(mocked_call.call_count, 2)

    @patch("engine.dm_agent.call_llm")
    def test_generate_returns_raw_after_max_retries(self, mocked_call):
        mocked_call.return_value = "still not json"

        narrative, events = generate(
            player_input="继续",
            game_state=self._minimal_state(),
            chapter_data=self._minimal_chapter(),
            all_npcs={},
            conversation_history=[],
            max_retries=2,
        )

        self.assertEqual(narrative, "still not json")
        self.assertEqual(events, [])
        self.assertEqual(mocked_call.call_count, 2)

    @patch("engine.dm_agent.call_llm")
    def test_generate_filters_invalid_events(self, mocked_call):
        mocked_call.return_value = (
            '{"narrative":"发生了一些事。","events":['
            '{"type":"item_gain","target":"火把","value":1},'
            '{"type":"item_gain","value":1},'
            '{"target":"火把","value":1},'
            '"bad event"'
            "]} "
        )

        _, events = generate(
            player_input="捡起东西",
            game_state=self._minimal_state(),
            chapter_data=self._minimal_chapter(),
            all_npcs={},
            conversation_history=[],
        )

        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["target"], "火把")


if __name__ == "__main__":
    unittest.main()
