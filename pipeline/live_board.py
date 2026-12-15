from __future__ import annotations

import os
from typing import Any

from pipeline.bets import load_bets
from pipeline.http import request_json
from pipeline.ingest.odds import BSD_API
from pipeline.io_util import read_json, write_json
from pipeline.manifest import refresh_manifest
from pipeline.names import similar
from pipeline.paths import COUPONS, LIVE_BOARD, LIVE_DIR
from pipeline.timeutil import chile_now


def run_live_board(max_bets: int = 8) -> dict[str, Any]:
    """Snapshot de marcador/stats/cuotas live para apuestas abiertas → data/live/board.json."""
    LIVE_DIR.mkdir(parents=True, exist_ok=True)
    warnings: list[str] = []
    key = os.environ.get("BSD_API_KEY", "").strip()
    open_bets = _collect_open_bets()[: max(1, int(max_bets))]

    if not key:
        payload = {
            "updated_at": chile_now().isoformat(),
            "warnings": ["Sin BSD_API_KEY; no se puede armar el board en vivo."],
            "entries": [],
        }
        write_json(LIVE_BOARD, payload)
        refresh_manifest()
        return {"ok": False, "entries": 0, "warnings": payload["warnings"]}

    if not open_bets:
        payload = {
            "updated_at": chile_now().isoformat(),
            "warnings": ["No hay apuestas abiertas colocadas."],
            "entries": [],
        }
        write_json(LIVE_BOARD, payload)
        refresh_manifest()
        return {"ok": True, "entries": 0, "warnings": payload["warnings"]}

    headers = {"Authorization": f"Token {key}", "Accept": "application/json"}
    entries: list[dict[str, Any]] = []
    for bet in open_bets:
        entry: dict[str, Any] = {
            "bet_id": bet["id"],
            "home": bet.get("home"),
            "away": bet.get("away"),
            "league": bet.get("league"),
            "pick_id": bet.get("pick_id"),
            "market": bet.get("market"),
            "selection": bet.get("selection"),
            "odds": bet.get("odds"),
            "stake_clp": bet.get("stake_clp"),
            "bsd_event_id": bet.get("bsd_event_id"),
            "error": None,
        }
        try:
            event_id = _resolve_event_id(headers, bet)
            if not event_id:
                entry["error"] = "No se encontró el partido en BSD."
                entries.append(entry)
                continue
            bundle = _fetch_bundle(headers, event_id)
            entry.update(bundle)
            entry["bsd_event_id"] = event_id
            entry["live_odds"] = _live_price_for_pick(
                bet.get("pick_id"),
                bundle.get("live_odds_rows") or [],
                bundle.get("shortcut_odds"),
            )
        except Exception as exc:  # noqa: BLE001
            entry["error"] = str(exc)[:200]
            warnings.append(f"{bet.get('id')}: {exc}")
        entries.append(entry)

    payload = {
        "updated_at": chile_now().isoformat(),
        "warnings": warnings,
        "entries": entries,
    }
    write_json(LIVE_BOARD, payload)
    refresh_manifest()
    return {"ok": True, "entries": len(entries), "warnings": warnings}


