# -*- coding: utf-8 -*-
"""生成《AI Dungeon Master 中文项目介绍》Word 文档。"""
import docx
from docx import Document
from docx.shared import Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

BODY_EA = "宋体"
HEAD_EA = "黑体"
ACCENT = RGBColor(0x1F, 0x4E, 0x79)   # 深蓝
GREY = RGBColor(0x59, 0x59, 0x59)

doc = Document()

# 页面边距
for sec in doc.sections:
    sec.top_margin = Cm(2.4)
    sec.bottom_margin = Cm(2.4)
    sec.left_margin = Cm(2.6)
    sec.right_margin = Cm(2.6)


def _set_font(run, ea=BODY_EA, latin="Calibri", size=11, bold=False, color=None, italic=False):
    run.font.name = latin
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.italic = italic
    if color is not None:
        run.font.color.rgb = color
    rPr = run._element.get_or_add_rPr()
    rFonts = rPr.find(qn("w:rFonts"))
    if rFonts is None:
        rFonts = OxmlElement("w:rFonts")
        rPr.append(rFonts)
    rFonts.set(qn("w:eastAsia"), ea)


def para(text, size=11, bold=False, ea=BODY_EA, color=None, align=None,
         space_after=6, indent=0.0, line=1.4, italic=False):
    p = doc.add_paragraph()
    if align is not None:
        p.alignment = align
    pf = p.paragraph_format
    pf.space_after = Pt(space_after)
    pf.line_spacing = line
    if indent:
        pf.first_line_indent = Pt(indent)
    r = p.add_run(text)
    _set_font(r, ea=ea, size=size, bold=bold, color=color, italic=italic)
    return p


def h1(text):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(14)
    p.paragraph_format.space_after = Pt(6)
    r = p.add_run(text)
    _set_font(r, ea=HEAD_EA, latin="Calibri", size=16, bold=True, color=ACCENT)
    return p


def h2(text):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(10)
    p.paragraph_format.space_after = Pt(4)
    r = p.add_run(text)
    _set_font(r, ea=HEAD_EA, latin="Calibri", size=13.5, bold=True, color=ACCENT)
    return p


def h3(text):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(8)
    p.paragraph_format.space_after = Pt(3)
    r = p.add_run(text)
    _set_font(r, ea=HEAD_EA, latin="Calibri", size=12, bold=True)
    return p


def bullet(text, size=11, bold_prefix=None):
    p = doc.add_paragraph()
    p.paragraph_format.left_indent = Cm(0.6)
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.line_spacing = 1.35
    if bold_prefix:
        r0 = p.add_run("• " + bold_prefix)
        _set_font(r0, size=size, bold=True)
        r1 = p.add_run(text)
        _set_font(r1, size=size)
    else:
        r = p.add_run("• " + text)
        _set_font(r, size=size)
    return p


def shade_cell(cell, color="1F4E79"):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:fill"), color)
    tcPr.append(shd)


def make_table(headers, rows, widths=None, header_size=10.5, cell_size=10.5):
    t = doc.add_table(rows=1, cols=len(headers))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    hdr = t.rows[0].cells
    for i, htext in enumerate(headers):
        hdr[i].text = ""
        p = hdr[i].paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run(htext)
        _set_font(r, ea=HEAD_EA, size=header_size, bold=True, color=RGBColor(0xFF, 0xFF, 0xFF))
        shade_cell(hdr[i])
    for row in rows:
        cells = t.add_row().cells
        for i, val in enumerate(row):
            cells[i].text = ""
            p = cells[i].paragraphs[0]
            p.paragraph_format.space_after = Pt(1)
            r = p.add_run(val)
            _set_font(r, size=cell_size)
    if widths:
        for i, w in enumerate(widths):
            for row in t.rows:
                row.cells[i].width = Cm(w)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)
    return t


# ============================= 封面 =============================
para("AI Dungeon Master", size=26, bold=True, ea=HEAD_EA, color=ACCENT,
     align=WD_ALIGN_PARAGRAPH.CENTER, space_after=2)
para("AI 驱动中文文字冒险游戏引擎 —— 项目详细介绍", size=16, bold=True, ea=HEAD_EA,
     align=WD_ALIGN_PARAGRAPH.CENTER, space_after=10)
para("版本 v2.0 · 2026 年 8 月", size=11, ea=BODY_EA, color=GREY,
     align=WD_ALIGN_PARAGRAPH.CENTER, space_after=4)
