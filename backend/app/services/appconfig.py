"""应用级配置读写：在界面里修改 LLM 配置，并持久化到用户目录的 .env。"""
from __future__ import annotations

import re

from ..config import ROOT, settings

ENV_PATH = ROOT / ".env"


def _write_env(updates: dict[str, str]) -> None:
    lines = ENV_PATH.read_text(encoding="utf-8").splitlines() if ENV_PATH.exists() else []
    pending = dict(updates)
    out: list[str] = []
    for ln in lines:
        m = re.match(r"^\s*([A-Z0-9_]+)\s*=", ln)
        if m and m.group(1) in pending:
            key = m.group(1)
            out.append(f"{key}={pending.pop(key)}")
        else:
            out.append(ln)
    for key, value in pending.items():
        out.append(f"{key}={value}")
    ENV_PATH.write_text("\n".join(out).rstrip() + "\n", encoding="utf-8")


def update_llm_settings(
    api_key: str | None = None,
    base_url: str | None = None,
    model: str | None = None,
    reasoning_model: str | None = None,
) -> dict:
    """更新 LLM 配置：立即生效（当前进程）+ 写入 .env（下次启动仍生效）。"""
    updates: dict[str, str] = {}
    if api_key is not None and api_key.strip():
        key = api_key.strip()
        settings.llm_api_key = key
        updates["LLM_API_KEY"] = key
    if base_url is not None and base_url.strip():
        settings.llm_base_url = base_url.strip()
        updates["LLM_BASE_URL"] = settings.llm_base_url
    if model is not None and model.strip():
        settings.llm_model = model.strip()
        updates["LLM_MODEL"] = settings.llm_model
    if reasoning_model is not None and reasoning_model.strip():
        settings.llm_model_reasoning = reasoning_model.strip()
        updates["LLM_MODEL_REASONING"] = settings.llm_model_reasoning
    if updates:
        _write_env(updates)
        # 重置缓存客户端，让新配置立即生效
        from . import llm

        llm.close_client()
    return {"updated": list(updates.keys()), "ai_ready": settings.ai_ready}
