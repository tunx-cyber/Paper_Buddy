"""应用设置仓储：app_settings 表读写（值为 JSON 编码）。"""
from __future__ import annotations

import json

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import AppSetting


def get_all(db: Session) -> dict[str, object]:
    out: dict[str, object] = {}
    for row in db.execute(select(AppSetting)).scalars():
        try:
            out[row.key] = json.loads(row.value)
        except (ValueError, TypeError):
            out[row.key] = row.value
    return out


def set_many(db: Session, values: dict[str, object]) -> None:
    for key, value in values.items():
        row = db.get(AppSetting, key)
        encoded = json.dumps(value, ensure_ascii=False)
        if row:
            row.value = encoded
        else:
            db.add(AppSetting(key=key, value=encoded))
    db.commit()