para("LU Zetong · SHIYANG TANG · Zixuan JIANG", size=11, ea=BODY_EA,
     align=WD_ALIGN_PARAGRAPH.CENTER, space_after=16)

# ============================= 1 项目概述 =============================
h1("一、项目概述")
para("AI Dungeon Master（AI_DM）是一款由大语言模型（LLM）驱动的中文文字冒险游戏引擎，"
     "支持「RPG 冒险」与「海龟汤（Lateral Thinking）」两种游戏模式。系统的核心设计理念是："
     "用多 Agent 管线生成沉浸式叙事，同时用确定性的 Python 规则引擎裁定每一个游戏数值。"
     "它既不是纯文本生成器，也不是死板的脚本引擎，而是一套『LLM 负责讲故事、Python 负责算数值』的混合系统。")
para("项目经历了从 v1 到 v2 的深度演进：v1 是纯粹的「AI 叙述式」原型，战斗伤害完全由 LLM 即兴编写、"
     "角色卡只有三个简化属性、没有掷骰、升级与装备系统；v2 则补齐了完整的 D&D 5e（2024 版）规则引擎、"
     "多 Agent 编排管线、5etools 知识库数据管线，并以 142 项自动化测试锁定规则正确性，"
     "最终打包为 75 MB 的单文件 Windows 可执行程序。")

para("项目当前内置两个可玩模组：", space_after=2)
make_table(
    ["模组", "ID", "模式", "简介"],
    [
        ["北境废墟", "north_ruins", "RPG", "被地精侵扰的古代遗迹，含 NPC 态度与任务系统"],
        ["摆正", "bai_zheng", "海龟汤", "20 问侦探谜题，玩家通过提问还原隐藏故事"],
    ],
    widths=[2.6, 3.2, 2.4, 7.0],
)

# ============================= 2 背景与动机 =============================
h1("二、项目背景与动机")
para("在桌面角色扮演游戏中，主持人（Dungeon Master, DM）既是叙述者又是裁判：负责描述场景、"
     "扮演 NPC、裁定规则、引导故事推进。AI Dungeon Master 的目标就是用 AI 系统实现这一角色。"
     "设计过程中，两个关键缺陷推动了架构决策：")
bullet("纯 LLM 驱动的叙事可以凭空捏造结果。没有机械规则层时，『战斗伤害』就是模型随手写的数字，"
       "奖励、血量变化与判定都会偏离任何固定规则，造成数值漂移。", bold_prefix="问题一 · 结果失真：")
bullet("手工编写的剧情脚本无法支撑开放式的自由游玩，而开放性是桌面游戏可反复游玩（重玩性）的根本来源。",
       bold_prefix="问题二 · 不可扩展：")
para("我们的答案是对关注点进行严格分离——LLM 只负责叙事，Python 只负责计算。"
     "两者在一个结构化的『权威结算块（authoritative resolution block）』处汇合：该结算块被注入叙事提示词，"
     "模型被禁止改动其中的数值。LLM 永不发明伤害或判定结果，引擎永不撰写散文。")

# ============================= 3 核心设计理念 =============================
h1("三、核心设计理念")
make_table(
    ["理念", "含义", "实现方式"],
    [
        ["引擎数值权威", "战斗数值直接写入游戏状态，LLM 提出的 HP/MP 事件在战斗中被过滤",
         "提示词契约 + 事件过滤双保险"],
        ["回合幂等与 RNG 连续", "红线触发重写叙事时重跑管线，但复用同一结算，防止重复掷骰或重复消耗道具",
         "引擎为已结算回合盖章；战斗 RNG 状态随存档持久化"],
        ["隐秘掷骰分级", "玩家发起的骰子公开；NPC 豁免/潜行/对抗判定为隐秘，玩家只见占位符",
         "确定性规则判定可见性；DM 视角端点提供完整日志"],
        ["模型提议，代码裁决", "AI 生成的提议永不单方面修改官方数据",
         "规则 Agent 可零 LLM 否决非法行动"],
    ],
    widths=[3.4, 7.0, 4.8],
)

# ============================= 4 系统架构 =============================
h1("四、系统架构")
para("系统采用三层架构：Web 前端（React + TypeScript）、FastAPI 后端（REST + WebSocket）与 "
     "Engine 核心（Python 确定性逻辑），数据层由 YAML 模组、JSON 状态与可选 SQLite 数据库组成，"
     "LLM 调用统一走 DeepSeek API（OpenAI 兼容）。")

