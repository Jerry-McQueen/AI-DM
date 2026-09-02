"""B4 测试：character_snapshots 唯一约束修复 + 存量库迁移。"""

import os
import sqlite3
import tempfile
import unittest

from engine.db_manager import GameDB


def _unique_index_columns(conn, table):
    """返回表上所有唯一索引的列组合列表。"""
    out = []
    for row in conn.execute(f"PRAGMA index_list('{table}')"):
        if not row["unique"]:
            continue
        cols = [c["name"] for c in conn.execute(f"PRAGMA index_info('{row['name']}')")]
        out.append(cols)
    return out


def _state(player_name="冒险者", turn=0):
    return {
        "player": {"name": player_name, "race": "人类", "class": "战士", "level": 1,
                   "hp": {"current": 50, "max": 50}, "mp": {"current": 20, "max": 20},
                   "stats": {"strength": 14, "dexterity": 12, "wisdom": 10},
                   "skills": ["剑术"], "spells": [], "spell_slots": {}, "conditions": []},
        "inventory": {"equipped": {"weapon": {"name": "铁剑"}}, "backpack": [], "gold": 20},
        "world": {"current_location": "废墟", "current_chapter": "chapter_1"},
        "progress": {"turn_count": turn},
    }


class SnapshotSchemaTests(unittest.TestCase):
    def test_fresh_schema_no_player_unique(self):
        with tempfile.TemporaryDirectory() as td:
            db = GameDB(db_path=os.path.join(td, "g.db"))
            with db._conn() as conn:
                uniq_cols = _unique_index_columns(conn, "character_snapshots")
                # 不应有含 player_name 的唯一索引（旧版全局唯一）
                self.assertFalse(any("player_name" in cols for cols in uniq_cols))
                # 存在 (session_id, turn_number) 唯一索引
                self.assertTrue(any(
                    "session_id" in cols and "turn_number" in cols for cols in uniq_cols
                ), "应有 (session_id, turn_number) 唯一索引")

    def test_same_player_two_sessions(self):
        # 同角色在不同会话中保存快照，不应再报 UNIQUE 冲突
        with tempfile.TemporaryDirectory() as td:
            db = GameDB(db_path=os.path.join(td, "g.db"))
            s1 = db.create_session("north_ruins", "冒险者")
            s2 = db.create_session("north_ruins", "冒险者")
            db.save_character_snapshot(s1, _state(turn=0))
            db.save_character_snapshot(s2, _state(turn=0))  # 旧版此处会失败
            snap1 = db.get_character_snapshots(s1)
            snap2 = db.get_character_snapshots(s2)
            self.assertEqual(len(snap1), 1)
            self.assertEqual(len(snap2), 1)
            self.assertEqual(snap1[0]["player_name"], "冒险者")

    def test_same_session_same_turn_upsert(self):
        # 同会话同回合重复保存 → INSERT OR REPLACE 覆盖，不报错
        with tempfile.TemporaryDirectory() as td:
            db = GameDB(db_path=os.path.join(td, "g.db"))
            s1 = db.create_session("north_ruins", "冒险者")
            db.save_character_snapshot(s1, _state(turn=0))
            db.save_character_snapshot(s1, _state(turn=0))
            self.assertEqual(len(db.get_character_snapshots(s1)), 1)


class MigrationTests(unittest.TestCase):
    def test_migrates_old_schema(self):
        # 构造旧版 schema（player_name UNIQUE），验证启动时自动迁移且保留数据
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "old.db")
            # 旧版真实 schema：player_name 全局 UNIQUE，其余列与修复前一致
            old_schema = """
                CREATE TABLE sessions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    module_id TEXT NOT NULL,
                    character_name TEXT,
                    started_at TEXT DEFAULT (datetime('now','localtime')),
                    last_played TEXT DEFAULT (datetime('now','localtime'))
                );
                CREATE TABLE character_snapshots (
                    id               INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id       INTEGER NOT NULL,
                    turn_number      INTEGER NOT NULL,
                    name             TEXT,
                    player_name      TEXT UNIQUE,
                    race             TEXT,
                    class_           TEXT,
                    background       TEXT,
                    level            INTEGER,
                    hp               INTEGER,
                    max_hp           INTEGER,
                    ac               INTEGER,
                    strength         INTEGER,
                    dexterity        INTEGER,
                    constitution     INTEGER,
                    intelligence     INTEGER,
                    wisdom           INTEGER,
                    charisma         INTEGER,
                    skills           TEXT,
                    spells           TEXT,
                    spell_slots      TEXT,
                    conditions       TEXT,
                    gold             INTEGER,
                    current_location TEXT,
                    current_chapter  TEXT,
                    recorded_at      TEXT
                );
            """
            conn = sqlite3.connect(path)
            try:
                conn.executescript(old_schema)
                conn.execute("INSERT INTO sessions (id, module_id, character_name) VALUES (1, 'm', '冒险者')")
                conn.execute(
                    "INSERT INTO character_snapshots (session_id, turn_number, name, player_name, hp)"
                    " VALUES (1, 0, '冒险者', '冒险者', 50)"
                )
                conn.commit()
            finally:
                conn.close()
            db = GameDB(db_path=path)
            with db._conn() as conn:
                uniq_cols = _unique_index_columns(conn, "character_snapshots")
                self.assertFalse(any("player_name" in cols for cols in uniq_cols),
                                 "迁移后不应再有 player_name 唯一索引")
            snaps = db.get_character_snapshots(1)
            self.assertEqual(len(snaps), 1)
            self.assertEqual(snaps[0]["player_name"], "冒险者")  # 数据保留

            # 迁移后同角色可再开新会话
            s2 = db.create_session("m", "冒险者")
            db.save_character_snapshot(s2, _state(turn=0))
            self.assertEqual(len(db.get_character_snapshots(s2)), 1)


if __name__ == "__main__":
    unittest.main()
