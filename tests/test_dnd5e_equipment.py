"""装备引擎单测：2024 护甲 AC/护甲受训/双手与双持/同调上限/负重/药水。"""

import unittest

from engine.dnd5e import equipment, normalize
from engine.dnd5e.dice import RollLog, new_rng


def _state(strength=15, dexterity=13):
    state = {
        "player": {
            "name": "测试者", "class": "战士", "level": 1,
            "hp": {"current": 12, "max": 12},
            "stats": {"strength": strength, "dexterity": dexterity,
                      "constitution": 14, "intelligence": 10,
                      "wisdom": 12, "charisma": 8},
            "armor_training": ["light", "medium", "heavy", "shield"],
            "weapon_masteries": ["削弱"],
            "ac": 10,
        },
        "inventory": {"equipped": {"main_hand": None, "off_hand": None,
                                   "armor": None, "attuned": [], "worn": {}},
                      "backpack": [], "gold": 0},
        "world": {"combat": None, "roll_log": []},
        "progress": {"turn_count": 0},
    }
    return normalize.normalize_game_state(state)


class EquipmentTests(unittest.TestCase):
    def test_ac_unarmored(self):
        state = _state(dexterity=14)
        self.assertEqual(equipment.compute_ac(state), 12)  # 10 + DEX(+2)

    def test_ac_leather_2024(self):
        state = _state(dexterity=16)
        r = equipment.equip_item(state, "皮甲")  # LA 11 + DEX
        self.assertTrue(r["ok"])
        self.assertEqual(state["player"]["ac"], 11 + 3)

    def test_ac_chain_shirt_2024_max_dex_2(self):
        state = _state(dexterity=18)  # +4，但中甲上限 +2
        r = equipment.equip_item(state, "链甲衫")  # MA 13
        self.assertTrue(r["ok"])
        self.assertEqual(state["player"]["ac"], 13 + 2)

    def test_ac_chain_mail_fixed_16(self):
        state = _state(dexterity=20)
        r = equipment.equip_item(state, "链甲")  # HA 16 固定，无敏捷
        self.assertTrue(r["ok"])
        self.assertEqual(state["player"]["ac"], 16)

    def test_ac_plate_shield_20(self):
        state = _state()
        self.assertTrue(equipment.equip_item(state, "板甲")["ok"])   # 18
        self.assertTrue(equipment.equip_item(state, "盾牌")["ok"])   # +2
        self.assertEqual(state["player"]["ac"], 20)

    def test_armor_training_required(self):
        state = _state()
        state["player"]["armor_training"] = []  # 法师无护甲受训
        r = equipment.equip_item(state, "链甲")
        self.assertFalse(r["ok"])
        self.assertIn("受训", r["reason"])

    def test_two_handed_needs_both_hands(self):
        state = _state()
        self.assertTrue(equipment.equip_item(state, "长剑")["ok"])
        self.assertTrue(equipment.equip_item(state, "盾牌")["ok"])  # 长剑单手+盾 OK
        state2 = _state()
        self.assertTrue(equipment.equip_item(state2, "巨剑")["ok"])  # 双手
        r = equipment.equip_item(state2, "盾牌")
        self.assertFalse(r["ok"])  # 双手武器占满两手

    def test_dual_wield_requires_light(self):
        state = _state()
        self.assertTrue(equipment.equip_item(state, "长剑")["ok"])
        r = equipment.equip_item(state, "手斧")  # 主手长剑非轻型
        self.assertFalse(r["ok"])

    def test_attunement_max_3(self):
        state = _state()
        fake_item = {"name": "护符", "kind": "attunable", "category": ""}
        equipped = equipment.equipped_of(state)
        for i in range(3):
            ok, _ = equipment.validate_equip(state, fake_item, "attuned")
            self.assertTrue(ok)
            equipped["attuned"].append(fake_item)
        ok, reason = equipment.validate_equip(state, fake_item, "attuned")
        self.assertFalse(ok)  # 第 4 件超上限
        self.assertIn("3", reason)

    def test_carrying_capacity_str_times_15(self):
        state = _state(strength=15)
        self.assertEqual(equipment.carrying_capacity(state), 225)

    def test_unequip(self):
        state = _state()
        equipment.equip_item(state, "长剑")
        r = equipment.unequip_item(state, "长剑")
        self.assertTrue(r["ok"])
        self.assertEqual(r["slot"], "main_hand")

    def test_use_healing_potion_2d4_plus_2(self):
        state = _state()
        state["player"]["hp"]["current"] = 5
        state["player"]["hp"]["max"] = 20
        state["inventory"]["backpack"] = [
            {"name": "治疗药水", "quantity": 2, "effect": "", "tags": [], "weight": 1},
        ]
        log = RollLog(rng=new_rng(4))
        out = equipment.use_item(state, "治疗药水", rng=log.rng, log=log)
        self.assertTrue(out["ok"])
        self.assertTrue(out["consumed"])
        self.assertGreaterEqual(out["healing"], 4)   # 2d4+2 最低 4
        self.assertLessEqual(out["healing"], 10)
        self.assertEqual(state["player"]["hp"]["current"], min(20, 5 + out["healing"]))
        # 数量 2 → 1
        self.assertEqual(state["inventory"]["backpack"][0]["quantity"], 1)

    def test_use_item_not_in_backpack(self):
        state = _state()
        out = equipment.use_item(state, "不存在的药水")
        self.assertFalse(out["ok"])


if __name__ == "__main__":
    unittest.main()
