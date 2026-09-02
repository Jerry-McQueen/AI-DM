"""集成单测：CombatAgent / resolver / 怪物卡 / 施法 / 数据完整性 / 事件过滤。"""

import copy
import unittest
from unittest.mock import patch

from engine.dnd5e import combat, data_loader, equipment, normalize, resolver, spells
from engine.dnd5e.intent import infer_intent
from engine.agents.combat import CombatAgent
from engine.agents.orchestrator import Orchestrator
from engine.event_processor import filter_narrative_hp_events, process_events


def _rpg_state():
    state = {
        "player": {
            "name": "测试者", "class": "战士", "level": 1, "xp": 0,
            "hp": {"current": 12, "max": 12}, "ac": 16,
            "stats": {"strength": 15, "dexterity": 13, "constitution": 14,
                      "intelligence": 10, "wisdom": 12, "charisma": 8},
            "skills": ["威吓"], "conditions": [], "class_features": [],
            "known_spells": [], "spell_slots": [0] * 9,
            "armor_training": ["light", "medium", "heavy", "shield"],
            "weapon_masteries": ["削弱"],
            "level_up_pending": {"queue": []},
        },
        "inventory": {"equipped": {"main_hand": None, "off_hand": None,
                                   "armor": None, "attuned": [], "worn": {}},
                      "backpack": [{"name": "治疗药水", "quantity": 1,
                                    "effect": "", "tags": [], "weight": 1}],
                      "gold": 0},
        "world": {"combat": None, "roll_log": []},
        "progress": {"turn_count": 5},
        "relationships": {},
    }
    return normalize.normalize_game_state(state)


def _rpg_state_with_weapon():
    state = _rpg_state()
    equipment.equip_item(state, "长剑")
    return state


class ResolverTests(unittest.TestCase):
    def test_attack_intent_resolves_and_writes_state(self):
        state = _rpg_state_with_weapon()
        before = copy.deepcopy(state)
        res = resolver.resolve_turn(
            state, {"action": "attack", "target": "地精武者", "item": "",
                    "confidence": 0.9},
            all_npcs={}, rng=__import__("random").Random(42),
        )
        self.assertTrue(res.active)
        combat_state = state["world"]["combat"]
        self.assertTrue(combat_state["active"])
        # 引擎数值已直写：战斗开始 + 双方各一击
        self.assertIn("战斗结算结果", res.combat_hint)
        self.assertIn("地精武者", res.combat_hint)
        # 掷骰记录存在（公开）
        self.assertTrue(state["world"]["roll_log"])

    def test_attack_without_monster_no_settlement(self):
        state = _rpg_state()
        res = resolver.resolve_turn(
            state, {"action": "attack", "target": "不存在的NPC", "item": "",
                    "confidence": 0.9},
            all_npcs={}, rng=__import__("random").Random(1),
        )
        self.assertFalse(res.active)
        self.assertIsNone(state["world"]["combat"])

    def test_same_turn_idempotent(self):
        """红线重生成重跑管线：同回合不重复结算。"""
        state = _rpg_state_with_weapon()
        intent = {"action": "attack", "target": "地精武者", "item": "", "confidence": 0.9}
        r1 = resolver.resolve_turn(state, intent, all_npcs={}, rng=__import__("random").Random(7))
        state["world"]["roll_log"] = state["world"]["roll_log"]  # 稳定
        hp_after_first = dict(state["world"]["combat"]["participants"][1])
        r2 = resolver.resolve_turn(state, intent, all_npcs={}, rng=__import__("random").Random(7))
        self.assertTrue(r2.active)
        self.assertEqual(r1.combat_hint, r2.combat_hint)  # 复用上次结果
        hp_after_second = dict(state["world"]["combat"]["participants"][1])
        self.assertEqual(hp_after_first, hp_after_second)

    def test_use_item_outside_combat(self):
        state = _rpg_state()
        state["player"]["hp"]["current"] = 5
        res = resolver.resolve_turn(
            state, {"action": "use_item", "target": "", "item": "治疗药水",
                    "confidence": 0.9},
            rng=__import__("random").Random(2),
        )
        self.assertTrue(res.active)
        self.assertGreater(state["player"]["hp"]["current"], 5)

    def test_combat_agent_short_circuits_non_dnd(self):
        from engine.agents.base import AgentContext
        ctx = AgentContext(
            player_input="攻击",
            game_state={"player": {"name": "海龟汤"}, "world": {},
                        "progress": {"turn_count": 0}, "inventory": {}},
            chapter_data={},
            all_npcs={},
            conversation_history=[],
            config={"manifest": {"game_mode": "lateral_thinking"}},
        )
        ctx.action_intent = {"action": "attack", "target": "x"}
        agent = CombatAgent()
        result = agent.execute(ctx)
        self.assertFalse(result.data["active"])


