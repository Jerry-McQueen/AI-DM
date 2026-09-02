"""海龟汤核心单回合逻辑（CLI 与 API 共用，D1 去重）。

把「问答裁定 → 进度更新 → 门解锁 → 失配计数 → 提示 → 记忆」收敛为
一个可复用函数 process_question_core()，CLI 主循环与 Web API 都调用它，
差异仅在于：CLI 负责输入/打印/章节推进/终章，API 负责结构化响应。
"""

from __future__ import annotations

from engine.i18n import t, get_current_language
from engine.turtle_soup_agent import judge_question, answer_code_from_expected


def ensure_lateral_progress(progress: dict) -> None:
    progress.setdefault("access_level", 0)
    progress.setdefault("gates_unlocked", {})
    progress.setdefault("qa_log", [])
    progress.setdefault("continue_decisions", [])
    progress.setdefault("turn_count", 0)
    progress.setdefault("chapter_question_count", {})
    progress.setdefault("chapter_miss_streak", {})
    progress.setdefault("chapter_echo_index", {})
    progress.setdefault("chapter_soft_refusal_index", {})


def process_question_core(
    player_question: str,
    chapter_data: dict,
    progress: dict,
    story_truth: str,
    memory_manager,
    language: str = "zh-Hans",
    temperature: float = 0.2,
    max_retries: int = 3,
) -> dict:
    """处理一次海龟汤提问：裁定、更新 progress 与记忆，返回结构化结果。"""
    chapter = chapter_data.get("chapter", {})
    chapter_id = chapter.get("id", "day_1")

    result = judge_question(
        player_question=player_question,
        chapter_data=chapter_data,
        qa_history=progress.get("qa_log", []),
        story_truth=story_truth,
        gates_unlocked=progress.get("gates_unlocked", {}),
        temperature=temperature,
        max_retries=max_retries,
        output_language=language,
    )
    answer_code = result.get("answer_code", "BLOCK")
    narration = (result.get("narration") or "").strip()

    # 进度更新
    progress["turn_count"] = int(progress.get("turn_count", 0)) + 1
    qcount = progress.setdefault("chapter_question_count", {})
    qcount[chapter_id] = int(qcount.get(chapter_id, 0)) + 1

    qa_entry = {
        "question": player_question,
        "answer": result.get("answer_text", ""),
        "answer_code": answer_code,
        "day": chapter_id,
        "rule": result.get("matched_rule_id"),
    }
    progress.setdefault("qa_log", []).append(qa_entry)

    # 门解锁
    unlocked_gate_this_turn = False
    newly_unlocked = False
    gate_id = result.get("gate_triggered")
    gate_lookup = {g.get("id"): g for g in chapter.get("gates", [])}
    if gate_id and gate_id in gate_lookup:
        gate_def = gate_lookup[gate_id]
        expected_code = answer_code_from_expected(
            expected_answer=gate_def.get("expected_answer"),
            expected_code=gate_def.get("expected_answer_code"),
        )
        if answer_code == expected_code:
            chapter_map = progress.setdefault("gates_unlocked", {}).setdefault(chapter_id, {})
            if not chapter_map.get(gate_id, False):
                chapter_map[gate_id] = True
                newly_unlocked = True
            unlocked_gate_this_turn = True

    # 失配计数
    miss_map = progress.setdefault("chapter_miss_streak", {})
    miss_map[chapter_id] = (
        0 if unlocked_gate_this_turn else int(miss_map.get(chapter_id, 0)) + 1
    )

    # 提示（软拒 + 自适应）
    hints: list[str] = []
    soft = soft_refusal_hint(chapter_data, progress, chapter_id, answer_code, language)
    if soft:
        hints.append(soft)
    adaptive = adaptive_hint(chapter_data, progress, chapter_id, language)
    if adaptive:
        hints.append(adaptive)
    hint = "\n".join(hints) if hints else None

    # 记忆
    memory_text = result.get("answer_text", "")
    if narration:
        memory_text = f"{memory_text} | {narration}"
    memory_manager.add_turn(player_input=player_question, dm_response=memory_text)

    return {
        "chapter_id": chapter_id,
        "answer_code": answer_code,
        "answer_text": result.get("answer_text", ""),
        "narration": narration,
        "matched_rule_id": result.get("matched_rule_id"),
        "gate_triggered": gate_id if unlocked_gate_this_turn else None,
        "hint": hint,
        "qa_entry": qa_entry,
        "unlocked_gate_this_turn": unlocked_gate_this_turn,
        "newly_unlocked": newly_unlocked,
        "chapter_clearable": all_required_gates_unlocked(chapter_data, progress, chapter_id),
    }