def _collect_open_bets() -> list[dict[str, Any]]:
    by_id: dict[str, dict[str, Any]] = {}
    for path in sorted(COUPONS.glob("*.json")):
        if path.stem == "live_sample":
            continue
        coupon = read_json(path, default=None)
        if not isinstance(coupon, dict):
            continue
        day = coupon.get("date") or path.stem
        for pick in coupon.get("picks") or []:
            if not (pick.get("placed") or pick.get("status") == "colocada"):
                continue
            if pick.get("outcome") in {"ganada", "perdida", "nula"}:
                continue
            if pick.get("status") in {"ganada", "perdida", "nula", "omitida", "no_colocada"}:
                continue
            bid = f"{day}-{pick.get('match_id') or pick.get('id')}-{pick.get('id')}"
            by_id[bid] = {
                "id": bid,
                "date": day,
                "home": pick.get("home"),
                "away": pick.get("away"),
                "league": pick.get("league"),
                "kickoff_chile": pick.get("kickoff_chile"),
                "match_id": pick.get("match_id"),
                "bsd_event_id": pick.get("bsd_event_id"),
                "market": pick.get("market"),
                "selection": pick.get("selection"),
                "pick_id": pick.get("id"),
                "odds": pick.get("odds"),
                "stake_clp": pick.get("stake_clp"),
                "status": pick.get("status"),
            }

    for row in load_bets().get("entries") or []:
        if not isinstance(row, dict):
            continue
        if row.get("outcome") in {"ganada", "perdida", "nula"}:
            continue
        if row.get("status") in {"ganada", "perdida", "nula", "omitida", "no_colocada"}:
            continue
        if row.get("status") not in {None, "colocada"} and not row.get("placed"):
            continue
        bid = row.get("id")
        if not bid:
            continue
        prev = by_id.get(bid) or {}
        by_id[bid] = {
            **prev,
            "id": bid,
            "date": row.get("date") or prev.get("date"),
            "home": row.get("home") or prev.get("home"),
            "away": row.get("away") or prev.get("away"),
            "league": row.get("league") or prev.get("league"),
            "kickoff_chile": row.get("kickoff_chile") or prev.get("kickoff_chile"),
            "match_id": row.get("match_id") or prev.get("match_id"),
            "bsd_event_id": row.get("bsd_event_id") or prev.get("bsd_event_id"),
            "market": row.get("market") or prev.get("market"),
            "selection": row.get("selection") or prev.get("selection"),
            "pick_id": row.get("pick_id") or prev.get("pick_id"),
            "odds": row.get("odds") if row.get("odds") is not None else prev.get("odds"),
            "stake_clp": row.get("stake_clp") if row.get("stake_clp") is not None else prev.get("stake_clp"),
            "status": row.get("status") or prev.get("status") or "colocada",
        }

    return sorted(by_id.values(), key=lambda r: str(r.get("date") or ""), reverse=True)


def _resolve_event_id(headers: dict[str, str], bet: dict[str, Any]) -> int | None:
    if bet.get("bsd_event_id"):
        try:
            return int(bet["bsd_event_id"])
        except (TypeError, ValueError):
            pass
    home = bet.get("home")
    away = bet.get("away")
    if not home or not away:
        return None
    date_s = None
    if bet.get("kickoff_chile"):
        date_s = str(bet["kickoff_chile"])[:10]
    elif bet.get("date"):
        date_s = str(bet["date"])[:10]
    params: dict[str, Any] = {"team_name": home, "limit": 30}
    if date_s:
        params["date_from"] = date_s
        params["date_to"] = date_s
    try:
        payload = request_json(f"{BSD_API}/events/", headers=headers, params=params)
        rows = _results(payload)
        for ev in rows:
            if similar(ev.get("home_team") or ev.get("home") or "", home) and similar(
                ev.get("away_team") or ev.get("away") or "", away
            ):
                return int(ev["id"])
    except Exception:  # noqa: BLE001
        pass
    try:
        live = request_json(f"{BSD_API}/events/live/", headers=headers, params={"limit": 100})
        for ev in _results(live):
            if similar(ev.get("home_team") or ev.get("home") or "", home) and similar(
                ev.get("away_team") or ev.get("away") or "", away
            ):
                return int(ev["id"])
    except Exception:  # noqa: BLE001
        pass
    return None


