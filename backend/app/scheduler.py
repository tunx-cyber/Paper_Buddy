"""定时任务。"""
from __future__ import annotations

import logging

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

from .config import settings
from .services import sync as sync_service

log = logging.getLogger("paperbuddy.scheduler")

_scheduler: BackgroundScheduler | None = None


def start() -> None:
    global _scheduler
    if _scheduler is not None:
        return
    _scheduler = BackgroundScheduler()
    for t in settings.sync_time_list:
        try:
            hh, mm = t.split(":")
            _scheduler.add_job(
                sync_service.sync, CronTrigger(hour=int(hh), minute=int(mm)), id=f"sync-{t}",
                replace_existing=True, max_instances=1,
            )
            log.info("scheduled sync at %s", t)
        except Exception as e:  # noqa: BLE001
            log.warning("invalid SYNC_TIMES entry %r: %s", t, e)
    _scheduler.start()


def shutdown() -> None:
    global _scheduler
    if _scheduler is not None:
        _scheduler.shutdown(wait=False)
        _scheduler = None
