"""A5 二期测试：RAG 规则索引 + WorldLoreAgent + NPCAgent。

依赖 data/rules_index.json（由 scripts/build_rules_index.py 构建）。
"""

import unittest
from unittest.mock import patch

from engine.agents.base import AgentContext
from engine.agents.npc import NPCAgent
from engine.agents.rules_index import RulesIndex, format_records, tokenize
from engine.agents.world_lore import WorldLoreAgent


def _ctx(player_input="探索废墟", intent=None, npc_pool=None, all_npcs=None):
    state = {
        "player": {"name": "测试者", "skills": ["剑术"]},
        "inventory": {
            "equipped": {"weapon": {"name": "铁剑"}, "armor": None},
            "backpack": [],
            "gold": 10,
        },
        "world": {"current_location": "废墟", "discovered_locations": ["废墟"]},
        "progress": {"story_flags": [], "active_quests": [], "checkpoints": {}, "turn_count": 0},
    }
    chapter = {"chapter": {"name": "ch1", "setting": "昏暗的废墟", "dm_notes": "",
                           "guardrails": [], "npc_pool": npc_pool or []}}
    return AgentContext(
        player_input=player_input,
        game_state=state,
        chapter_data=chapter,
        all_npcs=all_npcs or {},
        conversation_history=[],
        action_intent=intent,
    )


class RulesIndexTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.idx = RulesIndex.get()

    def test_index_loaded(self):
        self.assertGreater(self.idx.count(), 8000)

    def test_tokenize(self):
        toks = tokenize("哥布林 火球术 fireball")
        self.assertIn("火球", toks)
        self.assertIn("fireball", toks)

    def test_search_spell_exact(self):
        hits = self.idx.search("火球术", types=["spell"], k=3)
        self.assertTrue(hits)
        self.assertIn("火球术", hits[0]["name"])

    def test_search_alias_goblin(self):
        # 模块词汇「哥布林」→ 别名「地精」应命中怪物
        hits = self.idx.search("哥布林", types=["monster"], k=3)
        self.assertTrue(hits)
        self.assertIn("地精", hits[0]["name"])

    def test_search_monster(self):
        hits = self.idx.search("狼人", types=["monster"], k=2)
        self.assertTrue(any("狼人" in h["name"] for h in hits))

    def test_format_records(self):
        hits = self.idx.search("火球术", types=["spell"], k=1)
        text = format_records(hits)
        self.assertIn("火球术", text)
        self.assertIn("[spell]", text)


class WorldLoreAgentTests(unittest.TestCase):
    @patch("engine.dm_agent.call_llm")
    def test_synthesizes_lore_from_target(self, mock_llm):
        mock_llm.return_value = "地精是小型类人生物，行动敏捷，擅长集群作战与偷袭。"
        ctx = _ctx(intent={"action": "attack", "target": "哥布林", "item": ""})
        result = WorldLoreAgent().execute(ctx)
        self.assertGreater(result.data["count"], 0)  # 检索到记录
        self.assertTrue(result.data["synthesized"])
        self.assertEqual(result.data["text"], "地精是小型类人生物，行动敏捷，擅长集群作战与偷袭。")
        self.assertTrue(ctx.lore and ctx.lore["text"])

    @patch("engine.dm_agent.call_llm")
    def test_synthesis_fallback_on_llm_error(self, mock_llm):
        mock_llm.side_effect = RuntimeError("LLM down")
        ctx = _ctx(intent={"action": "attack", "target": "哥布林", "item": ""})
        result = WorldLoreAgent().execute(ctx)
        self.assertGreater(result.data["count"], 0)
        self.assertFalse(result.data["synthesized"])
        self.assertIn("地精", result.data["text"])  # 降级为原始检索格式

    def test_no_queries_returns_empty(self):
        ctx = _ctx(player_input="")
        ctx.action_intent = None
        ctx.chapter_data = {"chapter": {}}
        result = WorldLoreAgent().execute(ctx)
        self.assertEqual(result.data["count"], 0)


class NPCAgentTests(unittest.TestCase):
    def test_enriches_goblin_npc(self):
        ctx = _ctx(npc_pool=[{"name": "哥布林斥候", "role": "废墟中的小型敌人",
                              "attitude": "hostile", "dm_note": "见到就攻击"}])
        result = NPCAgent().execute(ctx)
        text = result.data["text"]
        self.assertIn("哥布林斥候", text)
        self.assertIn("5e设定", text)  # 命中地精 → 规则增强
        self.assertIn("地精", text)
        self.assertTrue(ctx.npc_guide)

    def test_generic_npc_no_enrichment(self):
        ctx = _ctx(npc_pool=[{"name": "老猎人巴尔德", "role": "独居猎人",
                              "attitude": "neutral", "dm_note": "沉默寡言"}])
        result = NPCAgent().execute(ctx)
        text = result.data["text"]
        self.assertIn("老猎人巴尔德", text)
        self.assertIn("态度: neutral", text)
        self.assertNotIn("5e设定", text)  # 无强名称相关 → 不硬套 5e

    def test_empty_pool(self):
        result = NPCAgent().execute(_ctx())
        self.assertEqual(result.data["count"], 0)


class NPCAgentDialogueTests(unittest.TestCase):
    @patch("engine.dm_agent.call_llm")
    def test_generates_dialogue_when_talking(self, mock_llm):
        mock_llm.return_value = "（瞥了你一眼）这里不是普通人该来的地方，快走吧。"
        ctx = _ctx(
            player_input="老猎人，请问你知道古堡的传说吗？",
            intent={"action": "talk", "target": "老猎人巴尔德", "item": ""},
            npc_pool=[{"name": "老猎人巴尔德", "role": "独居猎人", "attitude": "neutral"}],
        )
        result = NPCAgent().execute(ctx)
        self.assertIn("这里不是普通人该来的地方", ctx.npc_dialogue)
        self.assertEqual(result.data["dialogue"], ctx.npc_dialogue)
        self.assertEqual(mock_llm.call_count, 1)

    @patch("engine.dm_agent.call_llm")
    def test_no_dialogue_for_non_talk_action(self, mock_llm):
        ctx = _ctx(
            player_input="我攻击哥布林",
            intent={"action": "attack", "target": "哥布林斥候", "item": ""},
            npc_pool=[{"name": "哥布林斥候", "role": "敌人", "attitude": "hostile"}],
        )
        result = NPCAgent().execute(ctx)
        self.assertIsNone(ctx.npc_dialogue)
        self.assertEqual(mock_llm.call_count, 0)  # 非对话零 LLM

    @patch("engine.dm_agent.call_llm")
    def test_no_dialogue_when_target_not_npc(self, mock_llm):
        ctx = _ctx(
            player_input="我想和风交谈",
            intent={"action": "talk", "target": "风", "item": ""},
            npc_pool=[{"name": "老猎人巴尔德", "role": "独居猎人"}],
        )
        result = NPCAgent().execute(ctx)
        self.assertIsNone(ctx.npc_dialogue)
        self.assertEqual(mock_llm.call_count, 0)


if __name__ == "__main__":
    unittest.main()
