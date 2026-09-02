# character_creator.py — D&D 5e (2024 XPHB) 角色创建器
#
# 规则唯一权威：2024 Player's Handbook（XPHB），数据源 = data/5e/*.json
# （由 scripts/build_5e_data.py 从 reference/5etools-cn 构建）。
#
# 2024 要点（与 2014 的差异）：
# - 物种（race）不再提供属性加成；属性加成来自背景（+2/+1 或 +1/+1/+1）
# - 背景提供 2 技能 + 1 工具 + 1 起源专长 + 起始装备
# - 27 点购点（8=0 … 15=9）；标准数列 [15,14,13,12,10,8] 是其合法解
# - 圣武士/游侠 1 级即获得法术位（artificer 进度）
# - 1 级生命值 = 职业生命骰最大值 + 体质修正
# - AC 按 2024 护甲公式（链甲 16 固定等）

import json
import random
import sqlite3
from datetime import datetime
from typing import Dict, List, Optional, Tuple

from engine.dnd5e import data_loader as _5e
from engine.dnd5e.core import modifier as _mod

ABILITY_ORDER = ["STR", "DEX", "CON", "INT", "WIS", "CHA"]
ABILITY_KEYS = {
    "STR": "strength", "DEX": "dexterity", "CON": "constitution",
    "INT": "intelligence", "WIS": "wisdom", "CHA": "charisma",
}
ARMOR_TRAINING_BY_SLOT = {"LA": "light", "MA": "medium", "HA": "heavy", "S": "shield"}

# 2024 购点成本表（book-xphb：8=0 … 15=9）
_POINT_BUY_COSTS = {8: 0, 9: 1, 10: 2, 11: 3, 12: 4, 13: 5, 14: 7, 15: 9}


