"""FastAPI 主应用。"""

from __future__ import annotations

import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from api.routes import characters, game, modules, settings, ws
from engine.app_paths import resource_dir


app = FastAPI(title="AI Dungeon Master", version="1.0.0")

# 全局 session 存储（单用户模式）
app.state.active_session = None

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(modules.router)
app.include_router(game.router)
app.include_router(characters.router)
app.include_router(settings.router)
app.include_router(ws.router)

frontend_dist = os.path.join(resource_dir(), "frontend", "dist")
if os.path.isdir(frontend_dist):
    app.mount("/", StaticFiles(directory=frontend_dist, html=True), name="frontend")