class MonsterTests(unittest.TestCase):
    def test_goblin_warrior_card(self):
        goblin = data_loader.get_monster("地精武者")
        self.assertIsNotNone(goblin)
        self.assertEqual(goblin["cr"], "1/4")
        self.assertEqual(goblin["xp"], 50)
        self.assertEqual(goblin["ac"], 15)
        attacks = [a for a in goblin["actions"] if a.get("damage")]
        self.assertTrue(attacks)
        self.assertEqual(attacks[0]["to_hit"], 4)
        self.assertIn("1d6+2", attacks[0]["damage"])

    def test_find_monster_by_alias_substring(self):
        found = data_loader.find_monster("地精武者")
        self.assertIsNotNone(found)

    def test_all_monsters_have_usable_action(self):
        monsters = data_loader.load_5e_data()["monsters"]
        usable = sum(1 for m in monsters if any(a["usable"] for a in m["actions"]))
        self.assertGreaterEqual(usable, 480)  # 构建期验收：≥95%

    def test_5e_data_completeness(self):
        data = data_loader.load_5e_data()
        self.assertGreaterEqual(len(data["class_tables"]), 12)
        self.assertEqual(len(data["backgrounds"]), 16)
        self.assertEqual(len(data["species"]), 10)
        self.assertEqual(len(data["spells"]), 391)
        self.assertEqual(len(data["monsters"]), 503)
        items = data["items"]
        self.assertEqual(len(items["armor"]), 13)
        self.assertEqual(len(items["masteries"]), 8)
        self.assertEqual(len(data["conditions"]), 17)
        # 法术归属覆盖率 100%
        assigned = set()
        for cls, by_level in data["spell_lists"]["by_class"].items():
            for names in by_level.values():
                assigned.update(names)
        self.assertEqual(len(assigned), 391)


class SpellsTests(unittest.TestCase):
    def _caster_state(self):
        state = {
            "player": {
                "name": "法师", "class": "法师", "level": 3,
                "hp": {"current": 20, "max": 20}, "ac": 12,
                "stats": {"strength": 8, "dexterity": 14, "constitution": 14,
                          "intelligence": 16, "wisdom": 12, "charisma": 10},
                "known_spells": ["魔法飞弹", "火球术", "光亮术"],
                "spell_slots": [4, 2, 0, 0, 0, 0, 0, 0, 0],
                "proficiency_bonus": 2,
            },
            "world": {"combat": None, "roll_log": []},
            "progress": {"turn_count": 0},
            "inventory": {},
        }
        return state

    def test_save_dc_and_attack_bonus(self):
        state = self._caster_state()
        # DC = 8 + 熟练(2) + INT(+3) = 13
        self.assertEqual(spells.spell_save_dc(state["player"]), 13)
        self.assertEqual(spells.spell_attack_bonus(state["player"]), 5)

    def test_castable_checks(self):
        state = self._caster_state()
        player = state["player"]
        ok, _ = spells.get_castable(player, "魔法飞弹")
        self.assertTrue(ok)
        ok, reason = spells.get_castable(player, "火球术")  # 3 环无位
        self.assertFalse(ok)
        self.assertIn("3 环", reason)
        ok, reason = spells.get_castable(player, "治疗伤口")  # 未习得
        self.assertFalse(ok)
        # 戏法不需法术位
        ok, _ = spells.get_castable(player, "光亮术")
        self.assertTrue(ok)

    def test_spend_slot(self):
        player = {"spell_slots": [4, 2, 0, 0, 0, 0, 0, 0, 0]}
        spells.spend_slot(player, 1)
        self.assertEqual(player["spell_slots"][0], 3)


