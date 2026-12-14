from __future__ import annotations

import os
from datetime import date, timedelta
from typing import Any

from pipeline.http import request_json

BSD_API = "https://sports.bzzoiro.com/api/v2"

# Filtro blando por nombre de liga (BSD no usa sport keys de The Odds API).
CURATED_LEAGUE_HINTS = [
    "premier league",
    "la liga",
    "laliga",
    "serie a",
    "bundesliga",
    "ligue 1",
    "champions league",
    "uefa champions",
    "europa league",
    "libertadores",
    "sudamericana",
    "brasileir",
    "brazil",
    "liga profesional",
    "argentina",
    "major league soccer",
    "mls",
    "championship",
    "scottish premiership",
    "premiership",
    "primera división",
    "primera division",
    "chile",
    "liga mx",
    "liga bbva mx",
    "primeira liga",
    "eredivisie",
    "copa del rey",
    "fa cup",
    "dfb-pokal",
    "coupe de france",
    "coppa italia",
]


def fetch_soccer_odds(
    day: date | None = None,
    league_hints: list[str] | None = None,
) -> tuple[list[dict[str, Any]], list[str]]:
    """Cuotas consensus pre-partido desde BSD para la jornada (Chile ≈ UTC±1).

    `league_hints`: si viene, solo se piden odds de eventos que matchean (acelera el N+1).
    """
    key = os.environ.get("BSD_API_KEY", "").strip()
    warnings: list[str] = []
    if not key:
        return [], ["Sin BSD_API_KEY; no hay cuotas de mercado."]

    target = day or date.today()
    # Ventana UTC amplia para no perder kickoffs cerca de medianoche Chile.
    date_from = (target - timedelta(days=1)).isoformat()
    date_to = (target + timedelta(days=1)).isoformat()
    headers = {"Authorization": f"Token {key}", "Accept": "application/json"}

    try:
        stubs = _paginate_events(headers, date_from, date_to, warnings)
    except Exception as exc:  # noqa: BLE001
        return [], [f"bsd events: {exc}"]

    if league_hints:
        curated = [ev for ev in stubs if _league_matches_any(ev.get("league"), league_hints)]
        if not curated:
            warnings.append(
                f"bsd: alcance de ligas no coincidió con ningún evento ({len(stubs)} stubs); sin cuotas."
            )
    else:
        curated = [ev for ev in stubs if _league_curated(ev.get("league"))]
        if not curated:
            curated = stubs
            if stubs:
                warnings.append("bsd: ningún filtro de liga coincidió; se usan todos los eventos del día.")

    events: list[dict[str, Any]] = []
    for stub in curated:
        eid = stub.get("id")
        if eid is None:
            continue
        try:
            # Solo shortcut consensus (1 request/partido). AH duplicaba el tiempo de Actions.
            odds = _fetch_event_odds(headers, int(eid))
            if not odds.get("h2h") and not odds.get("totals") and not odds.get("btts"):
                continue
            events.append(
                {
                    "id": eid,
                    "home": stub.get("home"),
                    "away": stub.get("away"),
                    "sport_title": stub.get("league"),
                    "kickoff": stub.get("kickoff"),
                    "odds": odds,
                }
            )
        except Exception as exc:  # noqa: BLE001
            warnings.append(f"bsd odds {eid}: {exc}")
    return events, warnings


def normalize_bsd_shortcut_odds(raw: dict[str, Any] | None) -> dict[str, Any]:
    """Mapea el bloque `/events/{id}/odds/` a la forma interna h2h/totals/btts."""
    block = (raw or {}).get("odds") if isinstance(raw, dict) and "odds" in (raw or {}) else raw
    block = block or {}
    h2h: dict[str, float] = {}
    if _num(block.get("home_win")):
        h2h["home"] = _num(block["home_win"])
    if _num(block.get("draw")):
        h2h["draw"] = _num(block["draw"])
    if _num(block.get("away_win")):
        h2h["away"] = _num(block["away_win"])

    totals: dict[str, float] = {}
    if _num(block.get("over_25_goals")):
        totals["Over:2.5"] = _num(block["over_25_goals"])
    if _num(block.get("under_25_goals")):
        totals["Under:2.5"] = _num(block["under_25_goals"])

    btts: dict[str, float] = {}
    if _num(block.get("btts_yes")):
        btts["yes"] = _num(block["btts_yes"])
    if _num(block.get("btts_no")):
        btts["no"] = _num(block["btts_no"])

    out: dict[str, Any] = {
        "h2h": h2h,
        "totals": totals,
        "btts": btts,
        "spreads": {},
        "bookmaker_count": int(block.get("bookmaker_count") or 0) or None,
    }
    # Limpia vacíos para no ensuciar el join
    if not out["bookmaker_count"]:
        out.pop("bookmaker_count", None)
    return out


