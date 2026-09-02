# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller 打包配置：AI_DM 一键启动 EXE（单文件）。

构建: pyinstaller AI_DM.spec --noconfirm --clean
产物: dist/AI_DM.exe（运行数据写入 EXE 旁目录）
"""

import os

project_root = os.path.abspath(SPECPATH)

datas = [
    (os.path.join(project_root, "config.yaml"), "."),
    (os.path.join(project_root, "modules"), "modules"),
    (os.path.join(project_root, "locales"), "locales"),
    (os.path.join(project_root, "frontend", "dist"), "frontend/dist"),
    (os.path.join(project_root, "data", "rules_index.json"), "data"),
    (os.path.join(project_root, "data", "game_state_template.json"), "data"),
    (os.path.join(project_root, "data", "5e"), "data/5e"),
    (os.path.join(project_root, "scripts", "check_health.py"), "scripts"),
]

hiddenimports = [
    # uvicorn 运行时子模块
    "uvicorn.logging",
    "uvicorn.loops.auto",
    "uvicorn.protocols.http.auto",
    "uvicorn.protocols.http.h11_impl",
    "uvicorn.protocols.websockets.auto",
    "uvicorn.protocols.websockets.websockets_impl",
    "uvicorn.lifespan.on",
    # 应用模块树
    "engine.app_paths",
    "engine.logger",
    "engine.errors",
    "engine.turtle_soup_core",
    "engine.turtle_soup_loop",
    "engine.turtle_soup_agent",
    "engine.agents.base",
    "engine.agents.prompts",
    "engine.agents.orchestrator",
    "engine.agents.action_analysis",
    "engine.agents.rule",
    "engine.agents.combat",
    "engine.agents.narrative",
    "engine.agents.status",
    "engine.agents.npc",
    "engine.agents.world_lore",
    "engine.agents.rules_index",
    # D&D 5e 确定性规则引擎（2024 XPHB）
    "engine.dnd5e.core",
    "engine.dnd5e.dice",
    "engine.dnd5e.data_loader",
    "engine.dnd5e.monster",
    "engine.dnd5e.combat",
    "engine.dnd5e.leveling",
    "engine.dnd5e.equipment",
    "engine.dnd5e.spells",
    "engine.dnd5e.normalize",
    "engine.dnd5e.resolver",
    "engine.dnd5e.intent",
    "api.server",
    "api.game_session",
    "api.routes.ws",
    "api.routes.modules",
    "api.routes.game",
    "api.routes.characters",
    "api.schemas",
    "llm.client",
    "character_creator",
    "main",
    # 第三方
    "websockets",
    "pydantic",
    "pydantic_core",
    "yaml",
    "openai",
]

excludes = [
    "streamlit",   # 仅 app.py（Streamlit UI）使用，Web 服务不需要
    "tkinter",
    "pytest",
    # anaconda 环境同时装有多个 Qt 绑定，本应用不用 Qt，全部排除
    "PyQt5",
    "PyQt6",
    "PySide2",
    "PySide6",
    "sip",
    "shiboken2",
    "shiboken6",
    "matplotlib",
    "numpy",
    "pandas",
]

a = Analysis(
    ["launcher.py"],
    pathex=[project_root],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="AI_DM",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,  # 保留控制台窗口（关闭即停止服务）
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
