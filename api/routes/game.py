"""游戏状态与存档相关 REST 路由。"""

from __future__ import annotations

import datetime as dt
import os

from fastapi import APIRouter, HTTPException, Request

from engine.app_paths import data_dir

from api.game_session import GameSession
from api.schemas import (
    GameStateResponse,
    GatesStatusResponse,
    HistoryResponse,
    LoadRequest,
    NewGameRequest,
    SaveInfo,
    SaveListResponse,
    StartGameResponse,
)


router = APIRouter(prefix="/api/game", tags=["game"])


def _saves_root() -> str:
    return os.path.join(data_dir(), "saves")


def _get_session(request: Request) -> GameSession:
    session = getattr(request.app.state, "active_session", None)
    if session is None:
        raise HTTPException(status_code=404, detail="No active game session")
    return session


@router.get("/state", response_model=GameStateResponse)
def get_game_state(request: Request) -> GameStateResponse:
    """获取当前活跃会话的游戏状态。"""
    session = _get_session(request)
    return GameStateResponse(**session.get_state())


@router.get("/gates", response_model=GatesStatusResponse)
def get_gates_status(request: Request) -> GatesStatusResponse:
    """获取当前海龟汤 Gate 状态。"""
    session = _get_session(request)
    return GatesStatusResponse(**session.get_gates_status())


@router.get("/roll_log")
def get_roll_log(request: Request) -> dict:
    """DM 视图：全量掷骰记录（含暗骰真值，区别于 WS 下发的脱敏版本）。"""
    session = _get_session(request)
    return session.get_roll_log()


@router.post("/save")
def save_game(request: Request) -> dict:
    """手动存档。"""
    session = _get_session(request)
    session.save()
    return {"ok": True}


@router.get("/saves", response_model=SaveListResponse)
def list_saves() -> SaveListResponse:
    """扫描 data/saves/ 目录，返回所有存档。"""
    root = _saves_root()
    saves: list[SaveInfo] = []

    if not os.path.isdir(root):
        return SaveListResponse(saves=[])

    for module_id in sorted(os.listdir(root)):
        if module_id.startswith("."):
            continue
        module_dir = os.path.join(root, module_id)
        if not os.path.isdir(module_dir):
            continue

        save_path = os.path.join(module_dir, "save_game.json")
        if not os.path.exists(save_path):
            continue

        try:
            ts = dt.datetime.fromtimestamp(os.path.getmtime(save_path), tz=dt.timezone.utc).isoformat()
        except Exception:
            ts = ""

        saves.append(
            SaveInfo(
                module_id=module_id,
                save_path=save_path,
                has_backup=os.path.exists(f"{save_path}.bak"),
                last_modified=ts,
            )
        )

    return SaveListResponse(saves=saves)


@router.post("/load", response_model=StartGameResponse)
def load_game(req: LoadRequest, request: Request) -> StartGameResponse:
    """加载已有存档。创建 GameSession 并恢复。"""
    current_session = getattr(request.app.state, "active_session", None)
    language = req.language or getattr(current_session, "language", "zh-Hans")

    try:
        session = GameSession(module_id=req.module_id, language=language)
        data = session.load_saved_game(use_backup=req.use_backup)
    except FileNotFoundError as err:
        raise HTTPException(status_code=404, detail=str(err)) from err
    except Exception as err:
        raise HTTPException(status_code=500, detail=f"load game failed: {err}") from err

    request.app.state.active_session = session
    return StartGameResponse(**data)


@router.post("/new", response_model=StartGameResponse)
def new_game(req: NewGameRequest, request: Request) -> StartGameResponse:
    """开始新游戏（对应 CLI /new）。"""
    current_session = getattr(request.app.state, "active_session", None)

    module_id = req.module_id or getattr(current_session, "module_id", None)
    if not module_id:
        raise HTTPException(status_code=400, detail="module_id is required when no active session")

    language = req.language or getattr(current_session, "language", "zh-Hans")

    try:
        session = GameSession(module_id=module_id, language=language)
        data = session.start_new_game(character_name=req.character_name)
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err)) from err
    except FileNotFoundError as err:
        raise HTTPException(status_code=404, detail=str(err)) from err
    except Exception as err:
        raise HTTPException(status_code=500, detail=f"new game failed: {err}") from err

    request.app.state.active_session = session
    return StartGameResponse(**data)


@router.get("/history", response_model=HistoryResponse)
def get_history(request: Request) -> HistoryResponse:
    """返回最近短期记忆（对应 CLI /history）。"""
    session = _get_session(request)
    try:
        rows = session.get_recent_history(limit=10)
    except Exception as err:
        raise HTTPException(status_code=500, detail=f"get history failed: {err}") from err
    return HistoryResponse(history=rows)
