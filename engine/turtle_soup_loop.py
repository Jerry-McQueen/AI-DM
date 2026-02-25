"""
海龟汤主循环 — 支持问答裁定、Gate 解锁与终章抉择。
"""

from engine.game_state import (
    load_game_state,
    save_game_state,
    new_game,
    has_save,
    format_state_summary,
)
from engine.memory_manager import MemoryManager
from engine.script_loader import load_chapter, load_npcs
from engine.turtle_soup_agent import judge_question


def _print_block(text: str) -> None:
    print()
    print("-" * 50)
    print(text)
    print("-" * 50)
    print()


def _print_help() -> None:
    print("  /quit  - 退出游戏")
    print("  /state - 查看当前状态")
    print("  /save  - 手动保存")
    print("  /gates - 查看当前章节 Gate 解锁进度")
    print("  /help  - 显示帮助")


def _ensure_lateral_progress(progress: dict) -> None:
    progress.setdefault("access_level", 0)
    progress.setdefault("gates_unlocked", {})
    progress.setdefault("qa_log", [])
    progress.setdefault("continue_decisions", [])
    progress.setdefault("turn_count", 0)


def _required_gates(chapter_data: dict) -> list[dict]:
    chapter = chapter_data.get("chapter", {})
    return [g for g in chapter.get("gates", []) if g.get("required", False)]


def _all_gates_unlocked(chapter_data: dict, gates_unlocked: dict, chapter_id: str) -> bool:
    required = _required_gates(chapter_data)
    if not required:
        return True
    unlocked_map = gates_unlocked.get(chapter_id, {})
    return all(unlocked_map.get(g.get("id"), False) for g in required)


def _format_gate_status(chapter_data: dict, gates_unlocked: dict, chapter_id: str) -> str:
    gates = chapter_data.get("chapter", {}).get("gates", [])
    if not gates:
        return "当前章节无 Gate。"

    unlocked_map = gates_unlocked.get(chapter_id, {})
    lines = []
    for gate in gates:
        gid = gate.get("id", "unknown")
        status = "已解锁" if unlocked_map.get(gid, False) else "未解锁"
        lines.append(f"- {gid}: {status}")
    return "\n".join(lines)


def _format_audit_entries(continue_decisions: list[dict]) -> str:
    lines = ["访问权限：家庭层（已开启）"]
    for item in continue_decisions:
        day = item.get("day", "unknown")
        if item.get("chose_continue", False):
            lines.append(f"访问权限 +1（{day}）")
        else:
            lines.append(f"访问中止（{day}）")
    return "\n".join(lines)


def _resolve_final_choice(raw: str) -> str | None:
    text = raw.strip().lower()
    if ("左" in raw) or text in {"left", "l"}:
        return "left"
    if ("右" in raw) or text in {"right", "r"}:
        return "right"
    return None


def _inject_npc_summary(chapter_data: dict, all_npcs: dict) -> None:
    chapter = chapter_data.setdefault("chapter", {})
    if chapter.get("npc_summary"):
        return
    pieces = []
    for name, info in all_npcs.items():
        role = info.get("role", "")
        pieces.append(f"{name}({role})")
    chapter["npc_summary"] = "、".join(pieces)


def _run_finale(chapter_data: dict, progress: dict) -> None:
    chapter = chapter_data.get("chapter", {})
    _print_block(chapter.get("soup_text", ""))

    audit_template = chapter.get("audit_template", "{audit_entries}")
    audit_entries = _format_audit_entries(progress.get("continue_decisions", []))
    _print_block(audit_template.format(audit_entries=audit_entries))

    choices = chapter.get("choices", {})
    print("你们选择关闭哪一台？左边，还是右边？")
    while True:
        choice_raw = input("⚖ 你的选择 > ")
        choice_key = _resolve_final_choice(choice_raw)
        if choice_key in choices:
            break
        print("[系统] 请输入“左边”或“右边”。")

    chosen = choices[choice_key]
    progress["final_choice"] = choice_key
    _print_block(chosen.get("ending_text", ""))


