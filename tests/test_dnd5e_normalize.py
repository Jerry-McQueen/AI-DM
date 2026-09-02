"""normalize 单测：旧档迁移/3属性补全/装备栏迁移/幂等/海龟汤零影响。"""

import copy
import unittest

from engine.dnd5e import normalize


class NormalizeTests(unittest.TestCase):
    def test_old_3_stat_format_completed(self):
        state = {
            "player": {"name": "旧角色", "class": "战士", "level": 1,
                       "hp": {"current": 50, "max": 50},
                       "stats": {"strength": 14, "dexterity": 12, "wisdom": 10},
                       "skills": ["剑术"]},
            "inventory": {"equipped": {"weapon": {"name": "铁剑"},
                                       "armor": {"name": "皮甲"},
                                       "accessory": None},
                          "backpack": [], "gold": 20},
            "world": {"current_location": "废墟"},
            "progress": {},
        }
        out = normalize.normalize_game_state(state)
        p = out["player"]
        # 六维补全
        self.assertEqual(p["stats"]["constitution"], 10)
        self.assertEqual(p["stats"]["intelligence"], 10)
        self.assertEqual(p["stats"]["charisma"], 10)
        # 新字段
        self.assertEqual(p["xp"], 0)
        self.assertEqual(p["proficiency_bonus"], 2)
        self.assertIn("hit_dice", p)
        self.assertEqual(p["level_up_pending"], {"queue": []})
        # 装备栏迁移：旧 weapon → main_hand
        eq = out["inventory"]["equipped"]
        self.assertIn("main_hand", eq)
        self.assertEqual(eq["main_hand"]["name"], "铁剑")
        self.assertEqual(eq["armor"]["name"], "皮甲")

    def test_idempotent(self):
        state = {
            "player": {"name": "x", "class": "战士", "level": 2, "xp": 500,
                       "hp": {"current": 10, "max": 18}, "ac": 14,
                       "stats": {"strength": 15, "dexterity": 13, "constitution": 14,
                                 "intelligence": 10, "wisdom": 12, "charisma": 8}},
            "inventory": {"equipped": {"main_hand": None, "off_hand": None,
                                       "armor": None, "attuned": [], "worn": {}},
                          "backpack": [], "gold": 0},
            "world": {}, "progress": {},
        }
        once = normalize.normalize_game_state(copy.deepcopy(state))
        twice = normalize.normalize_game_state(copy.deepcopy(once))
        self.assertEqual(once, twice)
        self.assertEqual(twice["format_version"], 2)

    def test_lateral_thinking_state_unaffected(self):
        """海龟汤档：无 D&D 角色 → has_dnd_player False，字段补全纯防御。"""
        state = {
            "player": {"name": "海龟汤玩家", "hp": {"current": 1, "max": 1},
                       "stats": {"strength": 0, "dexterity": 0, "wisdom": 0}},
            "inventory": {"backpack": [], "gold": 0},
            "world": {"current_location": "海龟汤"},
            "progress": {"access_level": 3, "qa_log": [{"question": "q", "answer": "a"}]},
        }
        out = normalize.normalize_game_state(state)
        self.assertFalse(normalize.has_dnd_player(out))
        # 海龟汤专属字段不被破坏
        self.assertEqual(out["progress"]["access_level"], 3)
        self.assertEqual(len(out["progress"]["qa_log"]), 1)
        # 防御性补全存在但不影响判定
        self.assertEqual(out["player"]["xp"], 0)
        self.assertIsNone(out["world"]["combat"])

    def test_sanitize_state_hides_secret_results(self):
        state = {
            "player": {}, "inventory": {}, "world": {
                "roll_log": [
                    {"id": 1, "turn": 1, "actor": "DM", "label": "暗骰",
                     "expr": "1d20", "visibility": "secret",
                     "result": {"expr": "1d20", "rolls": [14], "modifier": 0,
                                "total": 14, "advantage": None, "dropped": None}},
                ],
            },
            "progress": {},
        }
        out = normalize.sanitize_state_for_player(state)
        self.assertIsNone(out["world"]["roll_log"][0]["result"])
        # 原状态未被修改
        self.assertIsNotNone(state["world"]["roll_log"][0]["result"])

    def test_equipped_weapon_helper(self):
        inv = {"equipped": {"main_hand": {"name": "长剑"}}}
        self.assertEqual(normalize.equipped_weapon(inv)["name"], "长剑")
        inv_old = {"equipped": {"weapon": {"name": "铁剑"}}}
        self.assertEqual(normalize.equipped_weapon(inv_old)["name"], "铁剑")


if __name__ == "__main__":
    unittest.main()
