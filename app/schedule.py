"""Время студии и правила расчёта интервалов записи."""

from datetime import date, datetime, timedelta, timezone

STUDIO_TZ = timezone(timedelta(hours=3))
SLOT_STEP = 30
BOOKING_DAYS = 5


def studio_now() -> datetime:
    return datetime.now(STUDIO_TZ)


def utc_timestamp() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def dates_from(first: date, count: int) -> list[date]:
    return [first + timedelta(days=offset) for offset in range(count)]


def clock_label(minute: int) -> str:
    return f"{minute // 60:02}:{minute % 60:02}"


def time_has_passed(day: date, minute: int, now: datetime) -> bool:
    return datetime.combine(day, datetime.min.time(), STUDIO_TZ) + timedelta(minutes=minute) <= now


def overlaps(start: int, end: int, other_start: int, other_end: int) -> bool:
    return start < other_end and other_start < end
