"""模块相关 REST 路由。"""

from __future__ import annotations

import os

from fastapi import APIRouter, HTTPException, Request

from api.game_session import GameSession
from api.schemas import ModuleInfo, ModuleListResponse, StartGameRequest, StartGameResponse
from engine.app_paths import resource_dir
from engine.errors import ErrorCode, error_detail
from engine.script_loader import load_manifest


router = APIRouter(prefix="/api/modules", tags=["modules"])


def _modules_root() -> str:
    return os.path.join(resource_dir(), "modules")


@router.get("/", response_model=ModuleListResponse)
def list_modules() -> ModuleListResponse:
    """扫描 modules/ 目录，返回模块列表。"""
    root = _modules_root()
    modules: list[ModuleInfo] = []

    if not os.path.isdir(root):
        return ModuleListResponse(modules=[])

    for name in sorted(os.listdir(root)):
        if name.startswith("."):
            continue
        module_dir = os.path.join(root, name)
        if not os.path.isdir(module_dir):
            continue

        manifest_path = os.path.join(module_dir, "manifest.yaml")
        if not os.path.exists(manifest_path):
            continue

        try:
            manifest = load_manifest(module_dir)
        except Exception:
            continue

        module = manifest.get("module", {})
        modules.append(
            ModuleInfo(
                id=module.get("id", name),
                name=module.get("name", name),
                description=module.get("description", ""),
                game_mode=module.get("game_mode", "rpg"),
                author=module.get("author", ""),
                version=module.get("version", ""),
            )
        )

    return ModuleListResponse(modules=modules)


@router.post("/{module_id}/start", response_model=StartGameResponse)
def start_new_game(module_id: str, req: StartGameRequest, request: Request) -> StartGameResponse:
    """创建新游戏并设置为当前活跃会话。"""
    try:
        session = GameSession(module_id=module_id, language=req.language)
        data = session.start_new_game(character_name=req.character_name)
    except ValueError as err:
        raise HTTPException(status_code=400, detail=error_detail(ErrorCode.MODULE_INVALID, str(err))) from err
    except FileNotFoundError as err:
        raise HTTPException(status_code=404, detail=error_detail(ErrorCode.MODULE_NOT_FOUND, str(err))) from err
    except Exception as err:
        raise HTTPException(status_code=500, detail=error_detail(ErrorCode.UNKNOWN, f"start game failed: {err}")) from err

    request.app.state.active_session = session
    return StartGameResponse(**data)
