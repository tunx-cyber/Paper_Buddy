"""应用级配置读写：界面中修改的设置立即生效（能热更新的）并持久化到用户目录的 .env。"""
from __future__ import annotations

import re
import shutil
from pathlib import Path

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
        settings.llm_api_key = api_key.strip()
        updates["LLM_API_KEY"] = settings.llm_api_key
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


def update_source_settings(
    arxiv_categories: str | None = None,
    venues: str | None = None,
    feed_window_days: int | None = None,
    source_cache_minutes: int | None = None,
) -> dict:
    """更新在线论文源配置（立即生效并写入 .env，同时清空在线源缓存）。"""
    updates: dict[str, str] = {}
    if arxiv_categories is not None:
        cats = ",".join(c.strip() for c in arxiv_categories.split(",") if c.strip())
        settings.arxiv_categories = cats
        updates["ARXIV_CATEGORIES"] = cats
    if venues is not None:
        vs = ",".join(v.strip().lower() for v in venues.split(",") if v.strip())
        settings.venues = vs
        updates["VENUES"] = vs
    if feed_window_days is not None:
        days = max(1, min(365, int(feed_window_days)))
        settings.feed_window_days = days
        updates["FEED_WINDOW_DAYS"] = str(days)
    if source_cache_minutes is not None:
        minutes = max(1, min(24 * 60, int(source_cache_minutes)))
        settings.source_cache_minutes = minutes
        updates["SOURCE_CACHE_MINUTES"] = str(minutes)
    if updates:
        _write_env(updates)
        from . import sources

        sources.clear_cache()
    return {
        "updated": list(updates.keys()),
        "categories": settings.categories,
        "venues": settings.venue_list,
        "feed_window_days": settings.feed_window_days,
        "source_cache_minutes": settings.source_cache_minutes,
    }


def update_data_dir(path: str, migrate: bool = True) -> dict:
    """修改数据目录：可把现有 data/ 迁移过去。需要重启应用后生效。"""
    raw = (path or "").strip()
    if not raw:
        raise ValueError("数据目录不能为空")
    target = Path(raw).expanduser()
    if not target.is_absolute():
        target = ROOT / target
    target = target.resolve()
    current = settings.data_path.resolve()
    if target == current:
        return {"changed": False, "data_dir": str(current), "requires_restart": False}
    if target.exists() and any(target.iterdir()) and target != current:
        # 目标非空：只在未包含同名数据库时允许迁移/继续
        if (target / "paperbuddy.db").exists() and not migrate:
            raise ValueError("目标目录已存在 paperbuddy.db，请换一个空目录或开启迁移")
    try:
        target.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        raise ValueError(f"无法创建目录：{e}") from e
    if migrate:
        for item in current.iterdir():
            dest = target / item.name
            if item.is_dir():
                shutil.copytree(item, dest, dirs_exist_ok=True)
            elif not dest.exists():
                shutil.copy2(item, dest)
    written = target
    try:
        written = target.relative_to(ROOT)
    except ValueError:
        pass
    _write_env({"DATA_DIR": str(written)})
    return {"changed": True, "data_dir": str(target), "requires_restart": True}


def clear_caches(what: str = "all") -> dict:
    """清理本地缓存（配图 / PDF）；不删除数据库与已保存论文。"""
    removed = {"figures": 0, "pdfs": 0}
    if what in ("all", "figures"):
        d = settings.fig_dir
        for f in d.iterdir():
            if f.is_file():
                f.unlink(missing_ok=True)
                removed["figures"] += 1
    if what in ("all", "pdfs"):
        d = settings.pdf_dir
        for f in d.iterdir():
            if f.is_file():
                f.unlink(missing_ok=True)
                removed["pdfs"] += 1
    return removed
