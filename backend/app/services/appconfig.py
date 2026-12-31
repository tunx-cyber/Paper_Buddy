"""应用设置的读写：持久化到数据库 app_settings 表，并即时应用到运行中的配置对象。

- AI 配置、论文源等设置保存在 SQLite（app_settings 表），启动时加载覆盖 .env / 默认值；
  因此迁移数据目录会连同设置一起带走。
- 数据目录（DATA_DIR）本身是数据库位置的引导配置，仍保存在 .env 中。
"""
from __future__ import annotations

import re
import shutil
from pathlib import Path

from sqlalchemy.orm import Session

from ..config import ROOT, settings
from ..repositories import settings as settings_repo

ENV_PATH = ROOT / ".env"

# 数据库设置键 -> settings 属性
_KEY_TO_ATTR = {
    "LLM_API_KEY": "llm_api_key",
    "LLM_BASE_URL": "llm_base_url",
    "LLM_MODEL": "llm_model",
    "LLM_MODEL_REASONING": "llm_model_reasoning",
    "ARXIV_CATEGORIES": "arxiv_categories",
    "VENUES": "venues",
    "FEED_WINDOW_DAYS": "feed_window_days",
    "SOURCE_CACHE_MINUTES": "source_cache_minutes",
    "AI_ENABLED": "ai_enabled",
}


def apply_settings(values: dict[str, object]) -> None:
    """把数据库中的设置值应用到运行中的 settings 对象。"""
    for key, value in values.items():
        attr = _KEY_TO_ATTR.get(key)
        if not attr or value is None:
            continue
        current = getattr(settings, attr)
        try:
            if isinstance(current, bool):
                converted: object = bool(value) if isinstance(value, bool) else str(value).lower() in ("1", "true", "yes", "on")
            elif isinstance(current, int):
                converted = int(value)
            elif isinstance(current, list):
                converted = value if isinstance(value, list) else [x.strip() for x in str(value).split(",") if x.strip()]
            else:
                converted = str(value)
        except (TypeError, ValueError):
            continue
        setattr(settings, attr, converted)


def load_from_db(db: Session) -> None:
    """启动时加载数据库设置（覆盖 .env 中的同名项）。"""
    apply_settings(settings_repo.get_all(db))


def _write_env(updates: dict[str, str]) -> None:
    """仅用于引导配置（DATA_DIR 等必须在读取数据库之前生效的项）。"""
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
    db: Session,
    api_key: str | None = None,
    base_url: str | None = None,
    model: str | None = None,
    reasoning_model: str | None = None,
) -> dict:
    """更新 LLM 配置：写入数据库 + 立即生效。"""
    updates: dict[str, object] = {}
    if api_key is not None and api_key.strip():
        updates["LLM_API_KEY"] = api_key.strip()
    if base_url is not None and base_url.strip():
        updates["LLM_BASE_URL"] = base_url.strip()
    if model is not None and model.strip():
        updates["LLM_MODEL"] = model.strip()
    if reasoning_model is not None and reasoning_model.strip():
        updates["LLM_MODEL_REASONING"] = reasoning_model.strip()
    if updates:
        settings_repo.set_many(db, updates)
        apply_settings(updates)
        from . import llm

        llm.close_client()  # 重置缓存客户端，让新配置立即生效
    return {"updated": list(updates.keys()), "ai_ready": settings.ai_ready}


def update_source_settings(
    db: Session,
    arxiv_categories: str | None = None,
    venues: str | None = None,
    feed_window_days: int | None = None,
    source_cache_minutes: int | None = None,
) -> dict:
    """更新在线论文源配置：写入数据库 + 立即生效 + 清空在线源缓存。"""
    updates: dict[str, object] = {}
    if arxiv_categories is not None:
        updates["ARXIV_CATEGORIES"] = ",".join(
            c.strip() for c in arxiv_categories.split(",") if c.strip()
        )
    if venues is not None:
        updates["VENUES"] = ",".join(v.strip().lower() for v in venues.split(",") if v.strip())
    if feed_window_days is not None:
        updates["FEED_WINDOW_DAYS"] = max(1, min(365, int(feed_window_days)))
    if source_cache_minutes is not None:
        updates["SOURCE_CACHE_MINUTES"] = max(1, min(24 * 60, int(source_cache_minutes)))
    if updates:
        settings_repo.set_many(db, updates)
        apply_settings(updates)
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
    """修改数据目录（数据库位置的引导配置，写入 .env）：可把现有 data/ 迁移过去，重启后生效。"""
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
    if target.exists() and any(target.iterdir()) and (target / "paperbuddy.db").exists() and not migrate:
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
        for f in settings.fig_dir.iterdir():
            if f.is_file():
                f.unlink(missing_ok=True)
                removed["figures"] += 1
    if what in ("all", "pdfs"):
        for f in settings.pdf_dir.iterdir():
            if f.is_file():
                f.unlink(missing_ok=True)
                removed["pdfs"] += 1
    return removed
