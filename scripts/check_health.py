"""项目健康自检。

检查项：
  1. Python 版本 ≥ 3.10
  2. DeepSeek API Key（.env 或 config.yaml）
  3. 游戏模块清单（manifest 必需字段 / story / chapters）
  4. 当前 active_module 可解析
  5. 5etools-cn 规则库引用 + RAG 索引（A5 二期）
  6. 前端构建产物（dist）

用法:
  python scripts/check_health.py
退出码：存在 ❌ 时返回 1。
"""

from __future__ import annotations

import os
import sys

import yaml

# Windows 控制台默认 GBK：✅/❌ 等符号会 UnicodeEncodeError，统一重配 UTF-8
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from engine.app_paths import app_dir, resource_dir  # noqa: E402

PROJECT_DIR = resource_dir()
VALID_MODES = {"rpg", "lateral_thinking"}

RESULTS: list[tuple[str, bool, str]] = []  # (name, ok, detail)
ERROR = False


def check(name: str, ok: bool, detail: str = "") -> None:
    global ERROR
    if not ok:
        ERROR = True
    RESULTS.append((name, ok, detail))


# ----------------------------------------------------------------------
def load_config() -> dict:
    path = os.path.join(PROJECT_DIR, "config.yaml")
    with open(path, encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def check_python():
    v = sys.version_info
    ok = (v.major, v.minor) >= (3, 10)
    check("Python 版本", ok, f"{v.major}.{v.minor}.{v.micro}（需 ≥3.10）")


def check_api_key():
    key = ""
    # 打包后 .env 在 EXE 旁（app_dir）；开发模式在项目根（resource_dir 即项目根）
    for base in (app_dir(), resource_dir()):
        env_path = os.path.join(base, ".env")
        if not os.path.isfile(env_path):
            continue
        with open(env_path, encoding="utf-8") as fh:
            for line in fh:
                if line.strip().startswith("DEEPSEEK_API_KEY="):
                    key = line.strip().split("=", 1)[1].strip().strip('"').strip("'")
                    break
        if key:
            break
    if not key:
        try:
            key = load_config().get("llm", {}).get("api_key", "")
        except Exception:  # noqa: BLE001
            key = ""
    check("DeepSeek API Key", bool(key), "已配置" if key else "EXE 旁 .env 中未设置 DEEPSEEK_API_KEY")


def check_modules():
    mods_root = os.path.join(PROJECT_DIR, "modules")
    if not os.path.isdir(mods_root):
        check("模块目录", False, "modules/ 不存在")
        return
    names = sorted(d for d in os.listdir(mods_root)
                   if os.path.isdir(os.path.join(mods_root, d)))
    if not names:
        check("模块目录", False, "modules/ 为空")
        return

    problems: list[str] = []
    for name in names:
        mdir = os.path.join(mods_root, name)
        manifest_path = os.path.join(mdir, "manifest.yaml")
        if not os.path.isfile(manifest_path):
            problems.append(f"{name}: 缺 manifest.yaml")
            continue
        try:
            with open(manifest_path, encoding="utf-8") as fh:
                manifest = yaml.safe_load(fh) or {}
        except Exception as exc:  # noqa: BLE001
            problems.append(f"{name}: manifest 解析失败 {exc}")
            continue
        module = manifest.get("module", {})
        mid = module.get("id")
        if not mid:
            problems.append(f"{name}: 缺 module.id")
            continue
        if module.get("game_mode") not in VALID_MODES:
            problems.append(f"{name}({mid}): game_mode 非法: {module.get('game_mode')}")
        if not os.path.isfile(os.path.join(mdir, "story.yaml")):
            problems.append(f"{name}({mid}): 缺 story.yaml")
        entry = module.get("entry_chapter")
        if entry and not os.path.isfile(os.path.join(mdir, "chapters", f"{entry}.yaml")):
            problems.append(f"{name}({mid}): entry_chapter {entry!r} 的章节文件缺失")

    if problems:
        check("模块清单", False, "; ".join(problems))
    else:
        check("模块清单", True, f"{len(names)} 个模块均有效")


def check_active_module():
    try:
        config = load_config()
    except Exception as exc:  # noqa: BLE001
        check("active_module", False, f"config.yaml 解析失败: {exc}")
        return
    am = config.get("active_module", "")
    if not am:
        check("active_module", False, "未配置 active_module")
        return
    mdir = os.path.join(PROJECT_DIR, "modules", am)
    if not os.path.isdir(mdir):
        check("active_module", False, f"{am!r} 无对应目录 modules/{am}")
        return
    check("active_module", True, f"modules/{am}")


def check_reference():
    ref = os.path.join(PROJECT_DIR, "reference", "5etools-cn", "data")
    idx = os.path.join(PROJECT_DIR, "data", "rules_index.json")
    index_ok = os.path.isfile(idx)
    if not os.path.isdir(ref):
        if index_ok:
            # 打包场景：索引已内置，reference 仅重建索引时需要（警告级别，不算失败）
            check("5e 规则库", True, "未随包（RAG 使用内置索引；重建需克隆 reference/5etools-cn）")
        else:
            check("5e 规则库", False, "reference/5etools-cn 未克隆（RAG 不可用）。"
                  "执行: git clone --depth 1 --branch cn2.0 https://github.com/tjliqy/5etools-cn.git reference/5etools-cn")
    else:
        check("5e 规则库", True, "reference/5etools-cn/data 就绪")
    if index_ok:
        size_mb = os.path.getsize(idx) / 1024 / 1024
        check("RAG 索引", True, f"data/rules_index.json ({size_mb:.1f} MB)")
    else:
        check("RAG 索引", False, "data/rules_index.json 缺失。执行: python scripts/build_rules_index.py")


def check_dnd5e_data():
    """D&D 5e 引擎数据（data/5e/）：打包后为战斗/升级/装备引擎的数值来源。"""
    import json as _json

    base = os.path.join(PROJECT_DIR, "data", "5e")
    required = {
        "class_tables.json": 12,   # ≥12 个 XPHB 职业
        "spells.json": 391,        # 391 条 XPHB 法术
        "monsters.json": 500,      # ≥500 个 XMM 怪物
        "spell_lists.json": None,
        "items.json": None,
        "conditions.json": None,
        "rules_misc.json": None,
        "backgrounds.json": 16,
        "species.json": 10,
        "feats.json": None,
    }
    missing = [f for f in required if not os.path.isfile(os.path.join(base, f))]
    if missing:
        check("D&D5e 数据", False, "data/5e 缺失: " + ", ".join(missing) +
              "。执行: python scripts/build_5e_data.py")
        return
    problems = []
    for fname, min_count in required.items():
        if min_count is None:
            continue
        try:
            with open(os.path.join(base, fname), encoding="utf-8") as fh:
                data = _json.load(fh)
            if isinstance(data, list) and len(data) < min_count:
                problems.append(f"{fname} 条目不足 ({len(data)} < {min_count})")
        except Exception as exc:  # noqa: BLE001
            problems.append(f"{fname} 解析失败: {exc}")
    if problems:
        check("D&D5e 数据", False, "; ".join(problems))
    else:
        check("D&D5e 数据", True, "战斗/升级/装备引擎数据就绪")


def check_frontend():
    dist = os.path.join(PROJECT_DIR, "frontend", "dist")
    if os.path.isdir(dist):
        check("前端产物", True, "frontend/dist 就绪")
    else:
        check("前端产物", False, "frontend/dist 缺失（Web 无界面）。执行: cd frontend && npm run build")


def check_config():
    """校验 config.yaml 必需字段。"""
    try:
        config = load_config()
    except Exception as exc:  # noqa: BLE001
        check("配置结构", False, f"config.yaml 解析失败: {exc}")
        return

    problems = []
    if not isinstance(config.get("active_module"), str) or not config["active_module"]:
        problems.append("缺 active_module")
    i18n = config.get("i18n")
    if not isinstance(i18n, dict) or not i18n.get("default_language"):
        problems.append("i18n.default_language 缺失")
    llm = config.get("llm")
    if not isinstance(llm, dict) or not llm.get("model"):
        problems.append("llm.model 缺失")
    game = config.get("game")
    if not isinstance(game, dict):
        problems.append("game 段缺失")
    agents = config.get("agents")
    if isinstance(agents, dict) and not agents.get("enabled"):
        problems.append("agents.enabled 为空（多 Agent 管线全停）")

    if problems:
        check("配置结构", False, "; ".join(problems))
    else:
        check("配置结构", True, "config.yaml 必需字段齐全")


# ----------------------------------------------------------------------
def run_checks() -> list[tuple[str, bool, str]]:
    """运行全部检查，返回 (name, ok, detail) 列表（供脚本与启动集成复用）。"""
    global RESULTS, ERROR
    RESULTS = []
    ERROR = False
    check_python()
    check_api_key()
    check_config()
    check_modules()
    check_active_module()
    check_reference()
    check_dnd5e_data()
    check_frontend()
    return RESULTS


def print_report(results: list[tuple[str, bool, str]]) -> int:
    print(f"{'AI-DM 健康自检':=^52}")
    for name, ok, detail in results:
        mark = "✅" if ok else "❌"
        print(f"  {mark} {name:12s}  {detail}")
    print("=" * 54)
    failed = sum(1 for _, ok, _ in results if not ok)
    print(f"结果: {len(results) - failed}/{len(results)} 通过"
          + ("  ·  存在需修复项" if failed else "  ·  一切正常"))
    return 1 if failed else 0


def warn_failures(results: list[tuple[str, bool, str]]) -> None:
    """启动集成：仅打印未通过项作为警告（不阻断）。"""
    failed = [r for r in results if not r[1]]
    if failed:
        print("⚠️  健康自检发现以下问题：")
        for name, _ok, detail in failed:
            print(f"    - {name}: {detail}")
    else:
        print("✅ 健康自检通过")


def main() -> int:
    return print_report(run_checks())


if __name__ == "__main__":
    sys.exit(main())
