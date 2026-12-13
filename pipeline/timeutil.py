from __future__ import annotations

from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

CHILE = ZoneInfo("America/Santiago")


def chile_now() -> datetime:
    return datetime.now(tz=CHILE)


def chile_today() -> date:
    return chile_now().date()


def parse_iso(ts: str) -> datetime:
    if ts.endswith("Z"):
        ts = ts[:-1] + "+00:00"
    dt = datetime.fromisoformat(ts)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def to_chile(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(CHILE)


def kickoff_date_chile(iso_ts: str) -> str:
    return to_chile(parse_iso(iso_ts)).date().isoformat()
