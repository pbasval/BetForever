from __future__ import annotations

import os
from typing import Any

from pipeline.http import request_json

ODDS_API = "https://api.the-odds-api.com/v4"

# Ligas con cuotas típicas en casas chilenas; 1 request por sport key.
CURATED_SPORTS = [
    "soccer_epl",
    "soccer_spain_la_liga",
    "soccer_italy_serie_a",
    "soccer_germany_bundesliga",
    "soccer_france_ligue_one",
    "soccer_uefa_champs_league",
    "soccer_uefa_europa_league",
    "soccer_conmebol_copa_libertadores",
    "soccer_conmebol_copa_sudamericana",
    "soccer_brazil_campeonato",
    "soccer_argentina_primera_division",
    "soccer_usa_mls",
    "soccer_efl_champ",
    "soccer_spl",
]


def fetch_soccer_odds() -> tuple[list[dict[str, Any]], list[str]]:
    key = os.environ.get("ODDS_API_KEY", "").strip()
    warnings: list[str] = []
    if not key:
        return [], ["Sin ODDS_API_KEY; no hay cuotas de mercado."]
    events: list[dict[str, Any]] = []
    for sport in CURATED_SPORTS:
        try:
            payload = request_json(
                f"{ODDS_API}/sports/{sport}/odds",
                params={
                    "apiKey": key,
                    "regions": "eu,uk",
                    "markets": "h2h,totals,spreads",
                    "oddsFormat": "decimal",
                    "dateFormat": "iso",
                },
            )
            if not isinstance(payload, list):
                continue
            for ev in payload:
                events.append(_normalize_event(ev, sport))
        except Exception as exc:  # noqa: BLE001
            msg = str(exc)
            if "404" in msg:
                continue
            warnings.append(f"odds {sport}: {exc}")
    return events, warnings


def _normalize_event(ev: dict[str, Any], sport: str) -> dict[str, Any]:
    home = ev.get("home_team")
    away = ev.get("away_team")
    odds = _consensus_odds(ev.get("bookmakers") or [], home, away)
    return {
        "id": ev.get("id"),
        "sport_key": sport,
        "sport_title": ev.get("sport_title"),
        "home": home,
        "away": away,
        "kickoff": ev.get("commence_time"),
        "odds": odds,
    }


def _consensus_odds(bookmakers: list[dict[str, Any]], home: str | None, away: str | None) -> dict[str, Any]:
    h2h: dict[str, list[float]] = {}
    totals: dict[str, list[float]] = {}
    spreads: dict[str, list[float]] = {}
    for bk in bookmakers:
        for market in bk.get("markets") or []:
            key = market.get("key")
            for oc in market.get("outcomes") or []:
                price = oc.get("price")
                if not isinstance(price, (int, float)):
                    continue
                name = oc.get("name")
                if key == "h2h":
                    label = _h2h_label(name, home, away)
                    h2h.setdefault(label, []).append(float(price))
                elif key == "totals":
                    point = oc.get("point")
                    label = f"{name}:{point}"
                    totals.setdefault(label, []).append(float(price))
                elif key == "spreads":
                    point = oc.get("point")
                    side = "home" if name == home else "away" if name == away else name
                    label = f"{side}:{point}"
                    spreads.setdefault(label, []).append(float(price))
    return {
        "h2h": {k: _median(v) for k, v in h2h.items()},
        "totals": {k: _median(v) for k, v in totals.items()},
        "spreads": {k: _median(v) for k, v in spreads.items()},
        "bookmaker_count": len(bookmakers),
    }


def _h2h_label(name: str | None, home: str | None, away: str | None) -> str:
    if name == home:
        return "home"
    if name == away:
        return "away"
    lowered = (name or "").lower()
    if lowered in {"draw", "empate", "tie"}:
        return "draw"
    return name or "unknown"


def _median(values: list[float]) -> float:
    xs = sorted(values)
    n = len(xs)
    mid = n // 2
    if n % 2:
        return round(xs[mid], 3)
    return round((xs[mid - 1] + xs[mid]) / 2, 3)
