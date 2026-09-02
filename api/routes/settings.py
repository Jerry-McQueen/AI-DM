"""系统设置 REST 路由（LLM API 接入配置）。

写入 EXE 旁可编辑的 config.yaml（main.save_config 处理路径解析），
修改后 reset_client() 使新配置立即生效。
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from llm.client import llm_settings, reset_client
from main import load_config, save_config

from api.schemas import LlmSettingsResponse, LlmSettingsUpdate

router = APIRouter(prefix="/api/settings", tags=["settings"])


def _mask_key(key: str) -> str:
    """脱敏显示：仅保留前 6 后 4 位。"""
    key = (key or "").strip()
    if len(key) <= 12:
        return "••••" if key else ""
    return f"{key[:6]}••••{key[-4:]}"


@router.get("/llm", response_model=LlmSettingsResponse)
def get_llm_settings() -> LlmSettingsResponse:
    """当前 LLM 接入配置（API Key 脱敏）。"""
    settings = llm_settings()
    return LlmSettingsResponse(
        provider=settings["provider"],
        model=settings["model"],
        base_url=settings["base_url"],
        api_key_masked=_mask_key(settings["api_key"]),
        has_key=bool(settings["api_key"]),
    )


@router.post("/llm", response_model=LlmSettingsResponse)
def update_llm_settings(req: LlmSettingsUpdate) -> LlmSettingsResponse:
    """保存 LLM 接入配置；api_key 传空串表示保持原值不变。"""
    config = load_config()
    llm = config.setdefault("llm", {})
    current = llm_settings()

    if req.base_url and req.base_url.strip():
        llm["base_url"] = req.base_url.strip()
    if req.model and req.model.strip():
        llm["model"] = req.model.strip()
    if req.provider and req.provider.strip():
        llm["provider"] = req.provider.strip()
    if req.api_key and req.api_key.strip() and "••••" not in req.api_key:
        # 界面回传的是脱敏占位时不更新；真填了新值才覆盖
        llm["api_key"] = req.api_key.strip()

    try:
        save_config(config)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"配置写入失败: {exc}")

    reset_client()

    settings = llm_settings()
    return LlmSettingsResponse(
        provider=settings["provider"],
        model=settings["model"],
        base_url=settings["base_url"],
        api_key_masked=_mask_key(settings["api_key"]),
        has_key=bool(settings["api_key"]),
    )
