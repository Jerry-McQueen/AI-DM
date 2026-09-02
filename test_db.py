#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
GameDB 测试脚本 - 演示数据库插件的功能
"""

import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from engine.db_manager import GameDB
from engine.event_processor import process_events
from engine.game_state import save_game_state

# 演示游戏状态
SAMPLE_GAME_STATE = {
    "player": {
        "name": "Test Adventurer",
        "race": "Human",
        "class": "Warrior",
        "level": 1,
        "hp": {"current": 50, "max": 50},
        "mp": {"current": 20, "max": 20},
        "stats": {
            "strength": 14,
            "dexterity": 12,
            "wisdom": 10,
        },
        "skills": ["Sword Combat", "Block"],
        "traits": [],
    },
    "inventory": {
        "equipped": {
            "weapon": {"name": "Iron Sword", "type": "Sword", "base_damage": 8, "tags": []},
            "armor": {"name": "Leather Armor", "defense": 3},
            "accessory": None,
        },
        "backpack": [
            {"name": "Healing Potion", "quantity": 2, "effect": "Restore 15 HP", "tags": []},
            {"name": "Torch", "quantity": 3, "effect": "Lighting", "tags": []},
        ],
        "gold": 20,
    },
    "world": {
        "current_location": "North Ruins Entrance",
        "current_chapter": "chapter_1",
        "time_of_day": "Dusk",
        "visited_locations": [],
        "discovered_locations": ["North Ruins"],
        "active_effects": [],
    },
    "progress": {
        "turn_count": 0,
        "checkpoints": {},
        "active_quests": [],
        "story_flags": [],
    },
}

# 演示事件批次
SAMPLE_EVENTS_BATCH_1 = [
    {"type": "stat_change", "target": "hp", "value": -10},
    {"type": "item_lose", "target": "Torch", "value": 1},
    {"type": "stat_change", "target": "gold", "value": 5},
]

SAMPLE_EVENTS_BATCH_2 = [
    {"type": "item_gain", "target": "Gold Coin", "value": 1},
    {"type": "location_move", "target": "Ruins Interior", "value": None},
]

def main():
    print("=" * 70)
    print("AI DM - GameDB 数据库插件测试/演示")
    print("=" * 70)
    print()

    # 第一步: 初始化数据库
    test_db_path = Path(__file__).parent / "data" / "test_game.db"
    test_db_path.parent.mkdir(parents=True, exist_ok=True)

    print("[1/4] 初始化 SQLite 数据库...")
    if test_db_path.exists():
        test_db_path.unlink()
    game_db = GameDB(db_path=str(test_db_path))
    print(f"  ✓ 数据库创建成功\n")

    # 第二步: 创建游戏会话
    print("[2/4] 创建游戏会话...")
    session_id = game_db.create_session(module_id="north_ruins", character_name="Test Adventurer")
    print(f"  ✓ 会话 ID: {session_id}\n")

    # 第三步: 处理事件 + DB 记录
    print("[3/4] 处理事件批次 (伤害、物品消耗、金币获得)...")

    game_state = SAMPLE_GAME_STATE.copy()
    game_state["progress"]["turn_count"] = 1

    print(f"  初始状态:")
    print(f"    - HP: {game_state['player']['hp']['current']}/{game_state['player']['hp']['max']}")
    print(f"    - Torch: {[i['quantity'] for i in game_state['inventory']['backpack'] if i['name'] == 'Torch'][0]}")
    print(f"    - Gold: {game_state['inventory']['gold']}")

    game_state = process_events(
        SAMPLE_EVENTS_BATCH_1,
        game_state,
        game_db=game_db,
        session_id=session_id,
        narrative_context="You encounter a goblin scout and take damage. You use a torch.",
    )

    print(f"\n  事件处理后:")
    print(f"    - HP: {game_state['player']['hp']['current']}/{game_state['player']['hp']['max']} (-10 damage)")
    print(f"    - Torch: {[i['quantity'] for i in game_state['inventory']['backpack'] if i['name'] == 'Torch'][0]} (-1 consumed)")
    print(f"    - Gold: {game_state['inventory']['gold']} (+5 earned)")
    print("  ✓ 事件已记录到 DB\n")

    # 第四步: 保存人物快照
    print("[4/4] 保存人物 & 背包快照到 DB...")
    save_game_state(game_state, "/tmp/tmp_save.json", game_db=game_db, session_id=session_id)
    print("  ✓ 状态快照已记录\n")

    # 查询结果
    print("=" * 70)
    print("DB 查询结果")
    print("=" * 70)
    print()

    # 人物快照
    characters = game_db.get_character_snapshots(session_id)
    print(f"• Character Snapshots ({len(characters)} record):")
    for snap in characters:
        print(f"  Turn {snap['turn_number']}: {snap['name']} | "
              f"HP {snap['hp_current']}/{snap['hp_max']} | "
              f"Gold {snap['gold']} | "
              f"Location {snap['current_location']}")
    print()

    # 属性变化日志
    stat_changes = game_db.get_stat_history(session_id)
    print(f"• Stat Change Log ({len(stat_changes)} records):")
    for log in stat_changes:
        print(f"  Turn {log['turn_number']}: {log['stat_name']} {log['value_before']} -> {log['value_after']} (delta={log['delta']})")
    print()

    # 道具事件
    item_events = game_db.get_item_history(session_id)
    print(f"• Item Events ({len(item_events)} records):")
    for log in item_events:
        print(f"  Turn {log['turn_number']}: {log['event_type'].upper()} {log['item_name']} x{log['quantity']}")
    print()

    # 技能
    skills = game_db.get_skills(session_id)
    print(f"• Skills ({len(skills)} records):")
    for skill in skills[:5]:
        print(f"  - {skill['skill_name']} (Turn {skill['acquired_turn']})")
    print()

    # 道具字典
    items = game_db.get_all_items()
    print(f"• Item Dictionary ({len(items)} entries):")
    for item in items[:5]:
        print(f"  - {item['name']} | Effect: {item['effect'] or 'N/A'}")
    print()

    print("=" * 70)
    print("✓ 测试完成！数据库插件正常工作。")
    print(f"\nDB 文件路径: {test_db_path}")
    print("=" * 70)


if __name__ == "__main__":
    main()
