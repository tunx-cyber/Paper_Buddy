"""LLM 封装：OpenAI 兼容协议（默认 DeepSeek）。"""
from __future__ import annotations

from typing import TYPE_CHECKING, Iterator

from ..config import settings

if TYPE_CHECKING:
    from openai import OpenAI


class AIUnavailable(RuntimeError):
    pass


_client = None


def client() -> "OpenAI":
    """缓存的单例客户端（避免每次调用重建连接与析构异常）。"""
    global _client
    if _client is None:
        if not settings.ai_ready:
            raise AIUnavailable("未配置 LLM_API_KEY 或已关闭 AI_ENABLED")
        from openai import OpenAI  # 延迟导入：openai SDK 首次加载较慢，避免拖慢启动

        # 读超时放宽到 300s（长文本 + 推理模型首字较慢）；注意只传 float，
        # 不传 httpx.Timeout 对象，避免与 SDK 内置的 httpx 版本不兼容
        _client = OpenAI(
            api_key=settings.llm_api_key,
            base_url=settings.llm_base_url,
            timeout=300.0,
            max_retries=1,
        )
    return _client


def close_client() -> None:
    """应用退出时关闭连接（避免解释器关闭阶段触发析构异常）。"""
    global _client
    if _client is not None:
        try:
            _client.close()
        except Exception:  # noqa: BLE001
            pass
        _client = None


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


def chat_stream_events(
    messages: list[dict], model: str | None = None, temperature: float = 0.3,
    max_tokens: int = 4096,
) -> Iterator[tuple[str, str]]:
    """流式返回 (kind, text)：kind ∈ {"reasoning", "content"}。

    DeepSeek reasoner 等推理模型会先输出 reasoning_content（思考过程），
    可用于在等待最终答案时展示进度。
    """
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
        delta = chunk.choices[0].delta
        reasoning = getattr(delta, "reasoning_content", None)
        if reasoning:
            yield ("reasoning", reasoning)
        if delta.content:
            yield ("content", delta.content)