# ----------------------------------------------------------------------
# 提示与门判定（CLI/API 共用）
# ----------------------------------------------------------------------

def _msg(key: str, language: str, **kwargs) -> str:
    return t(key, language, **kwargs)


def all_required_gates_unlocked(chapter_data: dict, progress: dict, chapter_id: str) -> bool:
    required = _required_gates(chapter_data)
    if not required:
        return True
    unlocked_map = progress.get("gates_unlocked", {}).get(chapter_id, {})
    return all(unlocked_map.get(g.get("id"), False) for g in required)


def _required_gates(chapter_data: dict) -> list[dict]:
    chapter = chapter_data.get("chapter", {})
    return [g for g in chapter.get("gates", []) if g.get("required", False)]


def locked_required_gates(chapter_data: dict, progress: dict, chapter_id: str) -> list[dict]:
    chapter = chapter_data.get("chapter", {})
    unlocked_map = progress.get("gates_unlocked", {}).get(chapter_id, {})
    return [
        g
        for g in chapter.get("gates", [])
        if g.get("required", False) and not unlocked_map.get(g.get("id"), False)
    ]


def default_echo_hint(chapter_data: dict, progress: dict, chapter_id: str, language: str) -> str:
    locked_required = locked_required_gates(chapter_data, progress, chapter_id)
    if not locked_required:
        return _msg("turtle.hint.default_generic", language)
    target = locked_required[0].get("semantic_target", "")
    if target:
        return _msg("turtle.hint.target_hint", language, target=target[:18])
    return _msg("turtle.hint.repeat_line", language)


def adaptive_hint(chapter_data: dict, progress: dict, chapter_id: str, language: str) -> str | None:
    """连续失配时触发回音/强提示。"""
    miss = int(progress.get("chapter_miss_streak", {}).get(chapter_id, 0))
    if miss < 2:
        return None
    if not locked_required_gates(chapter_data, progress, chapter_id):
        return None

    hint_cfg = chapter_data.get("chapter", {}).get("hint_system", {})
    echo_hints = hint_cfg.get("echo_hints", [])
    strong_hint = hint_cfg.get("strong_hint", "")

    if miss % 3 == 0:
        return strong_hint or default_echo_hint(chapter_data, progress, chapter_id, language)

    if miss % 2 == 0:
        if echo_hints:
            idx_map = progress.setdefault("chapter_echo_index", {})
            idx = int(idx_map.get(chapter_id, 0))
            text = echo_hints[idx % len(echo_hints)]
            idx_map[chapter_id] = idx + 1
            return text
        return default_echo_hint(chapter_data, progress, chapter_id, language)

    return None


def soft_refusal_hint(chapter_data: dict, progress: dict, chapter_id: str,
                      answer_code: str, language: str) -> str | None:
    """拒答时补一条柔性氛围反馈。"""
    if answer_code != "BLOCK":
        return None
    soft_lines = chapter_data.get("chapter", {}).get("hint_system", {}).get("soft_refusal", [])
    if not soft_lines:
        return None
    idx_map = progress.setdefault("chapter_soft_refusal_index", {})
    idx = int(idx_map.get(chapter_id, 0))
    text = soft_lines[idx % len(soft_lines)]
    idx_map[chapter_id] = idx + 1
    return text
