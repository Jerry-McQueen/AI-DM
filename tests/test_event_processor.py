import unittest

from engine.event_processor import process_events, register_known_npcs


class EventProcessorTests(unittest.TestCase):
    def _base_state(self):
        return {
            "player": {
                "hp": {"current": 50, "max": 50},
                "mp": {"current": 20, "max": 20},
                "stats": {"strength": 10, "dexterity": 10, "wisdom": 10},
            },
            "inventory": {
                "gold": 20,
                "backpack": [],
                "equipped": {},
            },
            "world": {
                "current_location": "A",
                "visited_locations": [],
                "discovered_locations": [],
            },
            "relationships": {},
            "progress": {"turn_count": 0, "story_flags": []},
        }

    def test_dedup_same_turn_item_gain(self):
        state = self._base_state()
        events = [
            {"type": "item_gain", "target": "解毒剂", "value": 2},
            {"type": "item_gain", "target": "解毒剂", "value": 5},
        ]

        new_state = process_events(events, state)
        self.assertEqual(len(new_state["inventory"]["backpack"]), 1)
        self.assertEqual(new_state["inventory"]["backpack"][0]["quantity"], 2)

    def test_gold_per_event_and_total_cap(self):
        state = self._base_state()

        # 单次上限保护：+999 只会按 +50 处理
        state = process_events([{"type": "stat_change", "target": "gold", "value": 999}], state)
        self.assertEqual(state["inventory"]["gold"], 70)

        # 总额上限保护：重复增长不会超过 500
        for _ in range(20):
            state = process_events([{"type": "stat_change", "target": "gold", "value": 50}], state)
        self.assertEqual(state["inventory"]["gold"], 500)

    def test_unknown_npc_events_are_ignored(self):
        state = self._base_state()
        register_known_npcs({"老汤姆"})

        state = process_events([{"type": "npc_status", "target": "黑衣人甲", "value": "dead"}], state)
        self.assertNotIn("黑衣人甲", state["relationships"])

        state = process_events([{"type": "npc_status", "target": "老汤姆", "value": "dead"}], state)
        self.assertEqual(state["relationships"]["老汤姆"]["status"], "dead")


if __name__ == "__main__":
    unittest.main()
