"""
GameDB — SQLite 外挂数据库管理器。
记录人物数据、技能、道具（及其效果）、战斗与冒险中的数据变化。
所有接口均为可选外挂：若不传 game_db，原有逻辑不受影响。
"""

import sqlite3
import json
import os
from contextlib import contextmanager
from datetime import datetime

from engine.app_paths import data_dir
from engine.logger import get_logger

_logger = get_logger("db_manager")
DB_DEFAULT = os.path.join(data_dir(), "game.db")

# character_snapshots 独立 DDL（供 schema 创建与迁移重建复用）
_SNAPSHOT_TABLE_DDL = """
CREATE TABLE IF NOT EXISTS character_snapshots (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id       INTEGER NOT NULL REFERENCES sessions(id),
    turn_number      INTEGER NOT NULL,
    name             TEXT,
    player_name      TEXT,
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
    recorded_at      TEXT DEFAULT (datetime('now','localtime')),
    UNIQUE(session_id, turn_number)
);
"""

_SCHEMA = """
-- 游戏会话（每次新游戏 或 继续游戏 对应一条记录）
CREATE TABLE IF NOT EXISTS sessions (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    module_id     TEXT    NOT NULL,
    character_name TEXT,
    started_at    TEXT    DEFAULT (datetime('now','localtime')),
    last_played   TEXT    DEFAULT (datetime('now','localtime'))
);

-- 人物状态快照（每次保存时记录一帧，支持完整 D&D 5e 属性）
-- 唯一约束：每个会话每个回合一帧（player_name 不能全局唯一，否则同角色重开新局会冲突）
CREATE TABLE IF NOT EXISTS character_snapshots (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id       INTEGER NOT NULL REFERENCES sessions(id),
    turn_number      INTEGER NOT NULL,
    name             TEXT,
    player_name      TEXT,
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
    skills           TEXT,           -- JSON 格式存储技能列表
    spells           TEXT,           -- JSON 格式存储法术列表
    spell_slots      TEXT,           -- JSON 格式存储法术位
    conditions       TEXT,           -- JSON 格式存储状态条件
    gold             INTEGER,
    current_location TEXT,
    current_chapter  TEXT,
    recorded_at      TEXT DEFAULT (datetime('now','localtime')),
    UNIQUE(session_id, turn_number)
);

-- 技能记录（每个会话中玩家获得/持有的技能）
CREATE TABLE IF NOT EXISTS skills (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id   INTEGER NOT NULL REFERENCES sessions(id),
    skill_name   TEXT    NOT NULL,
    acquired_turn INTEGER,
    acquired_at  TEXT    DEFAULT (datetime('now','localtime')),
    UNIQUE(session_id, skill_name)
);

-- 道具字典（去重存储，含效果与标签）
CREATE TABLE IF NOT EXISTS items (
    id     INTEGER PRIMARY KEY AUTOINCREMENT,
    name   TEXT    NOT NULL UNIQUE,
    effect TEXT,
    tags   TEXT    -- JSON 数组
);

-- 背包快照（每次保存时记录当前背包与装备）
CREATE TABLE IF NOT EXISTS inventory_snapshots (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id   INTEGER NOT NULL REFERENCES sessions(id),
    turn_number  INTEGER NOT NULL,
    item_name    TEXT    NOT NULL,
    quantity     INTEGER NOT NULL DEFAULT 1,
    effect       TEXT,
    slot         TEXT,   -- 'backpack' / 'weapon' / 'armor' / 'accessory'
    recorded_at  TEXT    DEFAULT (datetime('now','localtime'))
);

-- 属性变化日志（每次 stat_change 事件）
CREATE TABLE IF NOT EXISTS stat_change_log (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id   INTEGER NOT NULL REFERENCES sessions(id),
    turn_number  INTEGER NOT NULL,
    stat_name    TEXT    NOT NULL,  -- hp / mp / gold / strength / dexterity / wisdom
    delta        INTEGER NOT NULL,
    value_before INTEGER,
    value_after  INTEGER,
    context      TEXT,              -- 触发该变化的叙事片段（前200字）
    occurred_at  TEXT    DEFAULT (datetime('now','localtime'))
);

-- 道具事件日志（item_gain / item_lose）
CREATE TABLE IF NOT EXISTS item_event_log (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id   INTEGER NOT NULL REFERENCES sessions(id),
    turn_number  INTEGER NOT NULL,
    event_type   TEXT    NOT NULL,  -- 'gain' / 'lose'
    item_name    TEXT    NOT NULL,
    quantity     INTEGER NOT NULL DEFAULT 1,
    context      TEXT,
    occurred_at  TEXT    DEFAULT (datetime('now','localtime'))
);

-- 冒险事件日志（位置移动、NPC 状态/关系变化、剧情标记、Checkpoint）
CREATE TABLE IF NOT EXISTS adventure_log (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id   INTEGER NOT NULL REFERENCES sessions(id),
    turn_number  INTEGER NOT NULL,
    event_type   TEXT    NOT NULL,  -- location_move / npc_status / relationship / flag_add / checkpoint
    target       TEXT,
    value        TEXT,
    context      TEXT,
    occurred_at  TEXT    DEFAULT (datetime('now','localtime'))
);

-- NPC 数据库（存储 NPC 基础信息）
CREATE TABLE IF NOT EXISTS npcs (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id    INTEGER NOT NULL REFERENCES sessions(id),
    npc_name      TEXT    NOT NULL,
    role          TEXT,
    description   TEXT,
    faction       TEXT,
    base_attitude TEXT,
    UNIQUE(session_id, npc_name)
);

-- NPC 属性快照（每次保存时记录 NPC 状态，类似人物快照，支持完整 D&D 5e 属性）
CREATE TABLE IF NOT EXISTS npc_attributes (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id       INTEGER NOT NULL REFERENCES sessions(id),
    turn_number      INTEGER NOT NULL,
    npc_name         TEXT    NOT NULL,
    npc_id           TEXT,           -- 唯一 NPC 标识（可选）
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
    skills           TEXT,           -- JSON 格式存储技能列表
    spells           TEXT,           -- JSON 格式存储法术列表
    spell_slots      TEXT,           -- JSON 格式存储法术位
    conditions       TEXT,           -- JSON 格式存储状态条件
    status           TEXT,           -- alive / dead / injured / fled / etc
    current_location TEXT,
    attitude         TEXT,           -- friendly / neutral / hostile / etc
    recorded_at      TEXT    DEFAULT (datetime('now','localtime'))
);

-- NPC 属性变化日志（每次 NPC 属性变化时记录）
CREATE TABLE IF NOT EXISTS npc_stat_change_log (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id   INTEGER NOT NULL REFERENCES sessions(id),
    turn_number  INTEGER NOT NULL,
    npc_name     TEXT    NOT NULL,
    stat_name    TEXT    NOT NULL,  -- hp / mp / strength / dexterity / wisdom / status / attitude
    delta        INTEGER,
    value_before TEXT,
    value_after  TEXT,
    context      TEXT,
    occurred_at  TEXT    DEFAULT (datetime('now','localtime'))
);

-- NPC 关系变化日志（NPC 与玩家或其他 NPC 的关系变化）
CREATE TABLE IF NOT EXISTS npc_relationship_log (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id   INTEGER NOT NULL REFERENCES sessions(id),
    turn_number  INTEGER NOT NULL,
    npc_name     TEXT    NOT NULL,
    relationship_with TEXT,  -- '玩家' 或其他 NPC 名
    old_attitude TEXT,
    new_attitude TEXT,
    context      TEXT,
    occurred_at  TEXT    DEFAULT (datetime('now','localtime'))
);
"""


