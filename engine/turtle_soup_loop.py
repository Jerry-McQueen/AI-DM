"""
海龟汤主循环 — 支持问答裁定、Gate 解锁与终章抉择。
"""

import copy

from engine.game_state import (
    load_game_state,
    load_game_state_safe,
    GameStateLoadError,
    save_game_state,
    new_game,
    has_save,
    format_state_summary,
)
from engine.memory_manager import MemoryManager
from engine.script_loader import load_chapter, load_npcs
from engine.i18n import t, get_current_language
from engine.turtle_soup_core import process_question_core, ensure_lateral_progress


def _print_block(text: str) -> None:
    print()
    print("-" * 50)
    print(text)
    print("-" * 50)
    print()


def _msg(key: str, **kwargs) -> str:
    return t(key, get_current_language(), **kwargs)


def _print_help() -> None:
    print(_msg("cmd.help.quit"))
    print(_msg("cmd.help.state"))
    print(_msg("cmd.help.save"))
    print(_msg("cmd.help.gates"))
    print(_msg("cmd.help.help"))


def _format_gate_status(chapter_data: dict, gates_unlocked: dict, chapter_id: str) -> str:
    gates = chapter_data.get("chapter", {}).get("gates", [])
    if not gates:
        return _msg("turtle.gate_status.no_gate")

    unlocked_map = gates_unlocked.get(chapter_id, {})
    lines = []
    for gate in gates:
        gid = gate.get("id", "unknown")
        status = (
            _msg("turtle.gate_status.unlocked")
            if unlocked_map.get(gid, False)
            else _msg("turtle.gate_status.locked")
        )
        role = (
            _msg("turtle.gate_status.main_gate")
            if gate.get("required", False)
            else _msg("turtle.gate_status.sub_gate")
        )
        lines.append(f"- {gid} ({role}): {status}")
    return "\n".join(lines)


def _format_audit_entries(continue_decisions: list[dict]) -> str:
    lines = [_msg("turtle.audit.init_line")]
    for item in continue_decisions:
        day = item.get("day", "unknown")
        if item.get("chose_continue", False):
            lines.append(_msg("turtle.audit.access_gained", day=day))
        else:
            lines.append(_msg("turtle.audit.access_stopped", day=day))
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


def _handle_corrupted_save(
    path: str,
    error: Exception,
    save_path: str,
    story_data: dict,
    last_loaded_state: dict | None = None,
) -> dict | None:
    """海龟汤模式下处理损坏存档：备份 -> 上次成功状态 -> 新游戏。"""
    _ = (path, story_data)
    print(_msg("system.corrupted_save", error=str(error)))
    print(_msg("system.restore_backup_prompt"), end="")
    choice = input().strip().lower()
    if choice == "y":
        try:
            restored = load_game_state(f"{save_path}.bak")
            print(_msg("system.restore_backup_ok"))
            return restored
        except Exception:  # noqa: BLE001 - 继续降级到上次成功状态/新游戏
            print(_msg("system.corrupted_backup"))
            print(_msg("system.restore_backup_fail"))

    if last_loaded_state is not None:
        return copy.deepcopy(last_loaded_state)

    print(_msg("system.start_new_after_corrupt"))
    return None


