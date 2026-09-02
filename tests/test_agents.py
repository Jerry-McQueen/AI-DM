"""A5 Agent 单测（mock LLM）：ActionAnalysis / Rule / Status / Narrative。"""

import unittest
from unittest.mock import patch

from engine.agents.base import AgentContext
from engine.agents.action_analysis import ActionAnalysisAgent
from engine.agents.rule import RuleAgent
from engine.agents.status import StatusAgent


def _ctx(player_input, **kw):
    state = {
        "player": {"name": "测试者", "skills": ["剑术"]},
        "inventory": {
            "equipped": {"weapon": {"name": "铁剑"}, "armor": None},
            "backpack": [{"name": "治疗药水", "quantity": 2}],
            "gold": 10,
        },
        "world": {"current_location": "废墟", "discovered_locations": ["废墟", "地窖"]},
        "progress": {"story_flags": [], "active_quests": [], "checkpoints": {}, "turn_count": 0},
    }
    chapter = {"chapter": {"name": "ch1", "dm_notes": "", "guardrails": [], "npc_pool": []}}
    defaults = dict(
        player_input=player_input,
        game_state=state,
        chapter_data=chapter,
        all_npcs={"哥布林": {"role": "敌"}},
        conversation_history=[],
    )
    defaults.update(kw)
    return AgentContext(**defaults)


class ActionAnalysisTests(unittest.TestCase):
    @patch("engine.dm_agent.call_llm")
    def test_parses_intent(self, mock_llm):
        mock_llm.return_value = (
            '{"action":"use_item","target":"治疗药水","item":"治疗药水","confidence":0.9,"reasoning":"吃药"}'
        )
        result = ActionAnalysisAgent().execute(_ctx("我使用治疗药水"))
        self.assertEqual(result.data["action"], "use_item")
        self.assertEqual(result.data["item"], "治疗药水")

    @patch("engine.dm_agent.call_llm")
    def test_strips_illegal_item(self, mock_llm):
        # LLM 幻觉出非法物品 → 应被清空
        mock_llm.return_value = (
            '{"action":"use_item","target":"魔法卷轴","item":"魔法卷轴","confidence":0.8,"reasoning":"用卷轴"}'
        )
        result = ActionAnalysisAgent().execute(_ctx("我使用魔法卷轴"))
        self.assertEqual(result.data["item"], "")

    @patch("engine.dm_agent.call_llm")
    def test_fallback_on_bad_json(self, mock_llm):
        mock_llm.return_value = "not json"
        result = ActionAnalysisAgent().execute(_ctx("到处看看"))
        self.assertEqual(result.data["action"], "other")
        self.assertEqual(result.data["confidence"], 0.0)


class RuleTests(unittest.TestCase):
    def test_pass_normal_action(self):
        ctx = _ctx("我拔剑攻击哥布林")
        ctx.action_intent = {"action": "attack", "target": "哥布林", "item": "铁剑"}
        result = RuleAgent().execute(ctx)
        self.assertTrue(result.data["legal"])

    def test_veto_unowned_item_zh(self):
        ctx = _ctx("我使用魔法卷轴")
        ctx.action_intent = {"action": "use_item", "target": "", "item": ""}
        result = RuleAgent().execute(ctx)
        self.assertFalse(result.data["legal"])
        self.assertIn("腰", result.data["veto_narrative"])

    def test_veto_illegal_named_item(self):
        ctx = _ctx("我使用不存在的东西")
        ctx.action_intent = {"action": "use_item", "target": "xx", "item": "魔法卷轴"}
        result = RuleAgent().execute(ctx)
        self.assertFalse(result.data["legal"])
        self.assertIn("item_not_owned", result.data["reason"])

    def test_english_input_passes_through(self):
        # en-US 下不做中文字面匹配，避免误伤英文输入
        ctx = _ctx("use the magic scroll", output_language="en-US")
        ctx.action_intent = {"action": "use_item", "target": "", "item": ""}
        result = RuleAgent().execute(ctx)
        self.assertTrue(result.data["legal"])


class StatusTests(unittest.TestCase):
    def test_warns_unknown_npc(self):
        ctx = _ctx("x")
        ctx.last_events = [{"type": "npc_status", "target": "不存在的人", "value": "dead"}]
        result = StatusAgent().execute(ctx)
        self.assertTrue(any("未知 NPC" in w for w in result.data["warnings"]))

    def test_warns_item_cap(self):
        ctx = _ctx("x")
        ctx.last_events = [{"type": "item_gain", "target": "金币", "value": 999}]
        result = StatusAgent().execute(ctx)
        self.assertTrue(any("越界" in w for w in result.data["warnings"]))

    def test_clean_events_no_warning(self):
        ctx = _ctx("x")
        ctx.last_events = [{"type": "item_gain", "target": "钥匙", "value": 1}]
        result = StatusAgent().execute(ctx)
        self.assertEqual(result.data["warnings"], [])


if __name__ == "__main__":
    unittest.main()
