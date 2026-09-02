"""WebSocket 游戏交互路由。"""

from __future__ import annotations

import asyncio
import json

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from pydantic import ValidationError

from engine.errors import ErrorCode

from api.schemas import (
    ItemActionRequest,
    LevelUpChoiceRequest,
    WSError,
    WSPlayerMessage,
)


router = APIRouter()


async def _send_error(
    websocket: WebSocket,
    message: str,
    error_code: ErrorCode = ErrorCode.UNKNOWN,
) -> None:
    payload = WSError(message=message, error_code=error_code.value).model_dump()
    await websocket.send_json(payload)


@router.websocket("/ws/game")
async def game_websocket(websocket: WebSocket) -> None:
    """核心游戏交互 WebSocket。"""
    await websocket.accept()

    while True:
        try:
            raw = await websocket.receive_json()
        except WebSocketDisconnect:
            return
        except Exception:
            await _send_error(websocket, "invalid websocket payload")
            continue

        session = getattr(websocket.app.state, "active_session", None)
        if session is None:
            await _send_error(websocket, "no active game session", ErrorCode.GAME_NOT_STARTED)
            continue

        msg_type = raw.get("type")
        content = str(raw.get("content", ""))

        # 兼容 legacy 直发 advance_chapter
        if msg_type == "advance_chapter":
            content = "advance_chapter"
            msg_type = "command"

        try:
            msg = WSPlayerMessage.model_validate({"type": msg_type, "content": content})
        except ValidationError:
            await _send_error(websocket, f"unsupported message type: {msg_type}", ErrorCode.INVALID_ACTION)
            continue

        try:
            if msg.type == "player_input":
                result = await asyncio.to_thread(
                    session.process_player_input, msg.content)
                pre_messages = result.pop("_pre_messages", []) or []
                post_messages = result.pop("_post_messages", []) or []
                # 暗骰提示在 game_response 之前推送（结果不可见）
                for pre in pre_messages:
                    await websocket.send_json(pre)
                await websocket.send_json(result)
                # 升级向导提示在 game_response 之后推送
                for post in post_messages:
                    await websocket.send_json(post)
                continue

            if msg.type == "item_action":
                result = await asyncio.to_thread(_handle_item_action, session, msg.content)
                await websocket.send_json(result)
                continue

            if msg.type == "level_up":
                result = await asyncio.to_thread(_handle_level_up, session, msg.content)
                await websocket.send_json(result)
                continue

            # msg.type == "command"
            command = msg.content.strip().lower()
            if command in {"advance_chapter", "/advance", "continue"}:
                if getattr(session, "game_mode", "") != "lateral_thinking":
                    await _send_error(websocket, "advance_chapter only supports lateral_thinking mode", ErrorCode.INVALID_ACTION)
                    continue
                result = await asyncio.to_thread(session.advance_chapter)
                await websocket.send_json(result)
                continue

            if command in {"/save", "save"}:
                await asyncio.to_thread(session.save)
                state = await asyncio.to_thread(session.get_state)
                gates = await asyncio.to_thread(session.get_gates_status)
                await websocket.send_json(
                    {
                        "type": "state_update",
                        "game_state": state.get("game_state", {}),
                        "gates_status": gates,
                    }
                )
                continue

            if command in {"/state", "state"}:
                state = await asyncio.to_thread(session.get_state)
                gates = await asyncio.to_thread(session.get_gates_status)
                await websocket.send_json(
                    {
                        "type": "state_update",
                        "game_state": state.get("game_state", {}),
                        "gates_status": gates,
                    }
                )
                continue

            await _send_error(websocket, f"unknown command: {msg.content}", ErrorCode.INVALID_ACTION)
        except Exception as err:  # noqa: BLE001 - 保证 WS 不崩
            await _send_error(websocket, str(err))


def _handle_item_action(session, content: str) -> dict:
    """装备/卸下/使用物品（D&D 5e 引擎结算）。"""
    try:
        payload = ItemActionRequest.model_validate(json.loads(content))
    except (json.JSONDecodeError, ValidationError) as err:
        return {"type": "error", "message": f"invalid item_action payload: {err}",
                "error_code": ErrorCode.INVALID_ACTION.value}
    try:
        result = session.handle_item_action(payload.model_dump())
    except Exception as err:  # noqa: BLE001
        return {"type": "error", "message": str(err)}
    return result


def _handle_level_up(session, content: str) -> dict:
    """提交升级向导选择。"""
    try:
        payload = LevelUpChoiceRequest.model_validate(json.loads(content))
    except (json.JSONDecodeError, ValidationError) as err:
        return {"type": "error", "message": f"invalid level_up payload: {err}",
                "error_code": ErrorCode.INVALID_ACTION.value}
    try:
        result = session.apply_level_up_choice(payload.model_dump())
    except Exception as err:  # noqa: BLE001
        return {"type": "error", "message": str(err)}
    return result
