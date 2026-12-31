"""LLM 封装：OpenAI 兼容协议（默认 DeepSeek）。"""
from __future__ import annotations

from typing import TYPE_CHECKING, Iterator

from ..config import settings

if TYPE_CHECKING:
    from openai import OpenAI


class AIUnavailable(RuntimeError):
    pass


def client() -> "OpenAI":
    if not settings.ai_ready:
        raise AIUnavailable("未配置 LLM_API_KEY 或已关闭 AI_ENABLED")
    from openai import OpenAI  # 延迟导入：openai SDK 首次加载较慢，避免拖慢启动

    return OpenAI(api_key=settings.llm_api_key, base_url=settings.llm_base_url, timeout=120)


def chat(messages: list[dict], model: str | None = None, temperature: float = 0.3,
         max_tokens: int = 2048) -> str:
    c = client()
    resp = c.chat.completions.create(
        model=model or settings.llm_model,
        messages=messages,
        temperature=temperature,
        max_tokens=max_tokens,
    )
    return (resp.choices[0].message.content or "").strip()


def chat_stream(messages: list[dict], model: str | None = None, temperature: float = 0.3,
                max_tokens: int = 4096) -> Iterator[str]:
    c = client()
    stream = c.chat.completions.create(
        model=model or settings.llm_model,
        messages=messages,
        temperature=temperature,
        max_tokens=max_tokens,
        stream=True,
    )
    for chunk in stream:
        if not chunk.choices:
            continue
        delta = chunk.choices[0].delta.content
        if delta:
            yield delta
