"""升级引擎单测：XP 表/固定生命值/法术位三表/ASI/19级传奇恩惠/升级向导。"""

import unittest

from engine.dnd5e import leveling


def _state(class_name="战士", level=1, xp=0):
    return {
        "player": {
            "name": "测试者", "class": class_name, "level": level, "xp": xp,
            "hp": {"current": 12, "max": 12},
            "stats": {"strength": 15, "dexterity": 13, "constitution": 14,
                      "intelligence": 10, "wisdom": 12, "charisma": 8},
            "skills": [], "conditions": [], "class_features": [],
            "known_spells": [], "spell_slots": [0] * 9,
            "level_up_pending": {"queue": []},
        },
        "inventory": {"equipped": {}, "backpack": [], "gold": 0},
        "world": {"combat": None, "roll_log": []},
        "progress": {"turn_count": 0},
    }


class LevelingTests(unittest.TestCase):
    def test_xp_table_boundaries(self):
        self.assertEqual(leveling.level_for_xp(0), 1)
        self.assertEqual(leveling.level_for_xp(299), 1)
        self.assertEqual(leveling.level_for_xp(300), 2)
        self.assertEqual(leveling.level_for_xp(6500), 5)
        self.assertEqual(leveling.level_for_xp(355000), 20)
        self.assertEqual(leveling.level_for_xp(999999), 20)

    def test_xp_progress(self):
        p = leveling.xp_progress(150)
        self.assertEqual(p["level"], 1)
        self.assertEqual(p["next_threshold"], 300)
        self.assertEqual(p["remaining"], 150)

    def test_fixed_hp_values(self):
        # 2024 固定生命值（book-xphb §100 p.42）
        expected = {"野蛮人": 7, "战士": 6, "圣武士": 6, "游侠": 6,
                    "吟游诗人": 5, "牧师": 5, "德鲁伊": 5, "武僧": 5,
                    "游荡者": 5, "魔契师": 5, "术士": 4, "法师": 4}
        for cls, hp in expected.items():
            self.assertEqual(leveling._fixed_hp_for(cls), hp, cls)

    def test_spell_slot_tables(self):
        # 全施法者 L20 锁定
        full20 = leveling.spell_slots_for("法师", 20)
        self.assertEqual(full20, [4, 3, 3, 3, 3, 2, 2, 1, 1])
        # 2024 圣武士 L1 即获法术位（artificer 进度）
        pal1 = leveling.spell_slots_for("圣武士", 1)
        self.assertEqual(pal1, [2, 0, 0, 0, 0, 0, 0, 0, 0])
        pal5 = leveling.spell_slots_for("圣武士", 5)
        self.assertEqual(pal5, [4, 2, 0, 0, 0, 0, 0, 0, 0])
        # 战士无施法
        self.assertEqual(leveling.spell_slots_for("战士", 5), [0] * 9)
        # 契约魔法（2024 CN 译名：魔契师）
        pact = leveling.spell_slots_for("魔契师", 3)
        self.assertEqual(pact[0], 2)  # 2 个法术位
        self.assertEqual(pact[1], 0)

    def test_asi_levels(self):
        from engine.dnd5e import data_loader
        fighter = data_loader.get_class_table("战士")
        self.assertEqual(fighter["asi_levels"], [4, 6, 8, 12, 14, 16])
        wizard = data_loader.get_class_table("法师")
        self.assertEqual(wizard["asi_levels"], [4, 8, 12, 16])

    def test_epic_boon_at_19(self):
        from engine.dnd5e import data_loader
        for cls in ("战士", "法师", "牧师", "吟游诗人"):
            table = data_loader.get_class_table(cls)
            boons = [f for f in table.get("feat_progression", []) if f.get("level") == 19]
            self.assertTrue(boons, f"{cls} 缺少 19 级专长进阶")
            self.assertEqual(boons[0]["name"], "传奇恩惠", cls)

    def test_award_xp_builds_pending(self):
        state = _state("战士", level=1, xp=0)
        plan = leveling.award_xp(state, 300)  # 升到 2 级
        self.assertIsNotNone(plan)
        self.assertEqual(plan["target_level"], 2)
        self.assertEqual(state["player"]["xp"], 300)
        queue = state["player"]["level_up_pending"]["queue"]
        self.assertEqual(len(queue), 1)
        self.assertTrue(any(s["step"] == "hit_points" for s in plan["steps"]))

    def test_award_xp_no_level_no_pending(self):
        state = _state("战士", level=1, xp=0)
        plan = leveling.award_xp(state, 50)
        self.assertIsNone(plan)
        self.assertEqual(state["player"]["level_up_pending"]["queue"], [])

    def test_apply_level_up_fixed_hp(self):
        state = _state("战士", level=1, xp=300)
        leveling.award_xp(state, 0) or leveling.award_xp(state, 300)
        result = leveling.apply_level_up(state, {"hit_points": "fixed"})
        self.assertTrue(result["ok"])
        self.assertEqual(state["player"]["level"], 2)
        # 战士固定 6 + CON(+2) = 8
        self.assertEqual(result["hp_gained"], 8)
        self.assertEqual(state["player"]["hp"]["max"], 20)
        self.assertEqual(state["player"]["proficiency_bonus"], 2)
        hd = state["player"]["hit_dice"]
        self.assertEqual(hd["max"], 2)
        self.assertEqual(hd["sides"], 10)  # 战士 d10

    def test_apply_level_up_no_pending(self):
        state = _state("战士", level=1, xp=0)
        result = leveling.apply_level_up(state, {"hit_points": "fixed"})
        self.assertFalse(result["ok"])

    def test_known_spell_candidates_filtered_by_circle(self):
        from engine.dnd5e import data_loader
        wizard = data_loader.get_class_table("法师")
        max_circle = leveling._max_circle_for(wizard, 1)
        self.assertEqual(max_circle, 1)
        candidates = leveling._known_spell_candidates("法师", max_circle)
        levels = {c["level"] for c in candidates}
        self.assertTrue(levels <= {0, 1})
        self.assertTrue(len(candidates) > 10)


if __name__ == "__main__":
    unittest.main()
