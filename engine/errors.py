"""统一错误码（D3 工程化）。

API 返回结构统一为 {error_code, message}，前端可按 code 区分错误类型。
代码段：1xxx 模块 / 2xxx 游戏会话 / 3xxx LLM / 4xxx 数据存储 / 9xxx 未知
"""

from __future__ import annotations

from enum import Enum


class ErrorCode(str, Enum):
    # 模块
    MODULE_NOT_FOUND = "AI_DM_1001"
    MODULE_INVALID = "AI_DM_1002"
    # 游戏会话
    GAME_NOT_STARTED = "AI_DM_2001"
    INPUT_TOO_SHORT = "AI_DM_2002"
    INVALID_ACTION = "AI_DM_2003"
    # LLM
    LLM_FAILED = "AI_DM_3001"
    # 数据存储
    SAVE_FAILED = "AI_DM_4001"
    LOAD_FAILED = "AI_DM_4002"
    # 未知
    UNKNOWN = "AI_DM_9999"


def error_detail(code: ErrorCode, message: str) -> dict:
    """构造统一错误结构。"""
    return {"error_code": code.value, "message": message}
