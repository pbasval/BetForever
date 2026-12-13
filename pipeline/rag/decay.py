from __future__ import annotations

import math
from datetime import date, datetime


def recency_weight(chunk_date: str, today: date, half_life_days: float = 90.0) -> float:
    try:
        d = date.fromisoformat(chunk_date[:10])
    except (TypeError, ValueError):
        return 0.3
    age = (today - d).days
    if age < 0:
        age = 0
    # exp(-ln(2) * age / half_life)
    return math.exp(-math.log(2) * age / half_life_days)


def is_hot(chunk_date: str, today: date, max_age_days: int = 540) -> bool:
    try:
        d = date.fromisoformat(chunk_date[:10])
    except (TypeError, ValueError):
        return False
    return (today - d).days <= max_age_days
