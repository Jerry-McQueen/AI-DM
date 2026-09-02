"""角色创建与查询 REST 路由。"""

from __future__ import annotations

import os

from fastapi import APIRouter, HTTPException

from engine.app_paths import data_dir

from api.schemas import (
    CharacterCreateRequest,
    CharacterCreateResponse,
    CharacterDetailResponse,
    CharacterListResponse,
    CharacterMetaResponse,
)
from character_creator import DnD5eCharacterCreatorPlugin


router = APIRouter(prefix="/api/characters", tags=["characters"])


def _character_db_path() -> str:
    return os.path.join(data_dir(), "game.db")


def _creator() -> DnD5eCharacterCreatorPlugin:
    return DnD5eCharacterCreatorPlugin(db_path=_character_db_path())


@router.get("/meta", response_model=CharacterMetaResponse)
def get_character_meta() -> CharacterMetaResponse:
    """返回角色创建所需静态选项。"""
    creator = _creator()
    return CharacterMetaResponse(
        races=sorted(list(creator.races.keys())),
        classes=sorted(list(creator.classes.keys())),
        backgrounds=sorted(list(creator.backgrounds.keys())),
    )


@router.get("/", response_model=CharacterListResponse)
def list_characters() -> CharacterListResponse:
    """列出所有已保存角色。"""
    creator = _creator()
    rows = creator.list_characters()
    items = []
    for row in rows:
        items.append(
            {
                "player_name": row.get("name", ""),
                "race": row.get("race", ""),
                "class_name": row.get("class", ""),
                "level": int(row.get("level", 1) or 1),
            }
        )
    return CharacterListResponse(characters=items)


@router.get("/{player_name}", response_model=CharacterDetailResponse)
def get_character(player_name: str) -> CharacterDetailResponse:
    """获取单个角色详情。"""
    creator = _creator()
    result = creator.get_character(player_name)
    if not result.get("success"):
        raise HTTPException(status_code=404, detail=result.get("message", "character not found"))
    data = result.get("data") or {}
    return CharacterDetailResponse(character=data)


@router.post("/", response_model=CharacterCreateResponse)
def create_character(req: CharacterCreateRequest) -> CharacterCreateResponse:
    """创建角色并保存到 SQLite。"""
    creator = _creator()

    method = req.method
    custom_scores = req.custom_scores
    if method == "custom" and not custom_scores:
        raise HTTPException(status_code=400, detail="custom method requires custom_scores")
    if method not in ("custom", "point_buy"):
        # 掷骰法不带分值；购点法允许携带前端分配结果
        custom_scores = None

    result = creator.create_character(
        player_name=req.player_name,
        race=req.race,
        class_=req.class_name,
        background=req.background,
        level=req.level,
        method="point_buy" if method == "point_buy" else "roll",
        custom_scores=custom_scores,
    )

    if not result.get("success"):
        raise HTTPException(status_code=400, detail=result.get("message", "create character failed"))

    return CharacterCreateResponse(
        ok=True,
        message=result.get("message", "角色创建成功"),
        character=result.get("data") or {},
    )
