"""FastAPI API 层的 Pydantic 数据模型。"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel


# --- 模块相关 ---
class ModuleInfo(BaseModel):
    """模块列表中的单个模块信息。"""

    id: str
    name: str
    description: str
    game_mode: str
    author: str = ""
    version: str = ""


class ModuleListResponse(BaseModel):
    modules: list[ModuleInfo]


# --- 游戏状态相关 ---
class GameStateResponse(BaseModel):
    """游戏状态快照。"""

    game_state: dict[str, Any]
    state_summary: str
    current_chapter: str
    game_mode: str
    module_id: str


class GatesStatusResponse(BaseModel):
    """海龟汤 Gate 状态。"""

    chapter_id: str
    gates: list[dict[str, Any]]
    total_required: int
    unlocked_required: int
    all_required_cleared: bool


# --- 存档相关 ---
class SaveInfo(BaseModel):
    """存档列表中的单个存档。"""

    module_id: str
    save_path: str
    has_backup: bool
    last_modified: str


class SaveListResponse(BaseModel):
    saves: list[SaveInfo]


class LoadRequest(BaseModel):
    module_id: str
    use_backup: bool = False
    language: str | None = None


class NewGameRequest(BaseModel):
    module_id: str | None = None
    character_name: str | None = None
    language: str | None = None


# --- 游戏启动 ---
class StartGameRequest(BaseModel):
    language: str = "zh-Hans"
    character_name: str | None = None


class StartGameResponse(BaseModel):
    game_state: dict[str, Any]
    chapter_info: dict[str, Any]
    gates_status: dict[str, Any]
    module_info: dict[str, Any]


class HistoryTurn(BaseModel):
    player_input: str
    dm_response: str


class HistoryResponse(BaseModel):
    history: list[HistoryTurn]


# --- 角色创建/查询 ---
class CharacterMetaResponse(BaseModel):
    races: list[str]
    classes: list[str]
    backgrounds: list[str]


class CharacterListItem(BaseModel):
    player_name: str
    race: str
    class_name: str
    level: int


class CharacterListResponse(BaseModel):
    characters: list[CharacterListItem]


class CharacterDetailResponse(BaseModel):
    character: dict[str, Any]


class CharacterCreateRequest(BaseModel):
    player_name: str
    race: str
    class_name: str
    background: str
    level: int = 1
    method: Literal["roll", "point_buy", "custom"] = "roll"
    custom_scores: list[int] | None = None


class CharacterCreateResponse(BaseModel):
    ok: bool
    message: str
    character: dict[str, Any]


# --- WebSocket 消息 ---
class WSPlayerMessage(BaseModel):
    """客户端 -> 服务端。"""

    type: Literal["player_input", "command", "item_action", "level_up"] = "player_input"
    content: str


class WSGameResponse(BaseModel):
    """服务端 -> 客户端（游戏回复）。"""

    type: Literal["game_response"] = "game_response"
    answer_code: str
    answer_text: str
    narration: str
    matched_rule_id: str | None = None
    gate_triggered: str | None = None
    hint: str | None = None
    game_state: dict[str, Any]
    gates_status: dict[str, Any]
    chapter_clearable: bool | None = None
    agent_trace: list[dict[str, Any]] | None = None
    dice_log: list[dict[str, Any]] | None = None  # 本轮掷骰（secret 已脱敏）


class WSChapterAdvance(BaseModel):
    """服务端 -> 客户端（章节推进通知）。"""

    type: Literal["chapter_advance"] = "chapter_advance"
    next_chapter: str
    transition_text: str
    new_chapter_info: dict[str, Any]


class WSError(BaseModel):
    """服务端 -> 客户端（错误）。"""

    type: Literal["error"] = "error"
    message: str
    error_code: str | None = None


class WSStateUpdate(BaseModel):
    """服务端 -> 客户端（状态主动推送）。"""

    type: Literal["state_update"] = "state_update"
    game_state: dict[str, Any]
    gates_status: dict[str, Any]


# --- D&D 5e 扩展消息 ---
class WSSecretRoll(BaseModel):
    """服务端 -> 客户端：DM 暗骰占位提示（无结果）。"""

    type: Literal["secret_roll"] = "secret_roll"
    label: str = "DM 进行了一次暗骰"
    count: int = 1


class WSLevelUpAvailable(BaseModel):
    """服务端 -> 客户端：升级待办（候选列表由引擎预生成）。"""

    type: Literal["level_up_available"] = "level_up_available"
    pending: dict[str, Any]


class ItemActionRequest(BaseModel):
    """客户端 -> 服务端：装备/卸下/使用物品。content 为 JSON 字符串。"""

    action: Literal["equip", "unequip", "use"] = "use"
    item: str
    slot: str | None = None


# --- 设置：LLM API 接入 ---
class LlmSettingsResponse(BaseModel):
    """当前 LLM 接入配置（API Key 脱敏）。"""

    provider: str = "deepseek"
    model: str = "deepseek-chat"
    base_url: str = "https://api.deepseek.com"
    api_key_masked: str = ""
    has_key: bool = False


class LlmSettingsUpdate(BaseModel):
    """更新 LLM 接入配置。api_key 传空串 = 保持原值。"""

    provider: str | None = None
    model: str | None = None
    base_url: str | None = None
    api_key: str | None = None


class LevelUpChoiceRequest(BaseModel):
    """客户端 -> 服务端：升级向导选择。content 为 JSON 字符串。"""

    hit_points: Literal["roll", "fixed"] | None = None
    spells: list[str] = []
    asi: str | None = None
    feat: str | None = None
    replace_spell: str | None = None