class IntentTests(unittest.TestCase):
    def test_infer_attack_with_npc(self):
        state = _rpg_state()
        state["relationships"] = {"哥布林斥候": {"status": "alive"}}
        intent = infer_intent("我拔剑攻击哥布林斥候！", state)
        self.assertEqual(intent["action"], "attack")
        self.assertEqual(intent["target"], "哥布林斥候")

    def test_infer_use_item(self):
        state = _rpg_state()
        intent = infer_intent("我喝下治疗药水", state)
        self.assertEqual(intent["action"], "use_item")
        self.assertEqual(intent["item"], "治疗药水")

    def test_infer_none_for_chat(self):
        state = _rpg_state()
        self.assertIsNone(infer_intent("你好，哥布林先生", state))


class EventProcessorTests(unittest.TestCase):
    def test_filter_narrative_hp_events(self):
        events = [
            {"type": "stat_change", "target": "hp", "value": -5},
            {"type": "stat_change", "target": "mp", "value": -3},
            {"type": "item_gain", "target": "金币", "value": 1},
        ]
        filtered = filter_narrative_hp_events(events)
        self.assertEqual(filtered, [events[2]])

    def test_combat_event_log_only(self):
        state = _rpg_state()
        before = copy.deepcopy(state)
        out = process_events([{"type": "combat", "target": "engine",
                               "value": {"level_up": False}}], state)
        # 仅日志：除 turn_count 外状态不变
        self.assertEqual(out["player"]["hp"], before["player"]["hp"])
        self.assertEqual(out["progress"]["turn_count"], before["progress"]["turn_count"] + 1)


class OrchestratorCombatTests(unittest.TestCase):
    @patch("engine.dm_agent.call_llm")
    def test_pipeline_injects_combat_hint(self, mock_llm):
        """完整管线：attack 意图 → 引擎结算 → 叙事 prompt 含权威数值块。"""
        mock_llm.side_effect = [
            '{"action":"attack","target":"地精武者","item":"长剑","confidence":0.9,"reasoning":"攻击"}',
            "地精是小型类人生物。",  # WorldLore
            '{"narrative":"你挥剑斩向地精武者。","events":[]}',  # Narrative
        ]
        captured = {}

        # narrative.py 是模块级导入绑定，须 patch 其局部名字
        import engine.agents.narrative as narrative_mod
        orig_build = narrative_mod._build_messages

        def spy_build(*args, **kwargs):
            captured["combat_hint"] = kwargs.get("combat_hint")
            return orig_build(*args, **kwargs)

        narrative_mod._build_messages = spy_build
        try:
            orch = Orchestrator()
            state = _rpg_state_with_weapon()
            out = orch.run(
                player_input="我拔剑攻击地精武者",
                game_state=state,
                chapter_data={"chapter": {"name": "ch1", "dm_notes": "自由",
                                          "guardrails": [], "npc_pool": []}},
                all_npcs={},
                conversation_history=[],
                config={"manifest": {"game_mode": "rpg"}},
            )
        finally:
            narrative_mod._build_messages = orig_build

        self.assertEqual(out.narrative, "你挥剑斩向地精武者。")
        self.assertIsNotNone(captured.get("combat_hint"))
        self.assertIn("战斗结算结果", captured["combat_hint"])
        # 战斗状态已写入
        self.assertTrue(state["world"]["combat"]["active"])


if __name__ == "__main__":
    unittest.main()