class DnD5eCharacterCreatorPlugin:
    def __init__(self, db_path: str = "game.db"):
        self.db_path = db_path
        self._create_tables()
        self._migrate_columns()

    # ------------------------------------------------------------------
    # 数据源（惰性，来自 data/5e）
    # ------------------------------------------------------------------

    @property
    def races(self) -> Dict[str, dict]:
        """2024 物种（10 个 XPHB 物种，无属性加成）。"""
        if not hasattr(self, "_races"):
            self._races = {s["name"]: s for s in _5e.load_5e_data()["species"]}
        return self._races

    @property
    def classes(self) -> Dict[str, dict]:
        if not hasattr(self, "_classes"):
            self._classes = {c["name"]: c for c in _5e.load_5e_data()["class_tables"]}
        return self._classes

    @property
    def backgrounds(self) -> Dict[str, dict]:
        if not hasattr(self, "_backgrounds"):
            self._backgrounds = {b["name"]: b for b in _5e.load_5e_data()["backgrounds"]}
        return self._backgrounds

    # ------------------------------------------------------------------
    # DB
    # ------------------------------------------------------------------

    def _get_conn(self):
        """每次操作都新建连接（线程安全）"""
        return sqlite3.connect(self.db_path)

    def _create_tables(self):
        with self._get_conn() as conn:
            c = conn.cursor()
            c.execute('''CREATE TABLE IF NOT EXISTS characters (
                id INTEGER PRIMARY KEY,
                player_name TEXT UNIQUE,
                race TEXT,
                class TEXT,
                background TEXT,
                level INTEGER,
                hp INTEGER,
                max_hp INTEGER,
                ac INTEGER,
                strength INTEGER,
                dexterity INTEGER,
                constitution INTEGER,
                intelligence INTEGER,
                wisdom INTEGER,
                charisma INTEGER,
                skills TEXT,
                spells TEXT,
                spell_slots TEXT,
                conditions TEXT,
                last_updated DATETIME
            )''')
            conn.commit()

    def _migrate_columns(self):
        """2024 XPHB 扩展列：缺失则 ALTER TABLE 追加（兼容旧角色库）。"""
        new_columns = {
            "xp": "INTEGER DEFAULT 0",
            "proficiency_bonus": "INTEGER",
            "hit_dice": "TEXT",
            "class_features": "TEXT",
            "feats": "TEXT",
            "known_spells": "TEXT",
            "spell_slots_max": "TEXT",
            "armor_training": "TEXT",
            "weapon_masteries": "TEXT",
            "inventory": "TEXT",
        }
        with self._get_conn() as conn:
            c = conn.cursor()
            c.execute("PRAGMA table_info(characters)")
            existing = {row[1] for row in c.fetchall()}
            for name, ddl in new_columns.items():
                if name not in existing:
                    try:
                        c.execute(f"ALTER TABLE characters ADD COLUMN {name} {ddl}")
                    except sqlite3.OperationalError as exc:
                        print(f"[角色库] 迁移列 {name} 失败: {exc}")
            conn.commit()

    # ------------------------------------------------------------------
    # 属性生成（2024）
    # ------------------------------------------------------------------

    @staticmethod
    def _get_seed(race: str, class_: str, background: str) -> int:
        """基于物种+职业+背景生成稳定种子（与角色名无关）。"""
        import hashlib
        key = f"{race}|{class_}|{background}"
        return int(hashlib.md5(key.encode()).hexdigest(), 16) % (10 ** 9)

    def _point_buy_ability_scores(self, seed: Optional[int] = None) -> List[int]:
        """点数购买法：27 点。标准数列 [15,14,13,12,10,8]（27 点合法解），
        按种子打乱分配到六维。"""
        rng = random.Random(seed)
        scores = [15, 14, 13, 12, 10, 8]
        rng.shuffle(scores)
        return scores

    def _roll_ability_scores(self, seed: Optional[int] = None) -> List[int]:
        """掷骰法：4d6 弃最低 ×6。"""
        rng = random.Random(seed)
        scores = []
        for _ in range(6):
            dice = [rng.randint(1, 6) for _ in range(4)]
            dice.remove(min(dice))
            scores.append(sum(dice))
        return scores

    def _apply_background_ability(
        self, scores: List[int], background: str, seed: Optional[int] = None
    ) -> List[int]:
        """2024：属性加成来自背景（+2/+1 或 +1/+1/+1），物种无加成。"""
        rng = random.Random(seed)
        bg = self.backgrounds.get(background, {})
        options = bg.get("ability_options", [])
        if not options:
            return scores
        option = rng.choice(options)
        ability_names = [ABILITY_KEYS[a.upper()] if a.upper() in ABILITY_KEYS else a
                         for a in option.get("from", [])]
        ability_names = [a for a in ability_names if a] or list(ABILITY_KEYS.values())
        rng.shuffle(ability_names)
        key_order = {v: i for i, v in enumerate(ABILITY_KEYS.values())}
        if option.get("kind") == "2_1" and len(ability_names) >= 2:
            a, b = ability_names[0], ability_names[1]
            scores = list(scores)
            scores[key_order[a]] += 2
            scores[key_order[b]] += 1
        else:
            for a in ability_names[:3]:
                scores = list(scores)
                scores[key_order[a]] += 1
        return scores

    # ------------------------------------------------------------------
    # 核心创建
    # ------------------------------------------------------------------

    def _skill_choices(self, class_name: str, background: str, seed: int) -> List[str]:
        """职业列表选 N 个技能（种子随机）+ 背景 2 技能，去重。"""
        rng = random.Random(seed)
        class_table = self.classes.get(class_name, {})
        choice = class_table.get("skill_choices") or {}
        from_list = choice.get("from", [])
        count = int(choice.get("count", 0))
        picked = rng.sample(from_list, min(count, len(from_list))) if from_list else []
        bg_skills = self.backgrounds.get(background, {}).get("skills", [])
        # 技能英文键 → 中文（5etools 技能术语对照；未映射则原样保留）
        skills = [_skill_cn(s) for s in picked + bg_skills]
        return list(dict.fromkeys(skills))

    def _known_spells_at_creation(
        self, class_name: str, level: int, ability_scores: Dict[str, int], seed: int
    ) -> List[str]:
        """1 级已知/准备法术（含戏法）。准备施法者按每日准备上限预填。"""
        rng = random.Random(seed)
        class_table = self.classes.get(class_name, {})
        prog = class_table.get("caster_progression")
        if not prog:
            return []
        spell_list = _5e.spell_list_for(class_name)
        max_circle = 1

        if class_name == "法师":
            # 法术书：6 个 1 环；每日准备 = 智力修正 + 1
            count = min(6, len(spell_list.get("1", [])))
            spells = rng.sample(spell_list.get("1", []), count) if count else []
            prep = max(1, 1 + _mod(ability_scores.get("intelligence", 10)))
            spells = spells[:prep]
        elif prog == "pact":
            count = min(2, len(spell_list.get("1", [])))
            spells = rng.sample(spell_list.get("1", []), count) if count else []
        elif prog == "full":
            spells_known = class_table.get("spells_known") or []
            n = int(spells_known[level - 1]) if spells_known and 0 <= level - 1 < len(spells_known) else 0
            if class_name in ("牧师", "德鲁伊"):
                # 准备 = 等级 + 感知修正
                n = max(1, level + _mod(ability_scores.get("wisdom", 10)))
            count = min(n, len(spell_list.get("1", [])))
            spells = rng.sample(spell_list.get("1", []), count) if count else []
        else:
            # 半施法者（圣武士/游侠/奇械师）
            if class_name == "圣武士":
                n = max(1, level // 2 + _mod(ability_scores.get("charisma", 10)))
            else:
                n = max(1, level // 2 + _mod(ability_scores.get("wisdom", 10)))
            count = min(n, len(spell_list.get("1", [])))
            spells = rng.sample(spell_list.get("1", []), count) if count else []

        # 戏法
        cantrips = class_table.get("cantrips_known") or []
        n_cantrip = int(cantrips[level - 1]) if cantrips and 0 <= level - 1 < len(cantrips) else 0
        if prog == "pact" and class_name == "魔契师":
            n_cantrip = 2
        c_count = min(n_cantrip, len(spell_list.get("0", [])))
        cantrip_picks = rng.sample(spell_list.get("0", []), c_count) if c_count else []
        return list(dict.fromkeys(cantrip_picks + spells))

    def _build_inventory(
        self, class_name: str, background: str, seed: int
    ) -> Dict:
        """起始装备（职业 A 套 + 背景装备）→ 新格式 inventory。"""
        rng = random.Random(seed)
        class_table = self.classes.get(class_name, {})
        equipment_items: List[str] = []
        raw = class_table.get("starting_equipment") or {}
        default_data = raw.get("defaultData", [])
        if default_data and isinstance(default_data, list):
            option = default_data[0]  # A 套
            for key, entries in option.items():
                if key == "value":
                    continue
                for entry in entries:
                    if isinstance(entry, dict) and entry.get("item"):
                        name = entry["item"].split("|")[0]
                        equipment_items.extend([name] * int(entry.get("quantity", 1)))
        bg_raw = self.backgrounds.get(background, {}).get("equipment") or []
        if bg_raw and isinstance(bg_raw, list) and bg_raw:
            first_option = bg_raw[0]
            for key, entries in first_option.items():
                if key == "value":
                    continue
                for entry in entries:
                    if isinstance(entry, dict) and entry.get("item"):
                        equipment_items.append(entry["item"].split("|")[0])
                    elif isinstance(entry, str):
                        equipment_items.append(entry)

        equipped = {"main_hand": None, "off_hand": None, "armor": None,
                    "attuned": [], "worn": {}}
        backpack = []
        for name in equipment_items:
            item = _5e.get_item(name)
            if not item:
                backpack.append({"name": name, "quantity": 1, "effect": "",
                                 "tags": [], "weight": 0})
                continue
            entry = {"name": item["name"], "quantity": 1, "effect": "",
                     "tags": [], "weight": int(item.get("weight", 0) or 0)}
            category = item.get("category", "")
            if category in ("LA", "MA", "HA") and equipped["armor"] is None:
                equipped["armor"] = item
            elif category == "S" and equipped["off_hand"] is None:
                equipped["off_hand"] = item
            elif item.get("kind") in ("melee", "ranged") and equipped["main_hand"] is None:
                equipped["main_hand"] = item
            else:
                backpack.append(entry)
        return {"equipped": equipped, "backpack": backpack, "gold": 0}

    def _compute_starting_ac(self, class_name: str, ability_scores: Dict[str, int],
                             equipped: Dict) -> int:
        """2024 护甲公式：由起始护甲计算 AC。"""
        armor = equipped.get("armor") or {}
        category = armor.get("category", "")
        dex_mod = _mod(ability_scores.get("dexterity", 10))
        base = int(armor.get("ac", 0) or 0)
        if base > 0:
            if category == "LA":
                ac = base + dex_mod
            elif category == "MA":
                ac = base + min(dex_mod, 2)
            else:
                ac = base
        else:
            ac = 10 + dex_mod
        shield = equipped.get("off_hand") or {}
        if shield.get("category") == "S":
            ac += int(shield.get("ac", 2) or 0)
        return ac

    def create_character(
            self,
            player_name: str,
            race: str,
            class_: str,
            background: str,
            level: int = 1,
            method: str = "roll",
            custom_scores: Optional[List[int]] = None
    ) -> Dict:
        """创建角色主函数（2024 XPHB 规则）。"""
        if race not in self.races:
            return {"success": False, "message": f"未知物种：{race}"}
        if class_ not in self.classes:
            return {"success": False, "message": f"未知职业：{class_}"}
        if background not in self.backgrounds:
            return {"success": False, "message": f"未知背景：{background}"}
        if not (1 <= int(level) <= 20):
            return {"success": False, "message": "等级必须在 1-20 之间"}

        seed = self._get_seed(race, class_, background)

        # 1. 生成能力值（2024：物种无加成）
        if method == "custom" and custom_scores:
            if len(custom_scores) != 6 or any(s < 3 or s > 20 for s in custom_scores):
                return {"success": False, "message": "自定义能力值必须为6个，范围3-20"}
            scores = list(custom_scores)
        elif method == "point_buy" and custom_scores:
            # 前端购点分配：校验为合法 27 点购点（8-15、成本表、总花费 ≤ 27）
            costs = _POINT_BUY_COSTS
            if len(custom_scores) != 6 or any(s < 8 or s > 15 for s in custom_scores):
                return {"success": False, "message": "购点法能力值必须在 8-15 之间"}
            spent = sum(costs[s] for s in custom_scores)
            if spent > 27:
                return {"success": False, "message": f"购点总花费 {spent} 超过 27 点"}
            scores = list(custom_scores)
        elif method == "point_buy":
            scores = self._point_buy_ability_scores(seed)
        else:  # roll
            scores = self._roll_ability_scores(seed)
        # 2024：背景属性加成
        scores = self._apply_background_ability(scores, background, seed)

        ability_scores = {ABILITY_KEYS[k]: scores[i] for i, k in enumerate(ABILITY_ORDER)}
        con_mod = _mod(ability_scores["constitution"])

        # 2. HP（1 级 = 生命骰最大值 + 体质修正）
        class_table = self.classes[class_]
        hit_die_faces = class_table.get("hit_die", {}).get("faces", 8)
        max_hp = hit_die_faces + con_mod

        # 3. 技能（职业选 N + 背景 2）
        skills = self._skill_choices(class_, background, seed)

        # 4. 法术位（2024 各职业表：战士/盗贼/武僧/蛮 = 无施法）
        from engine.dnd5e.leveling import spell_slots_for
        spell_slots = spell_slots_for(class_, level)

        # 5. 已知/准备法术（1 级）
        known_spells = self._known_spells_at_creation(
            class_, level, ability_scores, seed)

        # 6. 起始装备
        inventory = self._build_inventory(class_, background, seed)

        # 7. AC（2024 护甲公式）
        ac = self._compute_starting_ac(class_, ability_scores, inventory["equipped"])

        # 8. 护甲受训 / 武器精通
        armor_training = list(class_table.get("armor_training", []))
        weapon_masteries = self._starting_masteries(class_, inventory, seed)

        # 9. 起源专长（背景）+ 职业特性
        origin_feat = self.backgrounds.get(background, {}).get("origin_feat")
        feats = [origin_feat] if origin_feat else []
        class_features = [f["name"] for f in class_table.get("features", [])
                          if f.get("level", 0) <= level][:12]

        proficiency_bonus = 2 + (level - 1) // 4
        hit_dice = {"current": level, "max": level, "sides": hit_die_faces}

        character_data: Dict = {
            "player_name": player_name,
            "race": race,
            "class": class_,
            "background": background,
            "level": level,
            "hp": max_hp,
            "max_hp": max_hp,
            "ac": ac,
            "strength": ability_scores["strength"],
            "dexterity": ability_scores["dexterity"],
            "constitution": ability_scores["constitution"],
            "intelligence": ability_scores["intelligence"],
            "wisdom": ability_scores["wisdom"],
            "charisma": ability_scores["charisma"],
            "skills": skills,
            "spells": known_spells,
            "spell_slots": spell_slots,
            "conditions": [],
            "xp": 0,
            "proficiency_bonus": proficiency_bonus,
            "hit_dice": hit_dice,
            "class_features": class_features,
            "feats": feats,
            "known_spells": known_spells,
            "spell_slots_max": list(spell_slots),
            "armor_training": armor_training,
            "weapon_masteries": weapon_masteries,
            "inventory": inventory,
            "last_updated": datetime.now().isoformat(),
        }

        try:
            with self._get_conn() as conn:
                c = conn.cursor()
                c.execute('''INSERT INTO characters (
                    player_name, race, class, background, level, hp, max_hp, ac,
                    strength, dexterity, constitution, intelligence, wisdom, charisma,
                    skills, spells, spell_slots, conditions,
                    xp, proficiency_bonus, hit_dice, class_features, feats,
                    known_spells, spell_slots_max, armor_training, weapon_masteries,
                    inventory, last_updated
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                          ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)''', (
                    player_name, race, class_, background, level,
                    max_hp, max_hp, ac,
                    ability_scores["strength"], ability_scores["dexterity"],
                    ability_scores["constitution"], ability_scores["intelligence"],
                    ability_scores["wisdom"], ability_scores["charisma"],
                    json.dumps(skills, ensure_ascii=False),
                    json.dumps(known_spells, ensure_ascii=False),
                    json.dumps(spell_slots, ensure_ascii=False),
                    json.dumps([], ensure_ascii=False),
                    int(0),
                    int(proficiency_bonus),
                    json.dumps(hit_dice, ensure_ascii=False),
                    json.dumps(class_features, ensure_ascii=False),
                    json.dumps(feats, ensure_ascii=False),
                    json.dumps(known_spells, ensure_ascii=False),
                    json.dumps(spell_slots, ensure_ascii=False),
                    json.dumps(armor_training, ensure_ascii=False),
                    json.dumps(weapon_masteries, ensure_ascii=False),
                    json.dumps(inventory, ensure_ascii=False),
                    datetime.now()
                ))
                conn.commit()
            return {"success": True, "message": f"角色 '{player_name}' 创建成功！", "data": character_data}
        except sqlite3.IntegrityError:
            return {"success": False, "message": f"角色 '{player_name}' 已存在，请换名或使用 'load_character'"}

    def _starting_masteries(self, class_name: str, inventory: Dict, seed: int) -> List[str]:
        """拥有「武器精通」特性的职业：授予主手武器精通 + 随机补足 2 个。"""
        class_table = self.classes.get(class_name, {})
        has_feature = any(
            f.get("name") == "武器精通" and f.get("level", 0) <= 1
            for f in class_table.get("features", [])
        )
        if not has_feature:
            return []
        rng = random.Random(seed)
        masteries = []
        main = (inventory.get("equipped") or {}).get("main_hand") or {}
        if main.get("mastery"):
            masteries.append(main["mastery"])
        pool = [m["name"] for m in _5e.load_5e_data()["items"]["masteries"]]
        rng.shuffle(pool)
        for m in pool:
            if len(masteries) >= 2:
                break
            if m not in masteries:
                masteries.append(m)
        return masteries

    # ------------------------------------------------------------------
    # 读取
    # ------------------------------------------------------------------

    _COLUMNS_2024 = [
        "player_name", "race", "class", "background", "level", "hp", "max_hp", "ac",
        "strength", "dexterity", "constitution", "intelligence", "wisdom", "charisma",
        "skills", "spells", "spell_slots", "conditions", "last_updated",
    ]

    def get_character(self, player_name: str) -> Dict:
        """读取角色数据（供后续模块使用）。"""
        with self._get_conn() as conn:
            c = conn.cursor()
            c.execute("PRAGMA table_info(characters)")
            columns = [row[1] for row in c.fetchall()]
            c.execute("SELECT * FROM characters WHERE player_name = ?", (player_name,))
            row = c.fetchone()
        if not row:
            return {"success": False, "message": f"角色 '{player_name}' 未找到"}
        values = dict(zip(columns, row))

        def _json_field(key, default):
            try:
                return json.loads(values[key]) if values.get(key) else default
            except (json.JSONDecodeError, TypeError):
                return default

        skills = _json_field("skills", [])
        spells = _json_field("spells", [])
        spell_slots = _json_field("spell_slots", [0] * 9)
        conditions = _json_field("conditions", [])

        level = int(values.get("level") or 1)
        data = {
            "player_name": values.get("player_name"),
            "race": values.get("race"),
            "class": values.get("class"),
            "background": values.get("background"),
            "level": level,
            "hp": values.get("hp") or 1,
            "max_hp": values.get("max_hp") or 1,
            "ac": values.get("ac") or 10,
            "strength": values.get("strength") or 10,
            "dexterity": values.get("dexterity") or 10,
            "constitution": values.get("constitution") or 10,
            "intelligence": values.get("intelligence") or 10,
            "wisdom": values.get("wisdom") or 10,
            "charisma": values.get("charisma") or 10,
            "skills": skills,
            "spells": spells,
            "spell_slots": spell_slots,
            "conditions": conditions,
            "xp": int(values.get("xp") or 0),
            "proficiency_bonus": values.get("proficiency_bonus") or (2 + (level - 1) // 4),
            "hit_dice": _json_field("hit_dice", None),
            "class_features": _json_field("class_features", []),
            "feats": _json_field("feats", []),
            "known_spells": _json_field("known_spells", spells),
            "spell_slots_max": _json_field("spell_slots_max", spell_slots),
            "armor_training": _json_field("armor_training", []),
            "weapon_masteries": _json_field("weapon_masteries", []),
            "inventory": _json_field("inventory", None),
            "last_updated": values.get("last_updated"),
        }
        return {"success": True, "data": data}

    def list_characters(self) -> List[Dict]:
        """列出所有角色（用于选择）"""
        with self._get_conn() as conn:
            c = conn.cursor()
            c.execute("SELECT player_name, race, class, level FROM characters")
            rows = c.fetchall()
        return [{"name": r[0], "race": r[1], "class": r[2], "level": r[3]} for r in rows]

    def close(self):
        pass  # 无需关闭，每次操作自动管理连接


_SKILL_CN = {
    "acrobatics": "特技", "animal handling": "驯兽", "arcana": "奥秘",
    "athletics": "运动", "deception": "欺瞒", "history": "历史",
    "insight": "洞悉", "intimidation": "威吓", "investigation": "调查",
    "medicine": "医疗", "nature": "自然", "perception": "察觉",
    "performance": "表演", "persuasion": "说服", "religion": "宗教",
    "sleight of hand": "巧手", "stealth": "隐匿", "survival": "生存",
}


def _skill_cn(name: str) -> str:
    """5etools 技能英文键 → 中文术语。"""
    if not name:
        return ""
    return _SKILL_CN.get(name.lower(), name)
