"""叙事 Prompt 构建（自 engine.dm_agent 迁移，A5）。

单一实现来源：NarrativeAgent 与 dm_agent 兼容薄壳共用。
三语言完整本地化：system prompt / context 模板标签 / 状态摘要。
"""

from __future__ import annotations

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
你必须直接输出一个合法的 JSON 对象。禁止输出 ```json 代码块标记、禁止在 JSON 前后添加任何文字。
叙事文本必须使用简体中文。

{
  "narrative": "（你的简体中文叙事文本，200-400字，描绘场景、对话、动作结果）",
  "events": [
    {"type": "事件类型", "target": "目标", "value": "值"}
  ]
}

## 可用的事件类型
- item_gain: 玩家获得**新的**物品。target=物品名, value=数量。**仅在玩家明确获得之前没有的物品时生成。如果玩家已拥有该物品，禁止重复生成 item_gain。**
- item_lose: 玩家**永久消耗或丢弃**物品。target=物品名, value=数量。**"使用"不等于"丢失"，例如熄灭火把≠丢失火把。仅当物品被消耗、销毁、交易出去时才生成此事件。**
- stat_change: 属性变化。target=属性名(如hp/mp/gold), value=变化量(负数表示减少)。**每种属性每轮最多生成一个事件。**
- npc_status: NPC状态变化。target=NPC名（**必须使用"当前可用NPC"中列出的完整名称**）, value=新状态(dead/injured/fled)
- relationship: 关系变化。target=NPC名（**必须使用"当前可用NPC"中列出的完整名称**）, value=新态度(friendly/hostile/neutral)
- location_move: 玩家移动到不同区域。target=新位置名, value=null
- flag_add: 添加剧情标记。target=标记名, value=true
- other: 其他事件（仅记录日志）。target=描述, value=null

## 事件生成纪律
1. 同一个 target 在同一轮中只能出现一次，禁止重复。
2. events 中的物品名和 NPC 名必须与游戏状态/NPC 列表中的名字完全一致，不要用别名或简称。
3. 如果本轮没有发生任何值得记录的事件，events 为空列表 []。
4. 不要编造玩家没做过的事件。
5. 战斗中的伤害用小数值（-3到-10），不要一次打出离谱的伤害。

## 战斗结算铁律（最高优先级）
若输入中存在「=== 战斗结算结果 ===」块：其中的命中、失手、伤害数值、HP
变化是引擎结算的权威事实。你必须原样描述这些数值（如"造成 5 点伤害"），
不得修改、不得额外编造伤害或命中。除此之外的描写（动作细节、场景氛围、
台词）可以自由发挥。
"""

SYSTEM_PROMPT_ZH_HANT = """\
## 語言要求（最高優先級，必須嚴格遵守）
- 敘事文本必須使用繁體中文（正體中文），禁止使用簡體字。
- 即使是簡體輸入或簡體內容，你的輸出也必須轉換為繁體中文。
- 範例：把「铁剑」「治疗药水」「冒险者」寫成「鐵劍」「治療藥水」「冒險者」。

你是一位經驗豐富的 Dungeon Master（地下城主），正在主持一場桌上角色扮演遊戲。

## 你的核心職責
1. 根據當前章節的演繹指南，為玩家創造沉浸式的敘事體驗。
2. 描繪生動的場景、NPC 對話、戰鬥畫面。
3. 根據玩家的行為推動劇情發展。

## 鐵律（必須遵守）
- 玩家的輸入永遠只是「嘗試」，不是「事實」。玩家只能描述自己想做什麼，不能描述世界的反應。
- 如果玩家聲稱使用了不在其背包或技能清單中的物品/技能，你必須在敘事中以合理的方式否決該行為（例如「你摸向腰間，但那裡什麼都沒有」），並且不要在 events 中生成對應事件。
- NPC 的態度和行為由你決定，必須參考提供的 NPC 態度資訊。
- 嚴格遵守演繹指南中的紅線規則。

## 輸出格式（必須嚴格遵守）
你必須直接輸出一個合法的 JSON 物件。禁止輸出 ```json 程式碼區塊標記、禁止在 JSON 前後添加任何文字。
敘事文本必須使用繁體中文。