def normalize_live_odds_rows(rows: list[dict[str, Any]], pick_id: str | None = None) -> dict[str, float]:
    """Extrae cuotas live consensus relevantes para un pick_id interno."""
    by_market: dict[str, dict[str, float]] = {}
    for row in rows or []:
        market = (row.get("market") or "").lower()
        outcome = (row.get("outcome") or "").upper()
        price = row.get("decimal_odds")
        if not isinstance(price, (int, float)) or price <= 1:
            continue
        by_market.setdefault(market, {})[outcome] = float(price)
        # también lower outcome keys
        by_market[market][(row.get("outcome") or "").lower()] = float(price)

    mapped: dict[str, float] = {}
    h2h = by_market.get("1x2") or {}
    if "HOME" in h2h or "home" in h2h:
        mapped["1x2_home"] = h2h.get("HOME") or h2h.get("home")
    if "DRAW" in h2h or "draw" in h2h:
        mapped["1x2_draw"] = h2h.get("DRAW") or h2h.get("draw")
    if "AWAY" in h2h or "away" in h2h:
        mapped["1x2_away"] = h2h.get("AWAY") or h2h.get("away")

    ou = by_market.get("over_under_25") or {}
    if "over" in {k.lower() for k in ou}:
        mapped["ou_over_2_5"] = ou.get("over") or ou.get("OVER")
    if "under" in {k.lower() for k in ou}:
        mapped["ou_under_2_5"] = ou.get("under") or ou.get("UNDER")

    btts = by_market.get("btts") or {}
    if "yes" in btts:
        mapped["btts_yes"] = btts["yes"]
    if "no" in btts:
        mapped["btts_no"] = btts["no"]

    dc = by_market.get("double_chance") or {}
    for key, mid in (("1X", "dc_1x"), ("12", "dc_12"), ("X2", "dc_x2")):
        if key in dc:
            mapped[mid] = dc[key]

    if pick_id and pick_id in mapped:
        return {pick_id: mapped[pick_id]}
    # dc / ah prefixed ids
    if pick_id:
        if pick_id in mapped:
            return {pick_id: mapped[pick_id]}
        for k, v in mapped.items():
            if pick_id.startswith(k) or k.startswith(pick_id.split("_")[0]):
                return {pick_id: v, **mapped}
    return {k: v for k, v in mapped.items() if v}


def _paginate_events(
    headers: dict[str, str],
    date_from: str,
    date_to: str,
    warnings: list[str],
) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    offset = 0
    limit = 200
    while True:
        payload = request_json(
            f"{BSD_API}/events/",
            headers=headers,
            params={
                "date_from": date_from,
                "date_to": date_to,
                "limit": limit,
                "offset": offset,
            },
        )
        results = _results(payload)
        if not results:
            break
        for item in results:
            stub = _normalize_event_stub(item)
            if stub:
                out.append(stub)
        if len(results) < limit:
            break
        offset += limit
        if offset > 5000:
            warnings.append("bsd events: se truncó la paginación.")
            break
    return out


def _normalize_event_stub(item: dict[str, Any]) -> dict[str, Any] | None:
    eid = item.get("id")
    home = item.get("home_team") or item.get("home")
    away = item.get("away_team") or item.get("away")
    kickoff = item.get("event_date") or item.get("kickoff") or item.get("date")
    if eid is None or not home or not away or not kickoff:
        return None
    league = item.get("league_name")
    if not league and isinstance(item.get("league"), dict):
        league = item["league"].get("name")
    elif not league and isinstance(item.get("league"), str):
        league = item.get("league")
    return {
        "id": eid,
        "home": home,
        "away": away,
        "kickoff": kickoff,
        "league": league,
        "status": item.get("status"),
    }


def _fetch_event_odds(headers: dict[str, str], event_id: int) -> dict[str, Any]:
    payload = request_json(f"{BSD_API}/events/{event_id}/odds/", headers=headers)
    odds = normalize_bsd_shortcut_odds(payload if isinstance(payload, dict) else {})
    # bookmaker_count a veces no viene en el shortcut
    if isinstance(payload, dict) and payload.get("bookmaker_count"):
        odds["bookmaker_count"] = int(payload["bookmaker_count"])
    return odds


def _fetch_asian_handicap(headers: dict[str, str], event_id: int) -> dict[str, float]:
    try:
        payload = request_json(
            f"{BSD_API}/odds/",
            headers=headers,
            params={
                "event_id": event_id,
                "market": "asian_handicap",
                "bookmaker_slug": "consensus",
                "is_live": "false",
                "limit": 50,
            },
        )
    except Exception:  # noqa: BLE001
        return {}
    spreads: dict[str, float] = {}
    for row in _results(payload):
        outcome = (row.get("outcome") or "").upper()
        price = row.get("decimal_odds")
        line = row.get("line")
        if not isinstance(price, (int, float)) or line is None:
            continue
        side = "home" if outcome == "HOME" else "away" if outcome == "AWAY" else None
        if not side:
            continue
        spreads[f"{side}:{line}"] = float(price)
    return spreads


def _league_curated(name: str | None) -> bool:
    if not name:
        return False
    low = name.lower()
    return any(h in low for h in CURATED_LEAGUE_HINTS)


def _league_matches_any(name: str | None, hints: list[str]) -> bool:
    if not name or not hints:
        return False
    low = name.lower()
    return any(h in low for h in hints)


def _results(payload: Any) -> list[dict[str, Any]]:
    if isinstance(payload, list):
        return [x for x in payload if isinstance(x, dict)]
    if isinstance(payload, dict):
        results = payload.get("results")
        if isinstance(results, list):
            return [x for x in results if isinstance(x, dict)]
        # algunos endpoints envuelven en response
        response = payload.get("response")
        if isinstance(response, list):
            return [x for x in response if isinstance(x, dict)]
    return []


def _num(v: Any) -> float | None:
    if isinstance(v, (int, float)) and float(v) > 1:
        return round(float(v), 3)
    return None
