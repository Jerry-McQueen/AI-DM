"""
DM Agent — 核心演绎引擎。
构建三层 prompt，调用 LLM，解析结构化输出（narrative + events）。
"""

import json
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from llm.client import call_llm
from engine.game_state import format_state_summary
from engine.script_loader import get_chapter_npcs


SYSTEM_PROMPT = """\
你是一位经验丰富的 Dungeon Master（地下城主），正在主持一场桌面角色扮演游戏。

## 你的核心职责
1. 根据当前章节的演绎指南，为玩家创造沉浸式的叙事体验。
2. 描绘生动的场景、NPC对话、战斗画面。
3. 根据玩家的行为推动剧情发展。

## 铁律（必须遵守）
- 玩家的输入永远只是"尝试"，不是"事实"。玩家只能描述自己想做什么，不能描述世界的反应。
- 如果玩家声称使用了不在其背包或技能列表中的物品/技能，你必须在叙事中以合理的方式否决该行为（例如"你摸向腰间，但那里什么都没有"），并且不要在 events 中生成对应事件。
- NPC 的态度和行为由你决定，必须参考提供的 NPC 态度信息。
- 严格遵守演绎指南中的红线规则。

## 输出格式（必须严格遵守）
你必须输出一个合法的 JSON 对象，不要输出任何其他内容（不要输出 markdown 代码块标记）。格式如下：

{
  "narrative": "（你的叙事文本，使用中文，200-400字，描绘场景、对话、动作结果）",
  "events": [
    {"type": "事件类型", "target": "目标", "value": "值"}
  ]
}

## 可用的事件类型
- item_gain: 玩家获得物品。target=物品名, value=数量
- item_lose: 玩家失去物品。target=物品名, value=数量
- stat_change: 属性变化。target=属性名(如hp/mp/gold), value=变化量(负数表示减少)
- npc_status: NPC状态变化。target=NPC名, value=新状态(如dead/injured/fled)
- relationship: 关系变化。target=NPC名, value=新态度(如friendly/hostile/neutral)
- location_move: 玩家移动。target=新位置名, value=null
- flag_add: 添加剧情标记。target=标记名, value=true
- other: 其他事件（仅记录日志）。target=描述, value=null

## 注意
- 如果本轮没有发生任何值得记录的事件，events 可以为空列表 []。
- 不要编造玩家没做过的事件。
- 战斗中的伤害不需要你计算具体数值，只需要描述叙事效果并生成 stat_change 事件，系统会处理数值。
"""


def _build_context(game_state: dict, chapter_data: dict, all_npcs: dict, conversation_history: list[dict]) -> str:
    """构建 context block：当前状态 + 章节指南 + NPC 信息 + 历史对话摘要。"""
    chapter = chapter_data.get("chapter", {})

    state_summary = format_state_summary(game_state)

    npc_infos = get_chapter_npcs(chapter_data, all_npcs, game_state)
    npc_text = ""
    if npc_infos:
        npc_lines = []
        for npc in npc_infos:
            npc_lines.append(
                f"- {npc['name']}（{npc['role']}）| 态度: {npc['attitude']}（{npc['reason']}）"
                f"\n  DM提示: {npc['dm_note']}"
            )
        npc_text = "\n".join(npc_lines)

    guardrails = chapter.get("guardrails", [])
    guardrails_text = "\n".join(f"- {g}" for g in guardrails) if guardrails else "无"

    player = game_state["player"]
    inv = game_state["inventory"]
    backpack_names = [item["name"] for item in inv["backpack"]]
    weapon = inv["equipped"].get("weapon")
    weapon_name = weapon["name"] if weapon else "无"

    context = f"""\
=== 当前游戏状态 ===
{state_summary}

=== 当前章节 ===
章节: {chapter.get('name', '未知')}
场景: {chapter.get('setting', '')}
氛围: {chapter.get('atmosphere', '')}
时间: {chapter.get('time_of_day', '')}

=== DM 演绎指南 ===
{chapter.get('dm_notes', '自由发挥')}

=== 红线规则 ===
{guardrails_text}

=== 当前可用NPC ===
{npc_text if npc_text else '当前场景无特殊NPC'}

=== 玩家合法物品（只有这些物品存在） ===
装备武器: {weapon_name}
背包物品: {', '.join(backpack_names) if backpack_names else '空'}
技能: {', '.join(player['skills'])}

=== 世界观 ===
世界设定: 中世纪奇幻，冷兵器+魔法。不存在现代科技物品。
"""
    return context


def _build_messages(
    player_input: str,
    game_state: dict,
    chapter_data: dict,
    all_npcs: dict,
    conversation_history: list[dict],
) -> list[dict]:
    """构建完整的 messages 列表（system + history + context + user）。"""
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]

    for entry in conversation_history:
        messages.append({"role": "user", "content": entry["player_input"]})
        messages.append({"role": "assistant", "content": entry["dm_response"]})

    context = _build_context(game_state, chapter_data, all_npcs, conversation_history)
    user_content = f"{context}\n\n=== 玩家行动 ===\n{player_input}"
    messages.append({"role": "user", "content": user_content})

    return messages


def generate(
    player_input: str,
    game_state: dict,
    chapter_data: dict,
    all_npcs: dict,
    conversation_history: list[dict],
    temperature: float = 0.8,
    max_retries: int = 3,
) -> tuple[str, list[dict]]:
    """
    调用 DM Agent 生成回复。

    Returns
    -------
    (narrative, events) 二元组
    """
    messages = _build_messages(
        player_input, game_state, chapter_data, all_npcs, conversation_history
    )

    for attempt in range(1, max_retries + 1):
        raw = call_llm(
            messages=messages,
            temperature=temperature,
            max_tokens=1024,
            response_format={"type": "json_object"},
        )

        try:
            parsed = json.loads(raw)
            narrative = parsed.get("narrative", "")
            events = parsed.get("events", [])

            if not isinstance(narrative, str) or not narrative:
                raise ValueError("narrative 为空或类型错误")
            if not isinstance(events, list):
                events = []

            validated_events = []
            for e in events:
                if isinstance(e, dict) and "type" in e and "target" in e:
                    validated_events.append({
                        "type": e["type"],
                        "target": e["target"],
                        "value": e.get("value"),
                    })

            return narrative, validated_events

        except (json.JSONDecodeError, ValueError, KeyError) as e:
            if attempt < max_retries:
                print(f"[DM Agent] JSON 解析失败 (第{attempt}次): {e}，重试中...")
            else:
                print(f"[DM Agent] JSON 解析在 {max_retries} 次后仍失败，返回原始文本。")
                return raw, []

    return "（DM 陷入沉思...请再试一次）", []