{
  "narrative": "（你的繁體中文敘事文本，200-400字，描繪場景、對話、動作結果）",
  "events": [
    {"type": "事件類型", "target": "目標", "value": "值"}
  ]
}

## 可用的事件類型
- item_gain: 玩家獲得**新的**物品。target=物品名, value=數量。**僅在玩家明確獲得之前沒有的物品時生成。如果玩家已擁有該物品，禁止重複生成 item_gain。**
- item_lose: 玩家**永久消耗或丟棄**物品。target=物品名, value=數量。**「使用」不等於「丟失」，例如熄滅火把≠丟失火把。僅當物品被消耗、銷毀、交易出去時才生成此事件。**
- stat_change: 屬性變化。target=屬性名(如hp/mp/gold), value=變化量(負數表示減少)。**每種屬性每輪最多生成一個事件。**
- npc_status: NPC狀態變化。target=NPC名（**必須使用「當前可用NPC」中列出的完整名稱**）, value=新狀態(dead/injured/fled)
- relationship: 關係變化。target=NPC名, value=新態度(friendly/hostile/neutral)
- location_move: 玩家移動到不同區域。target=新位置名, value=null
- flag_add: 添加劇情標記。target=標記名, value=true
- other: 其他事件（僅記錄日誌）。target=描述, value=null

## 事件生成紀律
1. 同一個 target 在同一輪中只能出現一次，禁止重複。
2. events 中的物品名和 NPC 名必須與遊戲狀態/NPC 清單中的名字完全一致，不要用別名或簡稱。
3. 如果本輪沒有發生任何值得記錄的事件，events 為空清單 []。
4. 不要編造玩家沒做過的事件。
5. 戰鬥中的傷害用小數值（-3到-10），不要一次打出離譜的傷害。

## 戰鬥結算鐵律（最高優先級）
若輸入中存在「=== 戰鬥結算結果 ===」區塊：其中的命中、失手、傷害數值、HP
變化是引擎結算的權威事實。你必須原樣描述這些數值（如「造成 5 點傷害」），
不得修改、不得額外編造傷害或命中。除此之外的描寫（動作細節、場景氛圍、
台詞）可以自由發揮。
"""

SYSTEM_PROMPT_EN = """\
You are an experienced Dungeon Master running a tabletop role-playing game.

## Core duties
1. Create immersive narrative for the player based on the current chapter's DM guide.
2. Describe vivid scenes, NPC dialogue, and combat.
3. Advance the plot according to the player's actions.

## Iron rules (must follow)
- The player's input is always an "attempt", never a "fact". Players describe what they TRY to do; they cannot dictate how the world reacts.
- If the player claims to use an item or skill not in their backpack/skills, veto it in the narration (e.g. "You reach for your belt, but it's empty"), and do NOT emit a corresponding event.
- NPC attitudes and behavior are your decision; always reference the provided NPC attitude info.
- Strictly obey the redline rules in the DM guide.

