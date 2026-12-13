from __future__ import annotations

from datetime import datetime
from typing import Any

from pipeline.timeutil import chile_now, parse_iso, to_chile

TIER_KEYWORDS = (
    ("champions", 10),
    ("uefa", 8),
    ("premier", 9),
    ("la liga", 8),
    ("laliga", 8),
    ("serie a", 8),
    ("bundesliga", 8),
    ("ligue 1", 8),
    ("libertadores", 9),
    ("sudamericana", 7),
    ("chile", 8),
    ("primera", 5),
    ("mls", 5),
    ("brasil", 6),
    ("brazil", 6),
    ("argentina", 6),
    ("mexico", 5),
    ("eredivisie", 5),
    ("portugal", 5),
    ("mundial", 10),
    ("world cup", 10),
)


def screen_candidates(matches: list[dict[str, Any]], max_n: int, now: datetime | None = None) -> list[dict[str, Any]]:
    """Rankea candidatos futuros con h2h.

    Prioriza ligas top y, a igualdad de nivel, kickoffs más lejanos
    (evita quedarse sin cupón si el análisis corre tarde en el día).
    """
    now = now or chile_now()
    ranked: list[tuple[float, dict[str, Any]]] = []
    for m in matches:
        kickoff = m.get("kickoff") or m.get("kickoff_chile")
        if not kickoff:
            continue
        try:
            ko = to_chile(parse_iso(kickoff))
        except (TypeError, ValueError):
            continue
        if ko <= now:
            continue
        odds = m.get("odds") or {}
        h2h = odds.get("h2h") or {}
        if len(h2h) < 2:
            continue
        league = f"{m.get('league') or ''} {m.get('country') or ''}".lower()
        tier = 3.0
        for kw, score in TIER_KEYWORDS:
            if kw in league:
                tier = max(tier, float(score))
        # closer odds → more uncertainty → more potential misprice
        prices = [v for v in h2h.values() if isinstance(v, (int, float)) and v > 1]
        closeness = 0.0
        if prices:
            closeness = 1.0 / (1.0 + abs(min(prices) - 2.0))
        books = float((odds.get("bookmaker_count") or 1))
        # Prefer later kickoffs so late-day runs still have pool
        hours_ahead = max(0.0, (ko - now).total_seconds() / 3600.0)
        later_bonus = min(hours_ahead, 18.0) * 0.08
        ranked.append((tier + closeness + min(books, 8) * 0.05 + later_bonus, m))
    ranked.sort(key=lambda x: x[0], reverse=True)
    return [m for _, m in ranked[:max_n]]
