"""
LLM 调用封装 — 统一接口，方便换模型。
使用 OpenAI SDK 连接 DeepSeek API（兼容接口）。

API 接入配置优先级：
  1. config.yaml llm.api_key（可视化界面"API 设置"写入，EXE 旁可编辑副本）
  2. 环境变量 DEEPSEEK_API_KEY（.env，由 main._load_dotenv 加载）
修改配置后调用 reset_client() 使新配置立即生效（无需重启）。
"""

import os
import json
import time
import yaml
from openai import OpenAI

from engine.app_paths import app_dir, resource_dir
from engine.logger import get_logger


_client: OpenAI | None = None
_logger = get_logger("llm.client")


def _resolve_config() -> dict:
    """读取 llm 配置：优先 EXE 旁可编辑副本（界面写入处）。"""
    candidates = [
        os.path.join(app_dir(), "config.yaml"),
        os.path.join(resource_dir(), "config.yaml"),
    ]
    for path in candidates:
        if os.path.isfile(path):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    return yaml.safe_load(f) or {}
            except Exception:  # noqa: BLE001
                continue
    return {}


def llm_settings() -> dict:
    """当前生效的 llm 配置（不含明文 key）。"""
    cfg = _resolve_config().get("llm", {})
    api_key = (cfg.get("api_key") or "").strip() or os.getenv("DEEPSEEK_API_KEY", "")
    return {
        "provider": cfg.get("provider") or "deepseek",
        "model": cfg.get("model") or "deepseek-chat",
        "base_url": cfg.get("base_url") or "https://api.deepseek.com",
        "api_key": api_key,
    }


def reset_client() -> None:
    """使缓存客户端失效——API 设置变更后调用，下次请求用新配置。"""
    global _client
    _client = None
    _logger.info("LLM 客户端缓存已重置，新配置下次调用生效")


def _get_client() -> OpenAI:
    """懒加载 OpenAI 客户端。config.yaml api_key 优先于环境变量。"""
    global _client
    if _client is not None:
        return _client

    settings = llm_settings()
    api_key = settings["api_key"]
    base_url = settings["base_url"]

    if not api_key:
        raise RuntimeError(
            "未找到 API Key。请在可视化界面「API 设置」中填写，"
            "或在 .env 中设置 DEEPSEEK_API_KEY，"
            "或在 config.yaml 的 llm.api_key 字段中填写。"
        )

    _client = OpenAI(api_key=api_key, base_url=base_url)
    return _client


def call_llm(
    messages: list[dict],
    temperature: float = 0.8,
    max_tokens: int = 1024,
    max_retries: int = 3,
    response_format: dict | None = None,
) -> str:
    """
    调用 LLM 并返回文本结果。

    Parameters
    ----------
    messages : 标准 OpenAI 格式的消息列表
    temperature : 生成温度
    max_tokens : 最大输出 token 数
    max_retries : 网络/API 错误时的重试次数
    response_format : 可选，如 {"type": "json_object"} 强制 JSON 输出

    Returns
    -------
    str : 模型返回的文本内容
    """
    client = _get_client()

    kwargs = dict(
        model=llm_settings()["model"],
        messages=messages,
        temperature=temperature,
        max_tokens=max_tokens,
    )
    if response_format is not None:
        kwargs["response_format"] = response_format

    last_error = None
    for attempt in range(1, max_retries + 1):
        try:
            resp = client.chat.completions.create(**kwargs)
            content = resp.choices[0].message.content
            if not content or not content.strip():
                # 空串与 None 都视为失败（DeepSeek 偶发返回空内容）
                raise ValueError("LLM 返回了空内容")
            return content.strip()
        except Exception as e:
            last_error = e
            if attempt < max_retries:
                wait = 2 ** attempt
                _logger.warning("LLM 第 %s 次调用失败: %s，%ss 后重试", attempt, e, wait)
                time.sleep(wait)

    _logger.error("LLM 调用在 %s 次重试后仍然失败: %s", max_retries, last_error)
    raise RuntimeError(f"LLM 调用在 {max_retries} 次重试后仍然失败: {last_error}")
