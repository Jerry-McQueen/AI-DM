"""
AI Dungeon Master — 主程序入口。
命令行对话循环：加载剧本 → 初始化状态 → 玩家输入 → DM 生成 → 事件处理 → 循环。
"""

import os
import sys
import json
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
    load_game_state, save_game_state, new_game, has_save, format_state_summary,
)
from engine.script_loader import load_story, load_chapter, load_npcs
from engine.dm_agent import generate
from engine.event_processor import process_events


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


def print_banner():
    print("=" * 60)
    print("       ⚔  AI Dungeon Master  ⚔")
    print("=" * 60)
    print("  输入你的行动来探索这个世界。")
    print("  特殊命令:")
    print("    /quit   - 退出游戏")
    print("    /state  - 查看当前状态")
    print("    /save   - 手动保存")
    print("    /help   - 显示帮助")
    print("=" * 60)
    print()


def print_narrative(text: str):
    print()
    print("-" * 50)
    print(text)
    print("-" * 50)
    print()


def main():
    print_banner()

    config = load_config()
    temperature = config.get("llm", {}).get("temperature", 0.8)
    max_memory_turns = config.get("game", {}).get("short_term_memory_turns", 10)
    max_retries = config.get("game", {}).get("max_retries", 3)

    # 加载剧本数据
    story_data = load_story()
    all_npcs = load_npcs()

    # 初始化或加载游戏状态
    save_path = os.path.join(PROJECT_DIR, "data", "save_game.json")
    if has_save(save_path):
        print("[系统] 发现已有存档，是否继续？(y/n): ", end="")
        choice = input().strip().lower()
        if choice == "y":
            game_state = load_game_state(save_path)
            print("[系统] 存档加载成功。")
        else:
            game_state = new_game()
            print("[系统] 开始新游戏。")
    else:
        game_state = new_game()
        print("[系统] 开始新游戏。")

    # 加载当前章节
    current_chapter = game_state["world"]["current_chapter"]
    chapter_data = load_chapter(current_chapter)

    # 对话历史（即时记忆）
    conversation_history: list[dict] = []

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

    # 主游戏循环
    while True:
        try:
            player_input = input("🎮 你的行动 > ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\n[系统] 游戏中断，正在保存...")
            save_game_state(game_state, save_path)
            break

        if not player_input:
            continue

        # 特殊命令
        if player_input.startswith("/"):
            cmd = player_input.lower()
            if cmd == "/quit":
                save_game_state(game_state, save_path)
                print("[系统] 游戏已保存。再见，冒险者！")
                break
            elif cmd == "/state":
                print("\n" + format_state_summary(game_state) + "\n")
                continue
            elif cmd == "/save":
                save_game_state(game_state, save_path)
                print("[系统] 游戏已保存。")
                continue
            elif cmd == "/help":
                print("  /quit  - 退出游戏")
                print("  /state - 查看当前状态")
                print("  /save  - 手动保存")
                print("  /help  - 显示帮助")
                continue
            elif cmd == "/history":
                for i, entry in enumerate(conversation_history):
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
            conversation_history=conversation_history,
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
                conversation_history=conversation_history,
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

        # 输出叙事
        print_narrative(narrative)

        # 更新对话历史（即时记忆，保留最近 N 轮）
        conversation_history.append({
            "player_input": player_input,
            "dm_response": narrative,
        })
        if len(conversation_history) > max_memory_turns:
            conversation_history = conversation_history[-max_memory_turns:]

        # 自动保存
        save_game_state(game_state, save_path)


if __name__ == "__main__":
    main()
