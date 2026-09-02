"""A5 Orchestrator 单测（mock LLM）：完整管线 + 规则短路 + trace。"""

import unittest
from unittest.mock import patch

from engine.agents.orchestrator import Orchestrator, OrchestratorOutput


def _state():
    return {
        "player": {"name": "测试者", "skills": ["剑术"]},
        "inventory": {
            "equipped": {"weapon": {"name": "铁剑"}, "armor": None},
            "backpack": [{"name": "治疗药水", "quantity": 2}],
            "gold": 10,
        },
        "world": {"current_location": "废墟", "discovered_locations": ["废墟", "地窖"]},
        "progress": {"story_flags": [], "active_quests": [], "checkpoints": {}, "turn_count": 0},
    }


def _chapter():
    return {"chapter": {"name": "ch1", "dm_notes": "自由", "guardrails": [], "npc_pool": []}}


class OrchestratorTests(unittest.TestCase):
    @patch("engine.dm_agent.call_llm")
    def test_full_pipeline_trace(self, mock_llm):
        mock_llm.side_effect = [
            '{"action":"attack","target":"哥布林","item":"铁剑","confidence":0.9,"reasoning":"攻击"}',
            "地精是小型类人生物，行动敏捷，擅长集群作战与偷袭。",  # WorldLore 合成
            '{"narrative":"你挥剑斩向哥布林。","events":[{"type":"npc_status","target":"哥布林","value":"injured"}]}',
        ]
        orch = Orchestrator()
        out = orch.run(
            player_input="我拔剑攻击哥布林",
            game_state=_state(),
            chapter_data=_chapter(),
            all_npcs={"哥布林": {"role": "敌"}},
            conversation_history=[],
        )
        self.assertIsInstance(out, OrchestratorOutput)
        self.assertEqual(out.narrative, "你挥剑斩向哥布林。")
        self.assertEqual(out.events[0]["type"], "npc_status")
        self.assertEqual([t["agent"] for t in out.trace],
                         ["action_analysis", "rule", "combat", "npc", "world_lore",
                          "narrative", "status"])
        self.assertTrue(all(t["status"] == "ok" for t in out.trace))
        self.assertEqual(mock_llm.call_count, 3)  # 行动解析 1 + WorldLore 合成 1 + 叙事 1

    @patch("engine.dm_agent.call_llm")
    def test_rule_veto_short_circuit(self, mock_llm):
        # 玩家想用不存在的魔法卷轴 → ActionAnalysis 剥离 item → Rule 否决 → 零叙事 LLM
        mock_llm.side_effect = [
            '{"action":"use_item","target":"","item":"","confidence":0.7,"reasoning":"用卷轴"}',
        ]
        orch = Orchestrator()
        out = orch.run(
            player_input="我使用魔法卷轴",
            game_state=_state(),
            chapter_data=_chapter(),
            all_npcs={},
            conversation_history=[],
        )
        self.assertIn("腰", out.narrative)  # 否决叙事
        self.assertEqual(out.events, [])
        self.assertEqual([t["agent"] for t in out.trace], ["action_analysis", "rule"])
        self.assertEqual(mock_llm.call_count, 1)  # 只有行动解析一次 LLM

    @patch("engine.dm_agent.call_llm")
    def test_legacy_set_matches_old_generate(self, mock_llm):
        # 兼容薄壳：仅 NarrativeAgent，一次 LLM，返回 (narrative, events)
        mock_llm.return_value = '{"narrative":"前进。","events":[]}'
        orch = Orchestrator(agents=Orchestrator._legacy_set())
        out = orch.run(
            player_input="前进",
            game_state=_state(),
            chapter_data=_chapter(),
            all_npcs={},
            conversation_history=[],
        )
        self.assertEqual(out.narrative, "前进。")
        self.assertEqual([t["agent"] for t in out.trace], ["narrative"])
        self.assertEqual(mock_llm.call_count, 1)

    @patch("engine.dm_agent.call_llm")
    def test_for_config_subset(self, mock_llm):
        # config 只启用 narrative → 管线只有叙事
        mock_llm.return_value = '{"narrative":"简略。","events":[]}'
        orch = Orchestrator.for_config({"agents": {"enabled": ["narrative"]}})
        out = orch.run(
            player_input="x",
            game_state=_state(),
            chapter_data=_chapter(),
            all_npcs={},
            conversation_history=[],
        )
        self.assertEqual(out.narrative, "简略。")
        self.assertEqual([t["agent"] for t in out.trace], ["narrative"])

    def test_for_config_none_uses_full(self):
        orch = Orchestrator.for_config(None)
        self.assertEqual(len(orch.agents), 7)  # 含 combat（D&D 5e 确定性结算）


if __name__ == "__main__":
    unittest.main()
