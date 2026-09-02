"""战斗引擎单测：命中边界/暴击/必失/死亡豁免/突袭先攻劣势/力竭/XP 结算。"""

import random
import unittest

from engine.dnd5e import combat, data_loader, normalize
from engine.dnd5e.dice import RollLog, new_rng


def _state():
    state = {
        "player": {
            "name": "测试者", "class": "战士", "level": 1, "xp": 0,
            "hp": {"current": 12, "max": 12}, "ac": 16,
            "stats": {"strength": 15, "dexterity": 13, "constitution": 14,
                      "intelligence": 10, "wisdom": 12, "charisma": 8},
            "skills": [], "conditions": [], "class_features": [],
            "known_spells": [], "spell_slots": [0] * 9,
            "armor_training": ["light", "medium", "heavy", "shield"],
            "weapon_masteries": ["削弱"],
            "level_up_pending": {"queue": []},
        },
        "inventory": {"equipped": {"main_hand": None, "off_hand": None,
                                   "armor": None, "attuned": [], "worn": {}},
                      "backpack": [], "gold": 0},
        "world": {"combat": None, "roll_log": []},
        "progress": {"turn_count": 0},
    }
    return normalize.normalize_game_state(state)


def _goblin():
    return [m for m in data_loader.load_5e_data()["monsters"] if m["name"] == "地精武者"][0]