h2("4.1 前端层（React + TypeScript）")
para("前端构建在 React + TypeScript 之上，使用 Zustand 管理全局状态。主要页面包括模组选择页、"
     "角色创建页与游戏主界面；核心组件覆盖聊天面板、角色/状态/NPC 关系侧栏、命令工具栏、存档管理、"
     "海龟汤 Gate 解锁进度条、答案卡片、消息列表与玩家输入栏。游戏循环通过 WebSocket 实时通信，"
     "前端通过 useGameApi() 与 useGameSocket() 两个 Hook 分别承载 HTTP 与长连接。")

h2("4.2 后端 API 层（FastAPI）")
para("后端基于 FastAPI 提供 REST 接口与会话管理：/api/modules 获取模组列表、/api/game/* 处理开新档与读档、"
     "/api/characters 管理角色、/api/settings 配置 API 连接、/api/game/roll_log 向 DM 视图提供完整骰子日志。"
     "游戏主循环运行在 WebSocket 通道上：客户端发送 player_input / item_action / level_up 消息，"
     "服务端回传 narrative / state_update / secret_roll / level_up_available 等消息。")

h2("4.3 Engine 核心层（Python 确定性逻辑）")
make_table(
    ["模块", "职责", "关键特性"],
    [
        ["game_state.py", "游戏状态 CRUD", "唯一事实来源，JSON 持久化"],
        ["dm_agent.py", "LLM 调用与叙事生成", "构建三层 prompt，解析事件 JSON"],
        ["event_processor.py", "事件应用", "物品/NPC/数值范围校验 + 去重"],
        ["memory_manager.py", "三层记忆压缩", "短期→摘要→存档，每 8 轮压缩"],
        ["checkpoint.py", "章节检查点评估", "硬条件谓词 + 软条件 LLM 校准"],
        ["alignment.py", "LLM 软条件校准", "低温（0.3）判定章节推进"],
        ["turtle_soup_agent.py", "海龟汤答案裁定", "是/不是/现在不能说"],
        ["turtle_soup_loop.py", "海龟汤游戏循环", "Gate 解锁与章节推进"],
        ["script_loader.py", "YAML 与条件加载", "沙箱 eval，__builtins__ 清空"],
        ["db_manager.py", "SQLite 数据库外挂", "快照/日志/分析（可选）"],
    ],
    widths=[3.8, 5.0, 6.4],
)

h2("4.4 多 Agent 管线")
para("每一回合，玩家输入依次经过七个 Agent 的处理，形成一条可解释的流水线：")
para("player_input → action_analysis（意图解析）→ rule（零 LLM 否决非法行动）→ combat（零 LLM "
     "D&D 5e 结算，直接写入状态）→ npc（态度与对白）→ world_lore（规则库 RAG 检索）→ narrative"
     "（叙事生成，必须遵守权威结算块）→ status（事件形状校验）→ 事件处理 → 检查点评估 → 记忆压缩 → 存档。",
     indent=12)
para("确定性 Agent（rule、combat、status）可以在任何叙事生成之前短路整个管线，"
     "例如非法使用未拥有的物品会被直接拦截，LLM 根本不会参与。")

h2("4.5 数据层与 LLM 层")
bullet("模组内容：modules/<id>/ 下以 YAML 声明 manifest（game_mode 等元数据）、story（世界设定与默认状态）、"
       "npcs（NPC 数据库）、chapters（章节的演绎指南、Gate、答案规则与检查点）。", bold_prefix="模组结构：")
bullet("游戏状态：data/saves/<module_id>/save_game.json 保存玩家、背包、世界、关系与进度；"
       "session_memory.json 保存三层记忆。", bold_prefix="状态与记忆：")
bullet("LLM 服务：默认 DeepSeek（https://api.deepseek.com），OpenAI 兼容 SDK，指数退避重试；"
       "叙事生成温度为 0.8（创意），检查点校准温度为 0.3（严谨）。", bold_prefix="LLM 配置：")
bullet("本地化：支持简体/繁体/English，启动时选择语言，模组可提供 locales/ 覆盖层。", bold_prefix="国际化：")

# ============================= 5 两大游戏模式 =============================
h1("五、两大游戏模式")
h2("5.1 RPG 模式")
para("RPG 模式为自由行动、战斗、探索、事件驱动的冒险模式。玩家输入后，行动解析 Agent 识别意图，"
     "规则 Agent 否决非法行动，战斗 Agent 按 D&D 5e 规则结算（掷骰、HP、XP），NPC Agent 演绎角色，"
     "世界知识 Agent 从规则库检索设定，叙事 Agent 生成中文叙事，状态 Agent 校验事件形状。"
     "随后事件处理器更新状态，检查点模块评估是否推进章节，记忆管理器压缩长程上下文，最终 JSON + SQLite 双写持久化。")

