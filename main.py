"""
AI Dungeon Master — 主程序入口。
根据模组 manifest 中的 game_mode 分发到 RPG 或海龟汤流程。
"""

import os
import sys
import yaml

# 让所有模块都能正确导入
PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, PROJECT_DIR)


# 从 .env 文件加载环境变量（简易实现，不依赖 python-dotenv）
def _load_dotenv():
    env_path = os.path.join(PROJECT_DIR, ".env")
    if os.path.exists(env_path):
        with open(env_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    key, _, value = line.partition("=")
                    os.environ.setdefault(key.strip(), value.strip())


_load_dotenv()

from engine.game_state import (
    load_game_state,
    save_game_state,
    new_game,
    has_save,
    format_state_summary,
)
from engine.script_loader import (
    set_active_module,
    load_manifest,
    load_story,
    load_chapter,
    load_npcs,
)
from engine.dm_agent import generate
from engine.event_processor import process_events, register_known_npcs
from engine.memory_manager import MemoryManager
from engine.checkpoint import maybe_trigger_checkpoint
from engine.turtle_soup_loop import run_lateral_thinking


def load_config() -> dict:
    config_path = os.path.join(PROJECT_DIR, "config.yaml")
    with open(config_path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def check_redlines(narrative: str, chapter_data: dict) -> bool:
    """检查叙事中是否包含红线关键词。返回 True 表示通过。"""
    keywords = chapter_data.get("chapter", {}).get("redline_keywords", [])
    for kw in keywords:
        if kw in narrative:
            print(f"[红线检查] 检测到违规关键词「{kw}」，请求重新生成。")
            return False
    return True


def print_banner(game_mode: str, module_name: str) -> None:
    print("=" * 60)
    if game_mode == "lateral_thinking":
        print(f"       🐢  海龟汤：{module_name}  🐢")
    else:
        print("       ⚔  AI Dungeon Master  ⚔")
    print("=" * 60)
    if game_mode == "lateral_thinking":
        print("  提出问题来推理真相。")
        print("  特殊命令:")
        print("    /quit   - 退出游戏")
        print("    /save   - 手动保存")
        print("    /gates  - 查看 Gate 解锁进度")
        print("    /help   - 显示帮助")
    else:
        print("  输入你的行动来探索这个世界。")
        print("  特殊命令:")
        print("    /quit    - 退出游戏")
        print("    /new     - 重新开始")
        print("    /state   - 查看当前状态")
        print("    /save    - 手动保存")
        print("    /history - 查看近期对话")
        print("    /help    - 显示帮助")
    print("=" * 60)
    print()


def print_narrative(text: str) -> None:
    print()
    print("-" * 50)
    print(text)
    print("-" * 50)
    print()


def _run_rpg(
    config: dict,
    manifest: dict,
    story_data: dict,
    all_npcs: dict,
    save_path: str,
    memory_file: str,
) -> None:
    """运行现有 RPG 模式主循环。"""
    module_info = manifest.get("module", {})
    entry_chapter = module_info.get("entry_chapter", "chapter_1")

    temperature = config.get("llm", {}).get("temperature", 0.8)
    checkpoint_temperature = config.get("llm", {}).get("temperature_checkpoint", 0.2)
    max_memory_turns = config.get("game", {}).get("short_term_memory_turns", 10)
    checkpoint_conf_threshold = config.get("game", {}).get("checkpoint_confidence_threshold", 0.6)
    max_retries = config.get("game", {}).get("max_retries", 3)
    summary_trigger_turns = config.get("memory", {}).get("summary_trigger_turns", 8)
    summary_min_turns = config.get("memory", {}).get("summary_min_turns", 4)
    summary_context_items = config.get("memory", {}).get("summary_context_items", 3)

    memory_manager = MemoryManager(
        memory_file=memory_file,
        max_short_term_turns=max_memory_turns,
        summary_trigger_turns=summary_trigger_turns,
        summary_min_turns=summary_min_turns,
    )
    is_new_game = False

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
            is_new_game = True
            print("[系统] 开始新游戏。")
    else:
        game_state = new_game(story_data)
        game_state["world"]["current_chapter"] = entry_chapter
        memory_manager.reset()
        is_new_game = True
        print("[系统] 开始新游戏。")

    # 加载当前章节
    if is_new_game:
        current_chapter = entry_chapter
    else:
        current_chapter = game_state["world"].get("current_chapter", entry_chapter)
    chapter_data = load_chapter(current_chapter)

    # 打印开场描述
    chapter_info = chapter_data.get("chapter", {})
    opening = (
        f"📍 {chapter_info.get('name', '未知之地')}\n\n"
        f"{chapter_info.get('setting', '')}\n\n"
        f"时间是{chapter_info.get('time_of_day', '不明')}，"
        f"空气中充满了{chapter_info.get('atmosphere', '未知')}的气息。\n\n"
        f"你的冒险开始了——你要做什么？"
    )
    print_narrative(opening)

    # 保存初始状态
    save_game_state(game_state, save_path)
    memory_manager.save()

    # 主游戏循环
    while True:
        try:
            player_input = input("🎮 你的行动 > ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\n[系统] 游戏中断，正在保存...")
            save_game_state(game_state, save_path)
            memory_manager.save()
            break
        except (UnicodeDecodeError, OSError):
            print("[系统] 输入包含无法解析的字符，请重新输入。")
            continue

        if not player_input or len(player_input) < 2:
            continue

        player_input = player_input.replace("🎮 你的行动 >", "").replace("🎮 你的行动 > ", "").strip()
        if not player_input or len(player_input) < 2:
            continue

        # 特殊命令
        if player_input.startswith("/"):
            cmd = player_input.lower()
            if cmd == "/quit":
                save_game_state(game_state, save_path)
                memory_manager.save()
                print("[系统] 游戏已保存。再见，冒险者！")
                break
            elif cmd == "/state":
                print("\n" + format_state_summary(game_state) + "\n")
                continue
            elif cmd == "/save":
                save_game_state(game_state, save_path)
                memory_manager.save()
                print("[系统] 游戏已保存。")
                continue
            elif cmd == "/new":
                print("[系统] 确认开始新游戏？当前存档将被覆盖。(y/n): ", end="")
                confirm = input().strip().lower()
                if confirm == "y":
                    game_state = new_game(story_data)
                    game_state["world"]["current_chapter"] = entry_chapter
                    memory_manager.reset()
                    chapter_data = load_chapter(entry_chapter)
                    chapter_info = chapter_data.get("chapter", {})
                    opening = (
                        f"📍 {chapter_info.get('name', '未知之地')}\n\n"
                        f"{chapter_info.get('setting', '')}\n\n"
                        f"时间是{chapter_info.get('time_of_day', '不明')}，"
                        f"空气中充满了{chapter_info.get('atmosphere', '未知')}的气息。\n\n"
                        f"你的冒险开始了——你要做什么？"
                    )
                    save_game_state(game_state, save_path)
                    memory_manager.save()
                    print("[系统] 新游戏已开始。")
                    print_narrative(opening)
                else:
                    print("[系统] 已取消。")
                continue
            elif cmd == "/help":
                print("  /quit    - 退出游戏")
                print("  /new     - 重新开始（覆盖存档）")
                print("  /state   - 查看当前状态")
                print("  /save    - 手动保存")
                print("  /history - 查看近期对话")
                print("  /help    - 显示帮助")
                continue
            elif cmd == "/history":
                for i, entry in enumerate(memory_manager.get_short_term()):
                    print(f"  [{i+1}] 玩家: {entry['player_input'][:50]}...")
                continue
            else:
                print(f"[系统] 未知命令: {player_input}")
                continue

        # 调用 DM Agent
        print("[DM 思考中...]")

        narrative, events = generate(
            player_input=player_input,
            game_state=game_state,
            chapter_data=chapter_data,
            all_npcs=all_npcs,
            conversation_history=memory_manager.get_short_term(),
            summary_memory=memory_manager.get_summary_text(summary_context_items),
            temperature=temperature,
            max_retries=max_retries,
        )

        # 红线检查
        if not check_redlines(narrative, chapter_data):
            narrative, events = generate(
                player_input=player_input,
                game_state=game_state,
                chapter_data=chapter_data,
                all_npcs=all_npcs,
                conversation_history=memory_manager.get_short_term(),
                summary_memory=memory_manager.get_summary_text(summary_context_items),
                temperature=max(0.3, temperature - 0.3),
                max_retries=max_retries,
            )

        # 处理事件，更新状态
        if events:
            game_state = process_events(events, game_state)
            event_summary = ", ".join(
                f"{e['type']}({e['target']})" for e in events
            )
            print(f"[事件] {event_summary}")
        else:
            game_state["progress"]["turn_count"] += 1

        # checkpoint 判定与章节分流
        pending_history = memory_manager.get_short_term() + [
            {"player_input": player_input, "dm_response": narrative}
        ]
        game_state, cp_result = maybe_trigger_checkpoint(
            game_state=game_state,
            chapter_data=chapter_data,
            recent_history=pending_history,
            summary_text=memory_manager.get_summary_text(summary_context_items),
            confidence_threshold=checkpoint_conf_threshold,
            temperature=checkpoint_temperature,
        )
        original_narrative = narrative
        if cp_result:
            print(
                f"[Checkpoint] {cp_result['checkpoint_id']} -> {cp_result['state']} "
                f"(confidence={cp_result['confidence']:.2f})"
            )
            if cp_result.get("consequence"):
                narrative = f"{narrative}\n\n【剧情推进】{cp_result['consequence']}"
            if cp_result.get("next_chapter"):
                try:
                    chapter_data = load_chapter(cp_result["next_chapter"])
                    print(f"[系统] 进入新章节: {chapter_data.get('chapter', {}).get('name', cp_result['next_chapter'])}")
                except FileNotFoundError:
                    print(f"[系统] 章节 {cp_result['next_chapter']} 尚未编写，继续当前章节。")
                    game_state["world"]["current_chapter"] = current_chapter

        # 输出叙事
        print_narrative(narrative)

        # 更新记忆（即时记忆 + 定期摘要压缩）
        memory_manager.add_turn(player_input=player_input, dm_response=original_narrative)
        if memory_manager.should_compress(game_state["progress"]["turn_count"]):
            compressed = memory_manager.compress_recent(use_llm=True)
            if compressed:
                print("[记忆] 已压缩历史记忆。")

        # 自动保存
        save_game_state(game_state, save_path)
        memory_manager.save()


def main() -> None:
    config = load_config()
    active_module = config.get("active_module", "北境废墟")

    module_dir = os.path.join(PROJECT_DIR, "modules", active_module)
    if not os.path.isdir(module_dir):
        raise RuntimeError(f"模组目录不存在: {module_dir}")

    set_active_module(module_dir)
    manifest = load_manifest(module_dir)
    module_info = manifest.get("module", {})
    module_id = module_info.get("id", active_module)
    module_name = module_info.get("name", active_module)
    game_mode = module_info.get("game_mode", "rpg")

    story_data = load_story()

    save_root = os.path.join(PROJECT_DIR, "data", "saves", module_id)
    save_path = os.path.join(save_root, "save_game.json")
    memory_file = os.path.join(save_root, "session_memory.json")

    print_banner(game_mode=game_mode, module_name=module_name)

    if game_mode == "lateral_thinking":
        run_lateral_thinking(
            config=config,
            manifest=manifest,
            story_data=story_data,
            module_dir=module_dir,
            save_path=save_path,
            memory_file=memory_file,
        )
        return

    all_npcs = load_npcs()
    register_known_npcs(set(all_npcs.keys()))
    _run_rpg(
        config=config,
        manifest=manifest,
        story_data=story_data,
        all_npcs=all_npcs,
        save_path=save_path,
        memory_file=memory_file,
    )


if __name__ == "__main__":
    main()
