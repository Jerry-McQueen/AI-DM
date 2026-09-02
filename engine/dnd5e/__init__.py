"""D&D 5e (2024 XPHB) 确定性规则引擎。

数值全部由本包纯函数计算（"LLM 负责叙事，Python 负责数值"）：
  dice.py        — 骰子引擎（可注入 seed/RNG，掷骰全程可审计）
  data_loader.py — data/5e/*.json 结构化规则数据懒加载
  monster.py     — 怪物卡解析（XMM 怪物数据）
  combat.py      — 战斗引擎（先攻/突袭/攻击结算/死亡豁免/力竭/武器精通）
  leveling.py    — XP 与升级引擎（XP 表/升级五步/法术位/已知法术/ASI/传奇恩惠）
  equipment.py   — 装备引擎（装备栏校验/AC/护甲受训/同调/负重/药水）
  spells.py      — 最小施法集（DC/攻击加值/法术位消耗/豁免法术暗骰）
  normalize.py   — game_state 规范化与旧档迁移（幂等）
  resolver.py    — 回合结算门面（attack/use_item 意图 → 引擎结算 + 叙事提示）
  intent.py      — CLI 路径的轻量意图推断（无 LLM）
"""