def run_lateral_thinking(
    config: dict,
    manifest: dict,
    story_data: dict,
    module_dir: str,
    save_path: str,
    memory_file: str,
) -> None:
    """海龟汤模式的完整游戏主循环。"""
    module_info = manifest.get("module", {})
    lt_cfg = module_info.get("lateral_thinking", {})
    template_text = lt_cfg.get("template_text", "")
    opening_text = lt_cfg.get("opening_text", "")
    story_truth = lt_cfg.get("story_truth", "")
    entry_chapter = module_info.get("entry_chapter", "day_1")

    max_memory_turns = config.get("game", {}).get("short_term_memory_turns", 10)
    summary_trigger_turns = config.get("memory", {}).get("summary_trigger_turns", 8)
    summary_min_turns = config.get("memory", {}).get("summary_min_turns", 4)

    memory_manager = MemoryManager(
        memory_file=memory_file,
        max_short_term_turns=max_memory_turns,
        summary_trigger_turns=summary_trigger_turns,
        summary_min_turns=summary_min_turns,
    )

    if has_save(save_path):
        print("[系统] 发现已有存档，是否继续？(y/n): ", end="")
        choice = input().strip().lower()
        if choice == "y":
            game_state = load_game_state(save_path)
            memory_manager.load()
            print("[系统] 存档加载成功。")
        else:
            game_state = new_game(story_data)
            game_state["world"]["current_chapter"] = entry_chapter
            memory_manager.reset()
            print("[系统] 开始新游戏。")
    else:
        game_state = new_game(story_data)
        game_state["world"]["current_chapter"] = entry_chapter
        memory_manager.reset()
        print("[系统] 开始新游戏。")

    progress = game_state.setdefault("progress", {})
    _ensure_lateral_progress(progress)

    all_npcs = load_npcs(module_dir=module_dir)

    if opening_text:
        _print_block(opening_text)

    current_chapter_id = game_state.get("world", {}).get("current_chapter", entry_chapter)
    chapter_data = load_chapter(current_chapter_id, module_dir=module_dir)
    _inject_npc_summary(chapter_data, all_npcs)

    if not chapter_data.get("chapter", {}).get("is_finale", False):
        if template_text:
            _print_block(template_text)
        _print_block(chapter_data.get("chapter", {}).get("soup_text", ""))

    save_game_state(game_state, save_path)
    memory_manager.save()

    while True:
        chapter = chapter_data.get("chapter", {})
        current_chapter_id = chapter.get("id", game_state["world"].get("current_chapter", entry_chapter))

        if chapter.get("is_finale", False):
            _run_finale(chapter_data, progress)
            save_game_state(game_state, save_path)
            memory_manager.save()
            print("[系统] 海龟汤结束。")
            return

        try:
            player_input = input("❓ 你的问题 > ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\n[系统] 游戏中断，正在保存...")
            save_game_state(game_state, save_path)
            memory_manager.save()
            return
        except (UnicodeDecodeError, OSError):
            print("[系统] 输入包含无法解析的字符，请重新输入。")
            continue

        if not player_input:
            continue

        if player_input.startswith("/"):
            cmd = player_input.lower()
            if cmd == "/quit":
                save_game_state(game_state, save_path)
                memory_manager.save()
                print("[系统] 游戏已保存。再见，调查员。")
                return
            if cmd == "/save":
                save_game_state(game_state, save_path)
                memory_manager.save()
                print("[系统] 游戏已保存。")
                continue
            if cmd == "/state":
                print("\n" + format_state_summary(game_state) + "\n")
                continue
            if cmd == "/gates":
                print("\n" + _format_gate_status(chapter_data, progress.get("gates_unlocked", {}), current_chapter_id) + "\n")
                continue
            if cmd == "/help":
                _print_help()
                continue
            print(f"[系统] 未知命令: {player_input}")
            continue

        result = judge_question(
            player_question=player_input,
            chapter_data=chapter_data,
            qa_history=progress.get("qa_log", []),
            story_truth=story_truth,
            temperature=0.2,
            max_retries=config.get("game", {}).get("max_retries", 3),
        )

        narration = result.get("narration", "")
        if narration:
            print(f"\n    {narration}")
        print(f"\n  「{result['answer']}」\n")

        qa_entry = {
            "question": player_input,
            "answer": result["answer"],
            "day": current_chapter_id,
            "rule": result.get("matched_rule_id"),
        }
        progress.setdefault("qa_log", []).append(qa_entry)
        progress["turn_count"] = int(progress.get("turn_count", 0)) + 1

        memory_text = result["answer"]
        if narration:
            memory_text = f"{memory_text} | {narration}"
        memory_manager.add_turn(player_input=player_input, dm_response=memory_text)

        gate_id = result.get("gate_triggered")
        valid_gate_ids = {g.get("id") for g in chapter.get("gates", [])}
        if gate_id and gate_id in valid_gate_ids:
            chapter_map = progress.setdefault("gates_unlocked", {}).setdefault(current_chapter_id, {})
            if not chapter_map.get(gate_id, False):
                chapter_map[gate_id] = True
                print(f"  [Gate 解锁] {gate_id}")

        if _all_gates_unlocked(chapter_data, progress.get("gates_unlocked", {}), current_chapter_id):
            transition = chapter.get("transition", {})
            if transition.get("ask_continue", False):
                prompt = transition.get("continue_prompt", "是否继续深入？")
                print(prompt)
                decision = input("▶ 你的决定 > ").strip()
                _YES_WORDS = {"是", "继续", "深入", "yes", "y", "继续深入", "好", "确认", "进"}
                chose_continue = any(w in decision for w in _YES_WORDS) if decision else False
                progress.setdefault("continue_decisions", []).append(
                    {"day": current_chapter_id, "chose_continue": chose_continue}
                )
                if not chose_continue:
                    print("[系统] 你选择暂缓深入。")
                    save_game_state(game_state, save_path)
                    memory_manager.save()
                    return

            transition_text = transition.get("transition_text", "")
            if transition_text:
                _print_block(transition_text)

            progress["access_level"] = int(progress.get("access_level", 0)) + 1
            next_chapter = transition.get("next_chapter")
            if not next_chapter:
                save_game_state(game_state, save_path)
                memory_manager.save()
                return

            game_state["world"]["current_chapter"] = next_chapter
            chapter_data = load_chapter(next_chapter, module_dir=module_dir)
            _inject_npc_summary(chapter_data, all_npcs)

            if not chapter_data.get("chapter", {}).get("is_finale", False):
                if template_text:
                    _print_block(template_text)
                _print_block(chapter_data.get("chapter", {}).get("soup_text", ""))

        if memory_manager.should_compress(progress.get("turn_count", 0)):
            memory_manager.compress_recent(use_llm=True)

        save_game_state(game_state, save_path)
        memory_manager.save()