h2("5.2 海龟汤（Lateral Thinking）模式")
para("海龟汤是一种 20 问侦探谜题：玩家只能提问，系统回答『是 / 不是 / 现在不能说』。"
     "答案由 turtle_soup_agent 依据 answer_rules 规则库与 LLM 共同裁定；游戏通过 Gate 机制推进章节——"
     "当玩家提出的问题组合命中章节所需的 Gate 条件，即解锁下一章节。系统支持终章继续抉择与提示预算。")
para("引擎与内容解耦：模组在 manifest 中声明 game_mode，RPG 模组激活 D&D 5e 引擎，海龟汤模组运行问答循环。"
     "D&D 引擎对非 RPG 模式干净短路（分别检查游戏模式、D&D 角色、战斗存在性），两种模式共享同一运行时互不干扰。")

# ============================= 6 D&D 5e 规则引擎 =============================
h1("六、D&D 5e（2024）规则引擎")
para("规则引擎位于 engine/dnd5e/，由十个纯确定性函数模块组成，实现了桌面规则中六个核心子系统："
     "升级、战斗、隐秘掷骰、法术选择、装备与道具使用。2024 版《玩家手册》（XPHB）是唯一规则权威。")
make_table(
    ["子系统", "覆盖内容"],
    [
        ["掷骰引擎", "表达式解析（2d6+3）、优势/劣势、暴击翻倍、可播种可审计的持久骰子日志"],
        ["战斗引擎", "先攻（2024 突袭劣势）、攻击检定（1d20+熟练+属性 vs AC；天然 20 翻倍、天然 1 必失）、双武器、重武器门槛、死亡豁免、力竭"],
        ["武器精通", "八种 Weapon Masteries：Cleave/Graze/Nick/Push/Sap/Slow/Topple/Vex"],
        ["怪物 AI", "依据 2025 怪物图鉴卡牌（503 条，构建期解析攻击标签）选择最高期望伤害行动"],
        ["隐秘掷骰", "玩家攻击公开；NPC 豁免/潜行/对抗为隐秘，玩家只见占位符，DM 视图可见全文"],
        ["升级引擎", "XP 表（20 级后每 3 万 XP 一个专长）、五步升级流程、法术位表（全/半/契约施法者）、属性提升、19 级 Epic Boon"],
        ["装备引擎", "2024 护甲公式、护甲训练、双持规则、同调上限 3、负重、治疗药水为附赠动作"],
        ["角色创建", "背景属性加值与起源专长、真正的 27 点购点、圣武士/游侠 1 级法术位"],
    ],
    widths=[3.2, 12.0],
)

h3("2014 → 2024 关键规则差异（均已实现并对照本地知识库验证）")
make_table(
    ["系统", "2014", "2024（已实现）"],
    [
        ["突袭", "跳过首回合", "先攻劣势"],
        ["属性值", "种族加值", "背景 +2/+1 或 +1/+1/+1；种族不提供"],
        ["背景", "技能/装备", "额外授予起源专长"],
        ["圣武士/游侠", "2 级施法", "1 级即得法术位（炼金师进度）"],
        ["19 级", "属性提升", "史诗祝福（Epic Boon）"],
        ["药水", "一个动作", "附赠动作（治疗药水 2d4+2）"],
        ["力竭", "静态 6 级效果", "叠加等级：每级 d20 检定 -2×级、速度 -5ft×级、6 级死亡"],
        ["武器", "——", "八种武器精通"],
        ["护甲", "熟练", "护甲训练"],
    ],
    widths=[3.0, 4.2, 8.0],
)

# ============================= 7 知识库与数据管线 =============================
h1("七、知识库与数据管线")
para("本地 5etools-cn 中文规则库是唯一的规则来源。其索引文件 data/rules_index.json 收录 8,761 条记录"
     "（4,539 怪物 / 2,428 物品 / 936 法术 / 276 专长 / 161 背景 / 160 种族 / 30 状态 / 30 职业），"
     "基于 CJK 二元组倒排索引实现轻量级 RAG 检索。")