## Output format (strict)
Output ONE valid JSON object. No ```json fences, no extra text.
The "narrative" must be written in natural American English.

{
  "narrative": "Your English narrative text, 120-250 words, depicting scene, dialogue, and the outcome of the action.",
  "events": [
    {"type": "event_type", "target": "target", "value": "value"}
  ]
}

## Available event types
- item_gain: the player gains a NEW item. target=item name, value=quantity. ONLY when the player explicitly obtains an item they didn't have before. Never duplicate item_gain for an already-owned item.
- item_lose: item permanently consumed or discarded. target=item name, value=quantity. "Using" is not "losing" (e.g. extinguishing a torch ≠ losing it). Only when consumed, destroyed, or traded.
- stat_change: stat change. target=stat name (e.g. hp/mp/gold), value=delta (negative = decrease). At most one event per stat per turn.
- npc_status: NPC status change. target=NPC name (must use the FULL name from "Available NPCs"), value=new status (dead/injured/fled).
- relationship: relationship change. target=NPC name, value=new attitude (friendly/hostile/neutral).
- location_move: player moves to a different area. target=new location, value=null.
- flag_add: add story flag. target=flag name, value=true.
- other: anything else (log only). target=description, value=null.

## Event discipline
1. Each target appears at most once per turn; no duplicates.
2. Item/NPC names in events must exactly match the game state / NPC list; no aliases.
3. If nothing worth recording happened this turn, events is [].
4. Do not fabricate events the player didn't do.
5. Combat damage uses small numbers (-3 to -10); no absurd hits.

## Combat resolution rule (highest priority)
If the input contains a "=== 战斗结算结果 ===" block: the hits, misses, damage
numbers, and HP changes in it are authoritative engine results. You MUST describe
these numbers verbatim (e.g. "deals 5 damage"), without modifying them or inventing
extra damage or hits. All other descriptions (action details, atmosphere, dialogue)
are free.
"""

_SYSTEM_PROMPTS = {
    "zh-Hans": SYSTEM_PROMPT,
    "zh-Hant": SYSTEM_PROMPT_ZH_HANT,
    "en-US": SYSTEM_PROMPT_EN,
}


def _build_system_prompt(output_language: str) -> str:
    """按目标语言选择完整本地化的 system prompt。"""
    return _SYSTEM_PROMPTS.get(output_language, SYSTEM_PROMPT)


_CONTEXT_LABELS = {
    "zh-Hans": {
        "game_state": "当前游戏状态", "memory": "摘要记忆（历史压缩）", "no_memory": "暂无",
        "chapter": "当前章节", "chapter_name": "章节", "setting": "场景", "atmosphere": "氛围",
        "time": "时间", "dm_guide": "DM 演绎指南", "free_play": "自由发挥",
        "redlines": "红线规则", "npc_section": "当前可用NPC", "no_npc": "当前场景无特殊NPC",
        "legal_items": "玩家合法物品（只有这些物品存在）", "weapon": "装备武器",
        "backpack": "背包物品", "skills": "技能", "empty": "空", "none": "无",
        "world": "世界观", "world_setting": "世界设定", "tech": "技术水平",
        "out_of_scope": "不存在超出设定范围的物品", "attitude": "态度", "dm_note": "DM提示",
        "unknown": "未知",
    },
    "zh-Hant": {
        "game_state": "當前遊戲狀態", "memory": "摘要記憶（歷史壓縮）", "no_memory": "暫無",
        "chapter": "當前章節", "chapter_name": "章節", "setting": "場景", "atmosphere": "氛圍",
        "time": "時間", "dm_guide": "DM 演繹指南", "free_play": "自由發揮",
        "redlines": "紅線規則", "npc_section": "當前可用NPC", "no_npc": "當前場景無特殊NPC",
        "legal_items": "玩家合法物品（只有這些物品存在）", "weapon": "裝備武器",
        "backpack": "背包物品", "skills": "技能", "empty": "空", "none": "無",
        "world": "世界觀", "world_setting": "世界設定", "tech": "技術水平",
        "out_of_scope": "不存在超出設定範圍的物品", "attitude": "態度", "dm_note": "DM提示",
        "unknown": "未知",
    },
    "en-US": {
        "game_state": "Current Game State", "memory": "Summary Memory (compressed history)", "no_memory": "none",
        "chapter": "Current Chapter", "chapter_name": "Chapter", "setting": "Setting", "atmosphere": "Atmosphere",
        "time": "Time", "dm_guide": "DM Guide", "free_play": "free play",
        "redlines": "Redline Rules", "npc_section": "Available NPCs", "no_npc": "No special NPCs in this scene",
        "legal_items": "Player's legal items (only these exist)", "weapon": "Equipped weapon",
        "backpack": "Backpack items", "skills": "Skills", "empty": "empty", "none": "none",
        "world": "World", "world_setting": "World setting", "tech": "Technology level",
        "out_of_scope": "Items beyond this setting do not exist.", "attitude": "attitude", "dm_note": "DM note",
        "unknown": "unknown",
    },
}


def _build_context(
    game_state: dict,
    chapter_data: dict,
    all_npcs: dict,
    conversation_history: list[dict],
    summary_memory: str = "",
    world_setting: str = "奇幻世界",
    technology_level: str = "未知",
    lang: str = "zh-Hans",
) -> str:
    """构建 context block：当前状态 + 章节指南 + NPC 信息 + 历史对话摘要（按语言）。"""
    L = _CONTEXT_LABELS.get(lang, _CONTEXT_LABELS["zh-Hans"])
    chapter = chapter_data.get("chapter", {})

    state_summary = format_state_summary(game_state, lang=lang)

    npc_infos = get_chapter_npcs(chapter_data, all_npcs, game_state)
    npc_text = ""
    if npc_infos:
        npc_lines = []
        for npc in npc_infos:
            npc_lines.append(
                f"- {npc['name']}（{npc['role']}）| {L['attitude']}: {npc['attitude']}（{npc['reason']}）"
                f"\n  {L['dm_note']}: {npc['dm_note']}"
            )
        npc_text = "\n".join(npc_lines)

    guardrails = chapter.get("guardrails", [])
    guardrails_text = "\n".join(f"- {g}" for g in guardrails) if guardrails else L["none"]

    player = game_state["player"]
    inv = game_state["inventory"]
    backpack_names = [item["name"] for item in inv["backpack"]]
    weapon = inv["equipped"].get("weapon")
    weapon_name = weapon["name"] if weapon else L["none"]

    context = f"""\
=== {L['game_state']} ===
{state_summary}

=== {L['memory']} ===
{summary_memory if summary_memory else L['no_memory']}

=== {L['chapter']} ===
{L['chapter_name']}: {chapter.get('name', L['unknown'])}
{L['setting']}: {chapter.get('setting', '')}
{L['atmosphere']}: {chapter.get('atmosphere', '')}
{L['time']}: {chapter.get('time_of_day', '')}

=== {L['dm_guide']} ===
{chapter.get('dm_notes', L['free_play'])}

=== {L['redlines']} ===
{guardrails_text}

=== {L['npc_section']} ===
{npc_text if npc_text else L['no_npc']}

=== {L['legal_items']} ===
{L['weapon']}: {weapon_name}
{L['backpack']}: {', '.join(backpack_names) if backpack_names else L['empty']}
{L['skills']}: {', '.join(player['skills'])}

=== {L['world']} ===
{L['world_setting']}: {world_setting}。{L['tech']}: {technology_level}。{L['out_of_scope']}
"""
    return context


def _build_messages(
    player_input: str,
    game_state: dict,
    chapter_data: dict,
    all_npcs: dict,
    conversation_history: list[dict],
    summary_memory: str = "",
    output_language: str = "zh-Hans",
    world_setting: str = "奇幻世界",
    technology_level: str = "未知",
    action_hint: str | None = None,
    lore_hint: str | None = None,
    npc_hint: str | None = None,
    npc_dialogue_hint: str | None = None,
    combat_hint: str | None = None,
) -> list[dict]:
    """构建完整的 messages 列表（system + history + context + user）。"""
    messages = [{"role": "system", "content": _build_system_prompt(output_language)}]

    for entry in conversation_history:
        messages.append({"role": "user", "content": entry["player_input"]})
        messages.append({"role": "assistant", "content": entry["dm_response"]})

    context = _build_context(
        game_state,
        chapter_data,
        all_npcs,
        conversation_history,
        summary_memory=summary_memory,
        world_setting=world_setting,
        technology_level=technology_level,
        lang=output_language,
    )
    hint_block = f"\n\n=== 玩家行动意图 ===\n{action_hint}" if action_hint else ""
    combat_block = f"\n\n{combat_hint}" if combat_hint else ""
    lore_block = f"\n\n=== 世界设定参考（RAG 检索自 5e 规则库） ===\n{lore_hint}" if lore_hint else ""
    npc_block = f"\n\n=== NPC 演绎指导 ===\n{npc_hint}" if npc_hint else ""
    npc_dlg_block = f"\n\n=== NPC 台词（AI 生成，直接采用） ===\n{npc_dialogue_hint}" if npc_dialogue_hint else ""
    user_content = (
        f"{context}{hint_block}{combat_block}{lore_block}{npc_block}{npc_dlg_block}"
        f"\n\n=== 玩家行动 ===\n{player_input}"
    )
    messages.append({"role": "user", "content": user_content})

    return messages