def _run_finale(chapter_data: dict, progress: dict) -> None:
    chapter = chapter_data.get("chapter", {})
    _print_block(chapter.get("soup_text", ""))

    audit_template = chapter.get("audit_template", "{audit_entries}")
    audit_entries = _format_audit_entries(progress.get("continue_decisions", []))
    _print_block(audit_template.format(audit_entries=audit_entries))

    choices = chapter.get("choices", {})
    print(_msg("prompt.final_choice_hint"))
    while True:
        choice_raw = input(_msg("prompt.final_choice"))
        choice_key = _resolve_final_choice(choice_raw)
        if choice_key in choices:
            break
        print(_msg("system.choose_left_right"))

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
    language: str = "zh-Hans",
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
    last_loaded_state: dict | None = None

    if has_save(save_path):
        print(_msg("system.load_found"), end="")
        choice = input().strip().lower()
        if choice == "y":
            try:
                game_state = load_game_state_safe(
                    save_path,
                    fallback_path=save_path + ".bak",
                    on_error=lambda p, e: _handle_corrupted_save(
                        p,
                        e,
                        save_path,
                        story_data,
                        last_loaded_state,
                    ),
                )
                if game_state is None:
                    game_state = new_game(story_data)
                    game_state["world"]["current_chapter"] = entry_chapter
                    memory_manager.reset()
                    print(_msg("system.new_game"))
                else:
                    last_loaded_state = copy.deepcopy(game_state)
                    memory_manager.load()
                    print(_msg("system.load_ok"))
            except GameStateLoadError as err:
                print(_msg("system.corrupted_save", error=str(err)))
                game_state = new_game(story_data)
                game_state["world"]["current_chapter"] = entry_chapter
                memory_manager.reset()
                print(_msg("system.start_new_after_corrupt"))
        else:
            game_state = new_game(story_data)
            game_state["world"]["current_chapter"] = entry_chapter
            memory_manager.reset()
            print(_msg("system.new_game"))
    else:
        game_state = new_game(story_data)
        game_state["world"]["current_chapter"] = entry_chapter
        memory_manager.reset()
        print(_msg("system.new_game"))

    progress = game_state.setdefault("progress", {})
    ensure_lateral_progress(progress)
    progress["ui_language"] = language

    all_npcs = load_npcs(module_dir=module_dir, lang=language)

    if opening_text:
        _print_block(opening_text)

    current_chapter_id = game_state.get("world", {}).get("current_chapter", entry_chapter)
    chapter_data = load_chapter(current_chapter_id, module_dir=module_dir, lang=language)
    _inject_npc_summary(chapter_data, all_npcs)

    if not chapter_data.get("chapter", {}).get("is_finale", False):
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
            print(_msg("turtle.game_over"))
            return

        try:
            player_input = input(_msg("prompt.question_turtle")).strip()
        except (EOFError, KeyboardInterrupt):
            print("\n" + _msg("system.interrupted"))
            save_game_state(game_state, save_path)
            memory_manager.save()
            return
        except (UnicodeDecodeError, OSError):
            print(_msg("system.input_invalid"))
            continue

        if not player_input:
            continue
        player_input = player_input.replace("❓ 你的问题 >", "").replace("❓ 你的问题 > ", "").strip()
        if not player_input or len(player_input) < 2:
            continue

        if player_input.startswith("/"):
            cmd = player_input.lower()
            if cmd == "/quit":
                save_game_state(game_state, save_path)
                memory_manager.save()
                print(_msg("system.save_bye"))
                return
            if cmd == "/save":
                save_game_state(game_state, save_path)
                memory_manager.save()
                print(_msg("system.save_ok"))
                continue
            if cmd == "/state":
                print("\n" + format_state_summary(game_state, lang=language) + "\n")
                continue
            if cmd == "/gates":
                print("\n" + _format_gate_status(chapter_data, progress.get("gates_unlocked", {}), current_chapter_id) + "\n")
                continue
            if cmd == "/help":
                _print_help()
                continue
            print(_msg("system.unknown_cmd", cmd=player_input))
            continue

        core = process_question_core(
            player_question=player_input,
            chapter_data=chapter_data,
            progress=progress,
            story_truth=story_truth,
            memory_manager=memory_manager,
            language=language,
            temperature=0.2,
            max_retries=config.get("game", {}).get("max_retries", 3),
        )

        narration = core["narration"]
        if narration:
            print(f"\n    {narration}")
        print("\n" + _msg("turtle.answer_wrap", answer=core["answer_text"]) + "\n")

        if core["newly_unlocked"]:
            print(_msg("turtle.gate_unlocked", gate_id=core["gate_triggered"]))

        if core["hint"]:
            print(f"\n    ——{core['hint']}\n")

        if core["chapter_clearable"]:
            transition = chapter.get("transition", {})
            if transition.get("ask_continue", False):
                prompt = transition.get("continue_prompt", _msg("prompt.continue_default"))
                print(prompt)
                decision = input(_msg("prompt.decision_turtle")).strip()
                _YES_WORDS = {"是", "继续", "深入", "yes", "y", "继续深入", "好", "确认", "进"}
                chose_continue = any(w in decision for w in _YES_WORDS) if decision else False
                progress.setdefault("continue_decisions", []).append(
                    {"day": current_chapter_id, "chose_continue": chose_continue}
                )
                if not chose_continue:
                    print(_msg("turtle.stop_decision"))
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
            chapter_data = load_chapter(next_chapter, module_dir=module_dir, lang=language)
            _inject_npc_summary(chapter_data, all_npcs)
            progress.setdefault("chapter_miss_streak", {})[next_chapter] = 0
            progress.setdefault("chapter_echo_index", {})[next_chapter] = 0
            progress.setdefault("chapter_question_count", {})[next_chapter] = 0

            if not chapter_data.get("chapter", {}).get("is_finale", False):
                _print_block(chapter_data.get("chapter", {}).get("soup_text", ""))

        if memory_manager.should_compress(progress.get("turn_count", 0)):
            memory_manager.compress_recent(use_llm=True, lang=get_current_language())

        save_game_state(game_state, save_path)
        memory_manager.save()