def _fetch_bundle(headers: dict[str, str], event_id: int) -> dict[str, Any]:
    detail = request_json(f"{BSD_API}/events/{event_id}/", headers=headers)
    if not isinstance(detail, dict):
        detail = {}
    stats_payload = None
    try:
        stats_payload = request_json(f"{BSD_API}/events/{event_id}/stats/", headers=headers)
    except Exception:  # noqa: BLE001
        stats_payload = None
    live_rows: list[Any] = []
    try:
        odds_live = request_json(
            f"{BSD_API}/odds/",
            headers=headers,
            params={
                "event_id": event_id,
                "bookmaker_slug": "consensus",
                "is_live": "true",
                "limit": 100,
            },
        )
        live_rows = _results(odds_live)
    except Exception:  # noqa: BLE001
        live_rows = []
    shortcut = None
    try:
        shortcut = request_json(f"{BSD_API}/events/{event_id}/odds/", headers=headers)
    except Exception:  # noqa: BLE001
        shortcut = None

    home_stats = ((stats_payload or {}).get("stats") or {}).get("home") or {}
    away_stats = ((stats_payload or {}).get("stats") or {}).get("away") or {}
    score = detail.get("score") if isinstance(detail.get("score"), dict) else {}

    return {
        "status": detail.get("status") or detail.get("state"),
        "minute": detail.get("current_minute")
        if detail.get("current_minute") is not None
        else detail.get("minute"),
        "period": detail.get("period") or detail.get("period_name"),
        "home_score": _num(detail.get("home_score") if detail.get("home_score") is not None else score.get("home")),
        "away_score": _num(detail.get("away_score") if detail.get("away_score") is not None else score.get("away")),
        "stats": {
            "possession": [home_stats.get("ball_possession"), away_stats.get("ball_possession")],
            "shots": [home_stats.get("total_shots"), away_stats.get("total_shots")],
            "shots_on": [home_stats.get("shots_on_target"), away_stats.get("shots_on_target")],
            "corners": [home_stats.get("corner_kicks"), away_stats.get("corner_kicks")],
            "xg": [
                (home_stats.get("xg") or {}).get("actual") if isinstance(home_stats.get("xg"), dict) else home_stats.get("xg"),
                (away_stats.get("xg") or {}).get("actual") if isinstance(away_stats.get("xg"), dict) else away_stats.get("xg"),
            ],
        },
        "live_odds_rows": live_rows,
        "shortcut_odds": (shortcut or {}).get("odds") if isinstance(shortcut, dict) else None,
    }


def _live_price_for_pick(pick_id: str | None, live_odds_rows: list[Any], shortcut_odds: Any) -> float | None:
    by: dict[str, float] = {}
    for row in live_odds_rows or []:
        if not isinstance(row, dict):
            continue
        market = str(row.get("market") or "").lower()
        outcome = str(row.get("outcome") or "")
        price = row.get("decimal_odds")
        try:
            price_f = float(price)
        except (TypeError, ValueError):
            continue
        if price_f <= 1:
            continue
        by[f"{market}|{outcome.upper()}"] = price_f
        by[f"{market}|{outcome.lower()}"] = price_f

    table = {
        "1x2_home": ["1x2|HOME", "1x2|home"],
        "1x2_draw": ["1x2|DRAW", "1x2|draw"],
        "1x2_away": ["1x2|AWAY", "1x2|away"],
        "ou_over_2_5": ["over_under_25|OVER", "over_under_25|over"],
        "ou_under_2_5": ["over_under_25|UNDER", "over_under_25|under"],
        "btts_yes": ["btts|YES", "btts|yes"],
        "btts_no": ["btts|NO", "btts|no"],
        "dc_1x": ["double_chance|1X"],
        "dc_12": ["double_chance|12"],
        "dc_x2": ["double_chance|X2"],
    }
    for key in table.get(pick_id or "", []):
        if by.get(key, 0) > 1:
            return by[key]

    sc = shortcut_odds if isinstance(shortcut_odds, dict) else {}
    mapped = {
        "1x2_home": sc.get("home_win"),
        "1x2_draw": sc.get("draw"),
        "1x2_away": sc.get("away_win"),
        "ou_over_2_5": sc.get("over_25_goals"),
        "ou_under_2_5": sc.get("under_25_goals"),
        "btts_yes": sc.get("btts_yes"),
        "btts_no": sc.get("btts_no"),
    }
    raw = mapped.get(pick_id or "")
    try:
        val = float(raw)
    except (TypeError, ValueError):
        val = 0
    if val > 1:
        return val

    def _dc(a, b):
        try:
            fa, fb = float(a), float(b)
        except (TypeError, ValueError):
            return None
        if fa <= 1 or fb <= 1:
            return None
        return round(1 / (1 / fa + 1 / fb), 3)

    if pick_id == "dc_1x":
        return _dc(sc.get("home_win"), sc.get("draw"))
    if pick_id == "dc_12":
        return _dc(sc.get("home_win"), sc.get("away_win"))
    if pick_id == "dc_x2":
        return _dc(sc.get("draw"), sc.get("away_win"))
    return None


def _results(payload: Any) -> list[Any]:
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict) and isinstance(payload.get("results"), list):
        return payload["results"]
    return []


def _num(v: Any) -> float | int | None:
    if v is None:
        return None
    try:
        n = float(v)
    except (TypeError, ValueError):
        return None
    if n == int(n):
        return int(n)
    return n
