"""应用配置：从仓库根目录 .env 读取。"""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# 可写目录（.env / data）：桌面端冻结后指向用户数据目录，否则为仓库根目录
ROOT = Path(os.environ.get("PAPERBUDDY_HOME") or Path(__file__).resolve().parents[2])


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(ROOT / ".env"), env_file_encoding="utf-8", extra="ignore"
    )

    host: str = "127.0.0.1"
    port: int = 8000
    data_dir: str = "./data"

    # 在线论文源
    arxiv_categories: str = "cs.AI,cs.LG,cs.CL,cs.CV,cs.IR,cs.RO"
    venues: str = "iclr,neurips,icml,cvpr,acl,emnlp"
    feed_window_days: int = 30          # arXiv 推送候选的时间窗口（天）
    openalex_api_key: str = ""          # 可选：提高 OpenAlex 配额
    source_cache_minutes: int = 30      # 在线源结果内存缓存时长

    llm_base_url: str = "https://api.deepseek.com"
    llm_api_key: str = ""
    llm_model: str = "deepseek-chat"
    llm_model_reasoning: str = "deepseek-reasoner"
    ai_enabled: bool = True

    # --- derived helpers ---
    @property
    def data_path(self) -> Path:
        p = Path(self.data_dir)
        if not p.is_absolute():
            p = ROOT / p
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def db_path(self) -> Path:
        return self.data_path / "paperbuddy.db"

    @property
    def fig_dir(self) -> Path:
        d = self.data_path / "figs"
        d.mkdir(parents=True, exist_ok=True)
        return d

    @property
    def pdf_dir(self) -> Path:
        d = self.data_path / "pdfs"
        d.mkdir(parents=True, exist_ok=True)
        return d

    @property
    def categories(self) -> list[str]:
        return [c.strip() for c in self.arxiv_categories.split(",") if c.strip()]

    @property
    def venue_list(self) -> list[str]:
        return [v.strip().lower() for v in self.venues.split(",") if v.strip()]

    @property
    def ai_ready(self) -> bool:
        return self.ai_enabled and bool(self.llm_api_key)


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