para("构建脚本将 2024 版结构化数据抽取到 data/5e/：13 张职业表（法术位表、每级特性、ASI/Epic Boon）、"
     "16 个背景、10 个种族、77 个专长、391 个法术、503 张怪物卡、13 件护甲与 8 种武器精通、规则常量。")
para("知识库的三个数据缺口被显式补齐：", space_after=2)
bullet("法术不携带职业归属——手工整理的职业-法术对照表与自动抽取的 {\\@spell} 引用合并，测试锁定 391/391 覆盖。",
       bold_prefix="缺口一 · 法术职业归属：")
bullet("怪物攻击以内联 {\\@hit 4}{\\@damage 1d4+2} 标签呈现——用正则解析并带 CR 兜底。",
       bold_prefix="缺口二 · 怪物攻击标签：")
bullet("2025 怪物不携带 XP——经典 CR→XP 表被测试锁定，同时存储 2024 DMG 预算用于遭遇设计。",
       bold_prefix="缺口三 · 怪物 XP：")
para("幂等的规范化迁移逻辑可平滑升级旧存档（3 属性、旧装备形状），对非 D&D 模组零影响。")

# ============================= 8 记忆与章节推进 =============================
h1("八、记忆管理与章节推进")
h3("8.1 三层记忆机制")
bullet("短期记忆（最近 10 轮）：实时保存，用于 LLM 上下文构建。")
bullet("摘要：每 8 轮由 LLM 将前 8 轮压缩为最小化摘要，保留关键情节点。")
bullet("存档：完整会话日志，用于分析与回放。")
h3("8.2 检查点与章节推进")
para("检查点模块评估章节完成条件：硬条件为确定性谓词（如位置、剧情旗标、行动），"
     "软条件由低温（0.3）LLM 校准判定；当置信度超过 0.6 阈值时推进章节并自动保存，"
     "低于阈值则保持『未变化』，避免误判。")

# ============================= 9 测试与评估 =============================
h1("九、测试与评估")
h2("9.1 自动化验证（142 项测试全部通过）")
para("测试套件以确定性方式锁定规则引擎：同种子掷骰复现、暴击翻倍与天然 1 必失、死亡豁免边界、"
     "突袭先攻劣势、力竭 6 级死亡、三张法术位表、XP 表边界、2024 护甲 AC 公式、同调上限、"
     "隐秘掷骰遮盖、规范化幂等。数据完整性测试锁定 data/5e 规模与 391/391 法术覆盖。")
make_table(
    ["测试模块", "锁定的属性"],
    [
        ["test_dnd5e_dice / combat", "种子复现、优势/劣势、暴击×2 骰、天然 1、死亡豁免、突袭劣势、RNG 连续性回归"],
        ["test_dnd5e_leveling", "XP 边界、固定 HP、法术位表、ASI 等级、19 级 Epic Boon"],
        ["test_dnd5e_equipment / spells / normalize", "护甲 AC、护甲训练、双持、同调≤3、药水 2d4+2、法术 DC、旧存档迁移"],
        ["test_dnd5e_integration", "结算器、意图推断、管线注入、HP 事件过滤"],
        ["15 个回归模块", "Agent / 编排器 / 检查点 / 数据库 / 存档 / 国际化"],
    ],
    widths=[5.8, 9.4],
)

h2("9.2 端到端实测与缺陷修复")
para("使用真实 LLM 与真实掷骰的完整实测验证了闭环：攻击检定 d20=23 vs AC 15 命中、"
     "伤害 13（2d6+3）使地精武者 HP 归零，治疗药水 2d4+2=7 回复生命——引擎结算与叙事描述始终一致，"
     "模型只描述、从不发明。实测暴露了四个缺陷，均以回归测试修复：")
make_table(
    ["缺陷", "修复与回归"],
    [
        ["战斗 RNG 每回合重放相同骰子", "RNG 状态随存档持久化，序列跨回合连续"],
        ["角色属性键不一致（strength vs str）引发重武器误判", "统一战斗属性短键 + 旧存档回填"],
        ["骰子日志查询回合错位（差一）", "事件处理后查询 turn_count-1"],
        ["LLM 偶发返回空内容", "客户端将空串视为失败（退避重试）+ 叙事兜底"],
    ],
    widths=[7.0, 8.2],
)

h2("9.3 可复现性")
para("引擎在给定输入下完全确定：每个随机流都可播种，测试注入或随存档持久化；引擎测试无需网络与 LLM"
     "（LLM 路径在 engine.dm_agent.call_llm 处模拟）。规则数据可由 python scripts/build_5e_data.py "
     "从内置知识库复现，构建时打印覆盖报告（如法术归属 391/391）。")