def _has_player_name_unique(conn) -> bool:
    """检测 character_snapshots 是否仍是旧版：存在包含 player_name 列的唯一索引。"""
    for row in conn.execute("PRAGMA index_list('character_snapshots')"):
        if not row["unique"]:
            continue
        cols = [r["name"] for r in conn.execute(f"PRAGMA index_info('{row['name']}')")]
        if "player_name" in cols:
            return True
    return False


class GameDB:
    """SQLite 游戏数据库。外挂式，不影响原有逻辑。"""

    def __init__(self, db_path: str = DB_DEFAULT):
        self.db_path = db_path
        os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
        self._init_schema()
        self._migrate_snapshot_schema()

    # ------------------------------------------------------------------
    # 内部工具
    # ------------------------------------------------------------------

    @contextmanager
    def _conn(self):
        """数据库连接上下文管理器：with 块退出时提交并关闭连接。

        注意：原生 sqlite3 连接作为上下文管理器只 commit/rollback、不 close，
        在 Windows 上会因连接未释放导致文件锁（WinError 32）。此处显式关闭。
        """
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._conn() as conn:
            conn.executescript(_SCHEMA)

    def _migrate_snapshot_schema(self) -> None:
        """迁移旧版 character_snapshots：player_name 唯一 → (session_id, turn_number) 唯一。

        旧库检测：存在包含 player_name 列的唯一索引（旧版全局唯一）。
        迁移保留全部数据。
        """
        try:
            with self._conn() as conn:
                has_old_unique = _has_player_name_unique(conn)
                if not has_old_unique:
                    return
                conn.execute("ALTER TABLE character_snapshots RENAME TO character_snapshots_old")
                conn.executescript(_SNAPSHOT_TABLE_DDL)
                conn.execute(
                    """
                    INSERT OR REPLACE INTO character_snapshots
                      (session_id, turn_number, name, player_name, race, class_, background,
                       level, hp, max_hp, ac, strength, dexterity, constitution, intelligence,
                       wisdom, charisma, skills, spells, spell_slots, conditions, gold,
                       current_location, current_chapter, recorded_at)
                    SELECT session_id, turn_number, name, player_name, race, class_, background,
                       level, hp, max_hp, ac, strength, dexterity, constitution, intelligence,
                       wisdom, charisma, skills, spells, spell_slots, conditions, gold,
                       current_location, current_chapter, recorded_at
                    FROM character_snapshots_old
                    """
                )
                conn.execute("DROP TABLE character_snapshots_old")
                _logger.info("character_snapshots 已迁移：player_name 唯一 → (session_id, turn_number) 唯一")
        except Exception as exc:  # noqa: BLE001 - 迁移失败不阻断启动
            _logger.warning("快照表迁移跳过（%s）", exc)

    # ------------------------------------------------------------------
    # 会话管理
    # ------------------------------------------------------------------

    def create_session(self, module_id: str, character_name: str = None) -> int:
        """创建新会话，返回 session_id。"""
        with self._conn() as conn:
            cur = conn.execute(
                "INSERT INTO sessions (module_id, character_name) VALUES (?, ?)",
                (module_id, character_name),
            )
            return cur.lastrowid

    def get_latest_session(self, module_id: str) -> int | None:
        """获取指定模组最近一次会话 ID，不存在返回 None。"""
        with self._conn() as conn:
            row = conn.execute(
                "SELECT id FROM sessions WHERE module_id = ? ORDER BY id DESC LIMIT 1",
                (module_id,),
            ).fetchone()
            return int(row["id"]) if row else None

    def touch_session(self, session_id: int) -> None:
        """更新会话最后游玩时间。"""
        with self._conn() as conn:
            conn.execute(
                "UPDATE sessions SET last_played = datetime('now','localtime') WHERE id = ?",
                (session_id,),
            )

    # ------------------------------------------------------------------
    # 人物 & 背包快照
    # ------------------------------------------------------------------

    def save_character_snapshot(self, session_id: int, game_state: dict) -> None:
        """保存人物状态快照及背包快照。每次存档时调用。支持完整 D&D 5e 属性。"""
        p = game_state.get("player", {})
        inv = game_state.get("inventory", {})
        w = game_state.get("world", {})
        progress = game_state.get("progress", {})
        turn = progress.get("turn_count", 0)

        hp = p.get("hp", {})
        mp = p.get("mp", {})
        stats = p.get("stats", {})

        with self._conn() as conn:
            # 人物快照（支持完整 D&D 属性）
            conn.execute(
                """
                INSERT OR REPLACE INTO character_snapshots
                  (session_id, turn_number, name, player_name, race, class_, background,
                   level, hp, max_hp, ac,
                   strength, dexterity, constitution, intelligence, wisdom, charisma,
                   skills, spells, spell_slots, conditions, gold,
                   current_location, current_chapter)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    session_id, turn,
                    p.get("name"), p.get("name"),  # player_name = name
                    p.get("race"), p.get("class"), p.get("background"),
                    p.get("level", 1),
                    hp.get("current"), hp.get("max"),
                    p.get("ac"),  # 護甲等級
                    stats.get("strength"), stats.get("dexterity"), stats.get("constitution"),
                    stats.get("intelligence"), stats.get("wisdom"), stats.get("charisma"),
                    json.dumps(p.get("skills", []), ensure_ascii=False) if p.get("skills") else None,
                    json.dumps(p.get("spells", []), ensure_ascii=False) if p.get("spells") else None,
                    json.dumps(p.get("spell_slots", {}), ensure_ascii=False) if p.get("spell_slots") else None,
                    json.dumps(p.get("conditions", []), ensure_ascii=False) if p.get("conditions") else None,
                    inv.get("gold", 0),
                    w.get("current_location"), w.get("current_chapter"),
                ),
            )

            # 技能（upsert：已有则忽略）
            for skill in p.get("skills", []):
                conn.execute(
                    "INSERT OR IGNORE INTO skills (session_id, skill_name, acquired_turn) VALUES (?,?,?)",
                    (session_id, skill, turn),
                )

            # 道具字典注册（去重）
            backpack = inv.get("backpack", [])
            equipped = inv.get("equipped", {})

            def _upsert_item(name: str, effect: str, tags) -> None:
                if not name:
                    return
                tags_json = json.dumps(tags if isinstance(tags, list) else [], ensure_ascii=False)
                conn.execute(
                    "INSERT OR IGNORE INTO items (name, effect, tags) VALUES (?,?,?)",
                    (name, effect or "", tags_json),
                )

            # 背包快照
            for item in backpack:
                name = item.get("name", "")
                effect = item.get("effect", "")
                tags = item.get("tags", [])
                _upsert_item(name, effect, tags)
                conn.execute(
                    """
                    INSERT INTO inventory_snapshots
                      (session_id, turn_number, item_name, quantity, effect, slot)
                    VALUES (?,?,?,?,?,?)
                    """,
                    (session_id, turn, name, item.get("quantity", 1), effect, "backpack"),
                )

            # 装备槽快照
            for slot, item in equipped.items():
                if not item or not isinstance(item, dict):
                    continue
                name = item.get("name", "")
                # 武器用 base_damage，防具用 defense 作效果描述
                effect = str(item.get("base_damage") or item.get("defense") or "")
                tags = item.get("tags", [])
                _upsert_item(name, effect, tags)
                conn.execute(
                    """
                    INSERT INTO inventory_snapshots
                      (session_id, turn_number, item_name, quantity, effect, slot)
                    VALUES (?,?,?,?,?,?)
                    """,
                    (session_id, turn, name, 1, effect, slot),
                )

        self.touch_session(session_id)

    # ------------------------------------------------------------------
    # 事件日志
    # ------------------------------------------------------------------

    def log_stat_change(
        self,
        session_id: int,
        turn: int,
        stat: str,
        delta: int,
        before: int,
        after: int,
        context: str = "",
    ) -> None:
        """记录一次属性变化（HP/MP/gold/stats）。"""
        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO stat_change_log
                  (session_id, turn_number, stat_name, delta, value_before, value_after, context)
                VALUES (?,?,?,?,?,?,?)
                """,
                (session_id, turn, stat, delta, before, after, context[:200]),
            )

    def log_item_event(
        self,
        session_id: int,
        turn: int,
        event_type: str,
        item_name: str,
        quantity: int,
        context: str = "",
    ) -> None:
        """记录道具获得/失去事件。event_type: 'gain' | 'lose'"""
        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO item_event_log
                  (session_id, turn_number, event_type, item_name, quantity, context)
                VALUES (?,?,?,?,?,?)
                """,
                (session_id, turn, event_type, item_name, quantity, context[:200]),
            )

    def log_adventure_event(
        self,
        session_id: int,
        turn: int,
        event_type: str,
        target: str,
        value: str = "",
        context: str = "",
    ) -> None:
        """记录冒险事件（位置/NPC/关系/标记/Checkpoint）。"""
        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO adventure_log
                  (session_id, turn_number, event_type, target, value, context)
                VALUES (?,?,?,?,?,?)
                """,
                (
                    session_id, turn, event_type,
                    target,
                    str(value) if value is not None else "",
                    context[:200],
                ),
            )

    # ------------------------------------------------------------------
    # 查询接口（供 app.py 或调试使用）
    # ------------------------------------------------------------------

    def get_stat_history(self, session_id: int, stat_name: str | None = None) -> list[dict]:
        """返回会话中属性变化历史。可按 stat_name 过滤。"""
        with self._conn() as conn:
            if stat_name:
                rows = conn.execute(
                    "SELECT * FROM stat_change_log WHERE session_id=? AND stat_name=? ORDER BY turn_number",
                    (session_id, stat_name),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM stat_change_log WHERE session_id=? ORDER BY turn_number",
                    (session_id,),
                ).fetchall()
            return [dict(r) for r in rows]

    def get_item_history(self, session_id: int) -> list[dict]:
        """返回会话中所有道具事件记录。"""
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT * FROM item_event_log WHERE session_id=? ORDER BY turn_number",
                (session_id,),
            ).fetchall()
            return [dict(r) for r in rows]

    def get_adventure_history(self, session_id: int, event_type: str | None = None) -> list[dict]:
        """返回冒险事件记录。可按 event_type 过滤。"""
        with self._conn() as conn:
            if event_type:
                rows = conn.execute(
                    "SELECT * FROM adventure_log WHERE session_id=? AND event_type=? ORDER BY turn_number",
                    (session_id, event_type),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM adventure_log WHERE session_id=? ORDER BY turn_number",
                    (session_id,),
                ).fetchall()
            return [dict(r) for r in rows]

    def get_character_snapshots(self, session_id: int) -> list[dict]:
        """返回会话中所有人物快照。"""
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT * FROM character_snapshots WHERE session_id=? ORDER BY turn_number",
                (session_id,),
            ).fetchall()
            return [dict(r) for r in rows]

    def get_skills(self, session_id: int) -> list[str]:
        """返回会话中玩家拥有的所有技能名称。"""
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT skill_name, acquired_turn FROM skills WHERE session_id=? ORDER BY acquired_turn",
                (session_id,),
            ).fetchall()
            return [dict(r) for r in rows]

    def get_all_items(self) -> list[dict]:
        """返回道具字典全表（跨会话）。"""
        with self._conn() as conn:
            rows = conn.execute("SELECT * FROM items ORDER BY name").fetchall()
            return [dict(r) for r in rows]

    # ------------------------------------------------------------------
    # NPC 相关接口
    # ------------------------------------------------------------------

    def register_npc(
        self,
        session_id: int,
        npc_name: str,
        role: str = "",
        description: str = "",
        faction: str = "",
        base_attitude: str = "",
    ) -> None:
        """为会话注册 NPC 基础信息。"""
        with self._conn() as conn:
            conn.execute(
                """
                INSERT OR IGNORE INTO npcs
                  (session_id, npc_name, role, description, faction, base_attitude)
                VALUES (?,?,?,?,?,?)
                """,
                (session_id, npc_name, role, description, faction, base_attitude),
            )

    def save_npc_attributes_snapshot(
        self,
        session_id: int,
        turn: int,
        npc_name: str,
        npc_id: str | None = None,
        race: str | None = None,
        class_: str | None = None,
        background: str | None = None,
        level: int | None = None,
        hp: int | None = None,
        max_hp: int | None = None,
        ac: int | None = None,
        strength: int | None = None,
        dexterity: int | None = None,
        constitution: int | None = None,
        intelligence: int | None = None,
        wisdom: int | None = None,
        charisma: int | None = None,
        skills: str | list | None = None,
        spells: str | list | None = None,
        spell_slots: str | dict | None = None,
        conditions: str | list | None = None,
        status: str = "",
        current_location: str = "",
        attitude: str = "",
    ) -> None:
        """保存 NPC 属性快照（类似人物快照，支持完整 D&D 5e 属性）。"""
        # 将 list/dict 转换为 JSON 字符串
        skills_json = json.dumps(skills, ensure_ascii=False) if isinstance(skills, (list, dict)) else skills
        spells_json = json.dumps(spells, ensure_ascii=False) if isinstance(spells, (list, dict)) else spells
        spell_slots_json = json.dumps(spell_slots, ensure_ascii=False) if isinstance(spell_slots, (dict, list)) else spell_slots
        conditions_json = json.dumps(conditions, ensure_ascii=False) if isinstance(conditions, (list, dict)) else conditions
        
        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO npc_attributes
                  (session_id, turn_number, npc_name, npc_id, race, class_, background,
                   level, hp, max_hp, ac,
                   strength, dexterity, constitution, intelligence, wisdom, charisma,
                   skills, spells, spell_slots, conditions,
                   status, current_location, attitude)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    session_id, turn, npc_name, npc_id, race, class_, background,
                    level, hp, max_hp, ac,
                    strength, dexterity, constitution, intelligence, wisdom, charisma,
                    skills_json, spells_json, spell_slots_json, conditions_json,
                    status, current_location, attitude,
                ),
            )

    def log_npc_stat_change(
        self,
        session_id: int,
        turn: int,
        npc_name: str,
        stat_name: str,
        delta: int | None = None,
        value_before: str = "",
        value_after: str = "",
        context: str = "",
    ) -> None:
        """记录 NPC 属性变化（HP/MP/status/attitude 等）。"""
        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO npc_stat_change_log
                  (session_id, turn_number, npc_name, stat_name, delta, value_before, value_after, context)
                VALUES (?,?,?,?,?,?,?,?)
                """,
                (
                    session_id, turn, npc_name, stat_name, delta,
                    str(value_before)[:50], str(value_after)[:50],
                    context[:200],
                ),
            )

    def log_npc_relationship_change(
        self,
        session_id: int,
        turn: int,
        npc_name: str,
        relationship_with: str,
        old_attitude: str = "",
        new_attitude: str = "",
        context: str = "",
    ) -> None:
        """记录 NPC 与玩家/其他 NPC 的关系变化。"""
        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO npc_relationship_log
                  (session_id, turn_number, npc_name, relationship_with, old_attitude, new_attitude, context)
                VALUES (?,?,?,?,?,?,?)
                """,
                (
                    session_id, turn, npc_name, relationship_with,
                    str(old_attitude)[:30], str(new_attitude)[:30],
                    context[:200],
                ),
            )

    def get_npc_stat_history(self, session_id: int, npc_name: str | None = None) -> list[dict]:
        """返回 NPC 属性变化历史。可按 npc_name 过滤。"""
        with self._conn() as conn:
            if npc_name:
                rows = conn.execute(
                    "SELECT * FROM npc_stat_change_log WHERE session_id=? AND npc_name=? ORDER BY turn_number",
                    (session_id, npc_name),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM npc_stat_change_log WHERE session_id=? ORDER BY turn_number",
                    (session_id,),
                ).fetchall()
            return [dict(r) for r in rows]

    def get_npc_relationship_history(self, session_id: int) -> list[dict]:
        """返回所有 NPC 关系变化历史。"""
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT * FROM npc_relationship_log WHERE session_id=? ORDER BY turn_number",
                (session_id,),
            ).fetchall()
            return [dict(r) for r in rows]

    def get_npc_attributes_snapshots(self, session_id: int, npc_name: str | None = None) -> list[dict]:
        """返回 NPC 属性快照。可按 npc_name 过滤。"""
        with self._conn() as conn:
            if npc_name:
                rows = conn.execute(
                    "SELECT * FROM npc_attributes WHERE session_id=? AND npc_name=? ORDER BY turn_number",
                    (session_id, npc_name),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM npc_attributes WHERE session_id=? ORDER BY turn_number",
                    (session_id,),
                ).fetchall()
            return [dict(r) for r in rows]

