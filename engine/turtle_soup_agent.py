"""
海龟汤裁定器 — 根据章节口径规则判定回答，并生成裏世界环境演绎。
"""

import json

from llm.client import call_llm


ALLOWED_ANSWERS = {"是", "不是", "现在不能说"}


SYSTEM_PROMPT = """\
你是一场海龟汤推理游戏的主持人，同时也是「裏世界」的叙述者。

## 双重职责
1. **裁定回答**：判断玩家提问应该得到「是」「不是」「现在不能说」中的哪一个
2. **裏世界演绎**：用 1-2 句阴冷、克制的环境描写回应玩家的问题

## 裁定优先级（从高到低）
1. 如果问题语义命中 cannot_answer 中的任何一条 → 回答「现在不能说」
2. 如果问题语义命中 can_answer 中的某条规则 → 按该规则的 answer 字段回答
3. **如果都不命中 → 根据「剧本真相」做出「是」或「不是」的判断**
   - 「现在不能说」只用于确实触碰了 cannot_answer 封锁区域的问题
   - 对于合理的推理性提问，大胆给出「是」或「不是」
   - 如果问题与剧情完全无关或无法判定，回答「不是」

## 同时检查 Gate
如果问题语义等价于某个 gate 的 semantic_target，且你的回答与 expected_answer 一致，gate_triggered 填该 gate 的 ID。

## 裏世界演绎规则

narration 是你作为裏世界叙述者的自由创作，40-150字。
写法参考：潮湿日记的旁注、深夜走廊尽头的低语、被水泡过又晒干的回忆碎片。
你可以描写屋内任何物件、声音、气味、温度、光影的变化，也可以写叙述者/狗/壁炉/日记本身的微妙反应。
鼓励你每次使用不同的意象，避免重复。

### 唯一硬约束：情绪方向必须与 answer 一致

- answer=「是」→ narration 的整体感受必须是"确认、接近、被允许"。
  例如：什么东西松动了、打开了、回应了、变暖了、变亮了、有东西在点头。
- answer=「不是」→ narration 的整体感受必须是"否定、走偏、被忽略"。
  例如：什么东西关上了、沉默了、消失了、变冷了、没有反应、像什么都没发生。
- answer=「现在不能说」→ narration 的整体感受必须是"被拦截、触碰禁区、有东西在阻止你"。
  例如：什么东西骤然变化、收缩、锁死、发出警告、温度骤降、纸边烧焦。

### 禁止
- 禁止在 narration 中明说剧情事实或角色关系（不能写"因为吉姆就是爸爸"这种）
- 禁止使用解释性语言（"这说明""真相是""是因为"）
- narration 传递感官和氛围，不传递结论

## 输出格式
直接输出 JSON 对象，禁止 markdown 标记：
{"answer": "是|不是|现在不能说", "narration": "裏世界环境描写", "matched_rule_id": "..." 或 null, "gate_triggered": "..." 或 null}
"""


def judge_question(
    player_question: str,
    chapter_data: dict,
    qa_history: list[dict],
    story_truth: str = "",
    temperature: float = 0.2,
    max_retries: int = 3,
) -> dict:
    """
    判定玩家提问的回答并生成裏世界演绎。

    Returns
    -------
    {
        "answer": "是" | "不是" | "现在不能说",
        "narration": str,
        "matched_rule_id": str | None,
        "gate_triggered": str | None,
    }
    """
    chapter = chapter_data.get("chapter", {})
    answer_rules = chapter.get("answer_rules", {})

    payload = {
        "player_question": player_question,
        "story_truth": story_truth,
        "chapter_context": chapter.get("npc_summary", ""),
        "can_answer_rules": answer_rules.get("can_answer", []),
        "cannot_answer_rules": answer_rules.get("cannot_answer", []),
        "gates": chapter.get("gates", []),
        "recent_qa": qa_history[-6:],
    }

    try:
        raw = call_llm(
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
            ],
            temperature=temperature,
            max_tokens=500,
            max_retries=max_retries,
            response_format={"type": "json_object"},
        )
        parsed = json.loads(raw)
    except Exception:
        return {
            "answer": "现在不能说",
            "narration": "地下室的嗡鸣声忽然变得刺耳，像有什么东西被你的问题惊醒了。日记合上了那一页，纸边微微发烫。",
            "matched_rule_id": None,
            "gate_triggered": None,
        }

    answer = parsed.get("answer", "不是")
    if answer not in ALLOWED_ANSWERS:
        answer = "不是"

    narration = parsed.get("narration", "")
    if not isinstance(narration, str):
        narration = ""
    narration = narration.strip()
    if len(narration) > 200:
        narration = narration[:200]
    if not narration:
        narration = _fallback_narration(answer)

    matched_rule_id = parsed.get("matched_rule_id")
    if matched_rule_id is not None and not isinstance(matched_rule_id, str):
        matched_rule_id = None

    gate_triggered = parsed.get("gate_triggered")
    if gate_triggered is not None and not isinstance(gate_triggered, str):
        gate_triggered = None

    return {
        "answer": answer,
        "narration": narration,
        "matched_rule_id": matched_rule_id,
        "gate_triggered": gate_triggered,
    }


_FALLBACK_POOL = {
    "是": [
        "壁炉旁的铃铛轻轻响了一下，像是某种许可。",
        "日记自动翻了半页，纸边微微发暖。",
        "嗡鸣声降了半个调，像松了一口气。",
    ],
    "不是": [
        "走廊尽头的灯闪了一下，恢复原样，像什么都没听到。",
        "铃铛沉默地垂着，一动不动。风停了。",
        "某扇门轻轻合上，回声消失在墙壁里。",
    ],
    "现在不能说": [
        "嗡鸣声忽然变得尖锐，日记纸边开始发黑。",
        "地下室传来一声沉闷的锁扣声，温度降了几度。",
        "墙皮无声地掉了一片，露出下面更深的暗色。",
    ],
}

_fallback_idx = 0


def _fallback_narration(answer: str) -> str:
    global _fallback_idx
    pool = _FALLBACK_POOL.get(answer, _FALLBACK_POOL["现在不能说"])
    text = pool[_fallback_idx % len(pool)]
    _fallback_idx += 1
    return text