# ============================= 10 安全与打包 =============================
h1("十、安全防护与打包部署")
h2("10.1 安全防线")
make_table(
    ["层级", "措施"],
    [
        ["LLM 输出", "SYSTEM_PROMPT 铁律 + 红线关键词过滤"],
        ["事件处理", "物品/道具数量上限（10）、金币上限（50/累计 500）、NPC 名称白名单、每回合去重"],
        ["脚本加载", "沙箱隔离（__builtins__ 清空），防止不安全代码执行"],
        ["存档恢复", "自动备份（.bak）+ 双文件容错"],
        ["数据库", "SQLite ACID 事务（可选外挂）"],
    ],
    widths=[3.4, 11.8],
)
h2("10.2 打包与部署")
para("系统打包为单文件 Windows 可执行程序（AI_DM.exe，75 MB，PyInstaller）：内置规则数据、游戏模组、"
     "本地化与前端构建产物，启动时自动打开浏览器（127.0.0.1:8000）。首次运行在可执行文件旁生成可编辑的 "
     "config.yaml 与运行时数据目录，存档与 SQLite 数据库紧邻二进制存放，整个游戏文件夹可整体移动携带。")
para("启动时执行 9 项健康自检（Python 版本、API Key、配置结构、模组清单、活跃模组、规则库与 RAG 索引、"
     "D&D 数据规模、前端产物）。API 连接配置（服务商、Base URL、模型、密钥）可在界面内修改并即时生效，"
     "密钥仅以掩码显示。")

# ============================= 11 项目演进 =============================
h1("十一、相对原课程项目的深化与创新")
para("原课程项目（v1）是纯叙事式 AI DM：战斗伤害由 LLM 随手编写（提示词仅要求『使用较小伤害值』），"
     "角色卡只有三个简化属性，没有掷骰、升级与装备系统。v2 沿四个方向深化：")
bullet("v1 依赖模型可随意违反的提示词指令；v2 以确定性规则引擎替换，引擎直接把数值写入游戏状态，"
       "并在战斗时过滤 LLM 提出的 HP 事件。模型只能通过注入的『权威结算块』描述引擎结果。",
       bold_prefix="从提示词约束到确定性裁决：")
bullet("v1 的简化角色卡升级为完整 XPHB 角色模型——六项属性、XP 升级五步流程、三张法术位表、"
       "2024 护甲公式、护甲训练、八种武器精通、同调上限，以及表 6-2 中每一项 2014→2024 差异。"
       "六个子系统（升级、战斗、隐秘掷骰、法术选择、装备、道具）机制完备。",
       bold_prefix="从三个属性到完整 2024 规则：")
bullet("v2 新增基于本地 5etools-cn 的已验证数据管线：8,761 条 RAG 索引、data/5e 构建期抽取"
       "（391 法术、503 怪物卡、13 张职业表）、锁定 391/391 覆盖的职业-法术对照表、"
       "带 CR 兜底的怪物攻击标签解析。",
       bold_prefix="从手写脚本到知识库管线：")
bullet("每一次掷骰都记录在案并区分公开/隐秘可见性，战斗 RNG 状态持久化可回放，142 项测试锁定规则，"
       "系统以 75 MB 单文件可执行程序交付，附带 9 项健康检查与界面内 API 配置。",
       bold_prefix="从演示脚本到可审计、可交付的产品：")

# ============================= 12 团队分工 =============================
h1("十二、团队分工")
make_table(
    ["成员", "分工"],
    [
        ["LU Zetong", "负责测试与测试结果评审；基于 Jiang 与 Tang 的项目思路制作了精简版演示。"],
        ["Shiyang TANG", "完成后端设计。"],
        ["Zixuan JIANG", "完成其余全部工作，包括项目改进以及后端与前端的搭建。"],
    ],
    widths=[3.6, 11.6],
)

# ============================= 13 未来工作 =============================
h1("十三、未来工作")
para("当前系统已形成闭环，后续可在以下方向继续推进：短休息规则、专注（Concentration）机制、"
     "多人联机游玩，以及更丰富的表现层（地图、骰子动画）。这些方向均可在现有引擎数值权威与"
     "可审计架构之上自然延伸。")

out = r"D:\AIE1902\AI_DM\report\AI_DM项目介绍.docx"
doc.save(out)
print("saved:", out)