class CombatTests(unittest.TestCase):
    def test_start_combat_initiative_order(self):
        state = _state()
        combat_state = combat.start_combat(state, [_goblin()], rng=new_rng(1))
        self.assertTrue(combat_state["active"])
        self.assertEqual(combat_state["round"], 1)
        self.assertEqual(len(combat_state["participants"]), 2)
        order = combat_state["order"]
        inits = {p["name"]: p["initiative"] for p in combat_state["participants"]}
        self.assertGreaterEqual(inits[order[0]], inits[order[1]])

    def test_surprise_initiative_disadvantage_2024(self):
        state = _state()
        combat.start_combat(state, [_goblin()], surprise_player=True, rng=new_rng(1))
        # 2024 突袭：玩家先攻劣势 → 掷骰记录 advantage == "dis"
        log = state["world"]["roll_log"]
        player_init_rolls = [e for e in log if e["label"].endswith("先攻检定（突袭劣势）")]
        self.assertTrue(player_init_rolls)
        for e in player_init_rolls:
            self.assertEqual(e["result"]["advantage"], "dis")

    def _fresh_attacker_defender(self):
        attacker = {"name": "玩家", "side": "player", "hp": 12, "max_hp": 12,
                    "ac": 16, "stats": {"str": 15, "dex": 13}, "conditions": []}
        defender = {"name": "地精", "side": "enemy", "hp": 10, "max_hp": 10,
                    "ac": 15, "stats": {"str": 8, "dex": 14}, "conditions": []}
        return attacker, defender

    def _find_roll(self, state, attacker, defender, to_hit, damage_expr,
                   want, max_seeds=200):
        """扫描种子，找到满足 want('nat20'|'nat1') 的一次结算结果。"""
        for seed in range(max_seeds):
            a, d = self._fresh_attacker_defender()
            a.update({k: v for k, v in attacker.items() if k not in ("hp", "conditions")})
            d.update({k: v for k, v in defender.items() if k not in ("hp", "conditions")})
            log = RollLog(rng=new_rng(seed))
            res = combat.attack_resolution(
                state, a, d, to_hit=to_hit, damage_expr=damage_expr,
                log=log, rng=log.rng)
            if want == "nat20" and res["crit"]:
                return res, d
            if want == "nat1" and res["nat1"]:
                return res, d
        self.fail(f"未找到 {want}（扫描 {max_seeds} 个种子）")

    def test_nat20_crit_doubles_dice(self):
        state = _state()
        attacker, defender = self._fresh_attacker_defender()
        res, d = self._find_roll(state, attacker, defender, to_hit=5,
                                 damage_expr="1d8+3", want="nat20")
        self.assertTrue(res["hit"])
        self.assertEqual(len(res["damage"]["rolls"]), 2)  # 暴击：伤害骰翻倍
        self.assertEqual(d["hp"], max(0, 10 - res["damage"]["total"]))

    def test_nat1_auto_miss(self):
        state = _state()
        attacker, defender = self._fresh_attacker_defender()
        defender["ac"] = 5  # 极低 AC：唯一失手方式是自然 1
        res, d = self._find_roll(state, attacker, defender, to_hit=20,
                                 damage_expr="1d8+3", want="nat1")
        self.assertFalse(res["hit"])
        self.assertIsNone(res["damage"])
        self.assertEqual(d["hp"], 10)

    def test_death_save_nat1_two_failures(self):
        state = _state()
        combat.start_combat(state, [_goblin()], rng=new_rng(2))
        pc = combat.player_combatant(state)
        pc["hp"] = 0
        pc["death_saves"] = {"successes": 0, "failures": 0}
        for seed in range(200):
            log = RollLog(entries=state["world"]["roll_log"], rng=new_rng(seed))
            pc["death_saves"] = {"successes": 0, "failures": 0}
            out = combat.roll_death_save(state, log=log, rng=log.rng)
            if out.get("natural") == 1:
                self.assertGreaterEqual(pc["death_saves"]["failures"], 2)
                return
        self.fail("未掷出自然 1")

    def test_death_save_nat20_revives(self):
        state = _state()
        combat.start_combat(state, [_goblin()], rng=new_rng(2))
        pc = combat.player_combatant(state)
        pc["hp"] = 0
        state["player"]["hp"]["current"] = 0
        state["player"]["conditions"] = ["昏迷"]
        for seed in range(200):
            log = RollLog(entries=state["world"]["roll_log"], rng=new_rng(seed))
            pc["hp"] = 0
            state["player"]["hp"]["current"] = 0
            state["player"]["conditions"] = ["昏迷"]
            out = combat.roll_death_save(state, log=log, rng=log.rng)
            if out.get("status") == "revived":
                self.assertEqual(pc["hp"], 1)
                self.assertEqual(state["player"]["hp"]["current"], 1)
                self.assertNotIn("昏迷", state["player"]["conditions"])
                return
        self.fail("未掷出自然 20")

    def test_exhaustion_level6_death(self):
        state = _state()
        out = combat.set_exhaustion(state, 6)
        self.assertTrue(out["dead"])
        self.assertEqual(state["player"]["hp"]["current"], 0)
        self.assertEqual(state["player"]["exhaustion"], 6)

    def test_end_combat_awards_xp(self):
        state = _state()
        goblin = _goblin()
        combat.start_combat(state, [goblin], rng=new_rng(1))
        end = combat.end_combat(state)
        self.assertEqual(end["xp"], goblin["xp"])  # 单玩家全额
        self.assertGreater(end["xp"], 0)
        self.assertFalse(state["world"]["combat"]["active"])

    def test_apply_damage_to_player_unconscious(self):
        state = _state()
        combat.start_combat(state, [_goblin()], rng=new_rng(1))
        out = combat.apply_damage_to_player(state, 999)
        self.assertTrue(out["unconscious"])
        self.assertEqual(state["player"]["hp"]["current"], 0)
        self.assertIn("昏迷", state["player"]["conditions"])

    def test_player_stats_short_keys_and_backfill(self):
        """玩家参战条目 stats 必须为短键（str/dex/...），旧档全名键自动转换。"""
        state = _state()
        combat.start_combat(state, [_goblin()], rng=new_rng(1))
        pc = combat.player_combatant(state)
        self.assertIn("str", pc["stats"])
        self.assertEqual(pc["stats"]["str"], 15)
        # 模拟旧档：全名键 → 读取时转换
        pc["stats"] = {"strength": 15, "dexterity": 13}
        pc2 = combat.player_combatant(state)
        self.assertIn("str", pc2["stats"])
        self.assertEqual(pc2["stats"]["str"], 15)

    def test_heavy_weapon_no_disadvantage_with_str_16(self):
        """重武器力量门槛：力量 16 不应劣势（回归测试）。"""
        state = _state()
        combat.start_combat(state, [_goblin()], rng=new_rng(1))
        pc = combat.player_combatant(state)
        weapon = {"name": "巨剑", "kind": "melee", "properties": ["重型", "双手"]}
        self.assertIsNone(combat._attack_advantage(pc, {"name": "x", "conditions": []}, weapon))
        # 力量 12 → 劣势
        pc["stats"]["str"] = 12
        self.assertEqual(combat._attack_advantage(pc, {"name": "x", "conditions": []}, weapon), "dis")

    def test_rng_continues_across_turns(self):
        """跨回合 RNG 延续：rng_state 持久化后序列继续而非重放（回归测试）。"""
        import engine.dnd5e.dice as dice
        state = _state()
        combat.start_combat(state, [_goblin()], rng=new_rng(1))
        log1 = combat._log(state)
        v1 = dice.roll("1d20", rng=log1.rng).total
        combat._sync_log(state, log1)  # 持久化 rng_state
        self.assertIn("rng_state", state["world"]["combat"])
        log2 = combat._log(state)
        # 确定性：延续的序列 10 次内不会重放刚掷过的值
        seq = [dice.roll("1d20", rng=log2.rng).total for _ in range(10)]
        self.assertNotIn(v1, seq)


if __name__ == "__main__":
    unittest.main()
