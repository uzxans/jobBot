from __future__ import annotations

from datetime import datetime
import schedule
from zoneinfo import ZoneInfo


MOSCOW_TZ = ZoneInfo("Europe/Moscow")
DEFAULT_SLOTS = ["10:00", "12:00", "14:00", "16:00", "18:00", "20:00"]


def build_schedule_times() -> list[str]:
    return list(DEFAULT_SLOTS)


def is_allowed_slot(moment: datetime) -> bool:
    local_time = moment.astimezone(MOSCOW_TZ).strftime("%H:%M")
    return local_time in DEFAULT_SLOTS


def configure_schedule(job, times: list[str] | None = None) -> None:
    for item in times or DEFAULT_SLOTS:
        schedule.every().day.at(item).do(job)
