from __future__ import annotations

import os
from datetime import date
from typing import Any

from pipeline.http import request_json
from pipeline.ingest.odds import fetch_soccer_odds
from pipeline.names import similar
from pipeline.timeutil import kickoff_date_chile, parse_iso, to_chile

API_SPORTS = "https://v3.football.api-sports.io"
FOOTBALL_DATA = "https://api.football-data.org/v4"


def fetch_day_matches(day: date, league_hints: list[str] | None = None) -> dict[str, Any]:
    warnings: list[str] = []
    fixtures = _api_sports_fixtures(day, warnings)
    if not fixtures:
        fixtures = _football_data_matches(day, warnings)
    if league_hints:
        fixtures = [
            f
            for f in fixtures
            if any(h in f"{f.get('league') or ''} {f.get('country') or ''}".lower() for h in league_hints)
        ]
    odds_events, odds_warn = fetch_soccer_odds(day, league_hints=league_hints)
    warnings.extend(odds_warn)
    matches = _join_fixtures_odds(fixtures, odds_events, day)
    if league_hints:
        from pipeline.scope import filter_matches_by_scope

        matches = filter_matches_by_scope(matches, league_hints)
        warnings.append(f"Alcance ligas activo: {len(matches)} partidos tras filtro.")
    incomplete = not fixtures or not odds_events
    if incomplete:
        warnings.append("datos_incompletos: faltan fixtures y/o cuotas; no se inventan odds.")
    return {
        "date": day.isoformat(),
        "source": {
            "fixtures": "api-sports" if fixtures else "none",
            "odds": "bsd" if odds_events else "none",
        },
        "incomplete": incomplete,
        "warnings": warnings,
        "matches": matches,
        "scope_hints": list(league_hints) if league_hints else [],
    }


def fetch_finished_results(lookback_days: int = 3) -> list[dict[str, Any]]:
    warnings: list[str] = []
    key = os.environ.get("FOOTBALL_API_KEY", "").strip()
    results: list[dict[str, Any]] = []
    if key:
        from datetime import timedelta

        today = date.today()
        for i in range(lookback_days + 1):
            d = today - timedelta(days=i)
            try:
                payload = request_json(
                    f"{API_SPORTS}/fixtures",
                    headers={"x-apisports-key": key},
                    params={"date": d.isoformat()},
                )
                for item in payload.get("response") or []:
                    fixture = item.get("fixture") or {}
                    status = (fixture.get("status") or {}).get("short")
                    goals = item.get("goals") or {}
                    if status in {"FT", "AET", "PEN"} and goals.get("home") is not None:
                        teams = item.get("teams") or {}
                        results.append(
                            {
                                "id": str(fixture.get("id")),
                                "home": (teams.get("home") or {}).get("name"),
                                "away": (teams.get("away") or {}).get("name"),
                                "home_goals": int(goals["home"]),
                                "away_goals": int(goals["away"]),
                                "status": status,
                                "kickoff": fixture.get("date"),
                            }
                        )
            except Exception as exc:  # noqa: BLE001
                warnings.append(f"api-sports results {d}: {exc}")
    token = os.environ.get("FOOTBALL_DATA_TOKEN", "").strip()
    if not results and token:
        try:
            from datetime import timedelta

            end = date.today()
            start = end.fromordinal(end.toordinal() - lookback_days)
            payload = request_json(
                f"{FOOTBALL_DATA}/matches",
                headers={"X-Auth-Token": token},
                params={"dateFrom": start.isoformat(), "dateTo": end.isoformat(), "status": "FINISHED"},
            )
            for item in payload.get("matches") or []:
                score = ((item.get("score") or {}).get("fullTime") or {})
                if score.get("home") is None:
                    continue
                results.append(
                    {
                        "id": str(item.get("id")),
                        "home": (item.get("homeTeam") or {}).get("name"),
                        "away": (item.get("awayTeam") or {}).get("name"),
                        "home_goals": int(score["home"]),
                        "away_goals": int(score["away"]),
                        "status": "FT",
                        "kickoff": item.get("utcDate"),
                    }
                )
        except Exception as exc:  # noqa: BLE001
            warnings.append(f"football-data results: {exc}")
    for row in results:
        row["_warnings"] = warnings
    return results


def _api_sports_fixtures(day: date, warnings: list[str]) -> list[dict[str, Any]]:
    key = os.environ.get("FOOTBALL_API_KEY", "").strip()
    if not key:
        warnings.append("Sin FOOTBALL_API_KEY; se intenta football-data.org.")
        return []
    try:
        payload = request_json(
            f"{API_SPORTS}/fixtures",
            headers={"x-apisports-key": key},
            params={"date": day.isoformat()},
        )
        out = []
        for item in payload.get("response") or []:
            fixture = item.get("fixture") or {}
            teams = item.get("teams") or {}
            league = item.get("league") or {}
            kickoff = fixture.get("date")
            if not kickoff:
                continue
            if kickoff_date_chile(kickoff) != day.isoformat():
                continue
            out.append(
                {
                    "id": str(fixture.get("id")),
                    "home": (teams.get("home") or {}).get("name"),
                    "away": (teams.get("away") or {}).get("name"),
                    "league": league.get("name"),
                    "country": league.get("country"),
                    "kickoff": kickoff,
                    "kickoff_chile": to_chile(parse_iso(kickoff)).isoformat(),
                    "status": (fixture.get("status") or {}).get("short"),
                }
            )
        return out
    except Exception as exc:  # noqa: BLE001
        warnings.append(f"api-sports fixtures: {exc}")
        return []


def _football_data_matches(day: date, warnings: list[str]) -> list[dict[str, Any]]:
    token = os.environ.get("FOOTBALL_DATA_TOKEN", "").strip()
    if not token:
        warnings.append("Sin FOOTBALL_DATA_TOKEN; no hay fixtures.")
        return []
    try:
        payload = request_json(
            f"{FOOTBALL_DATA}/matches",
            headers={"X-Auth-Token": token},
            params={"dateFrom": day.isoformat(), "dateTo": day.isoformat()},
        )
        out = []
        for item in payload.get("matches") or []:
            kickoff = item.get("utcDate")
            if not kickoff or kickoff_date_chile(kickoff) != day.isoformat():
                continue
            comp = item.get("competition") or {}
            area = item.get("area") or {}
            out.append(
                {
                    "id": str(item.get("id")),
                    "home": (item.get("homeTeam") or {}).get("name"),
                    "away": (item.get("awayTeam") or {}).get("name"),
                    "league": comp.get("name"),
                    "country": area.get("name"),
                    "kickoff": kickoff,
                    "kickoff_chile": to_chile(parse_iso(kickoff)).isoformat(),
                    "status": item.get("status"),
                }
            )
        return out
    except Exception as exc:  # noqa: BLE001
        warnings.append(f"football-data fixtures: {exc}")
        return []


def _join_fixtures_odds(
    fixtures: list[dict[str, Any]],
    odds_events: list[dict[str, Any]],
    day: date,
) -> list[dict[str, Any]]:
    """Une fixtures del día con cuotas. Solo agrega odds-only si el kickoff cae en `day` (Chile)."""
    day_s = day.isoformat()
    used: set[int] = set()
    joined: list[dict[str, Any]] = []
    for fx in fixtures:
        best_i, best_score = -1, 0.0
        for i, ev in enumerate(odds_events):
            if i in used:
                continue
            score = 0.0
            if similar(fx["home"], ev["home"]) and similar(fx["away"], ev["away"]):
                score = 1.0
            elif similar(fx["home"], ev["home"]) or similar(fx["away"], ev["away"]):
                score = 0.5
            if score > best_score:
                best_score, best_i = score, i
        row = dict(fx)
        row["odds"] = {}
        if best_score >= 0.5 and best_i >= 0:
            used.add(best_i)
            ev = odds_events[best_i]
            row["odds"] = ev.get("odds") or {}
            row["bsd_event_id"] = ev.get("id")
            row["odds_event_id"] = ev.get("id")
        joined.append(row)
    for i, ev in enumerate(odds_events):
        if i in used:
            continue
        kickoff = ev.get("kickoff")
        if not kickoff or kickoff_date_chile(kickoff) != day_s:
            continue
        joined.append(
            {
                "id": f"odds-{ev.get('id')}",
                "home": ev.get("home"),
                "away": ev.get("away"),
                "league": ev.get("sport_title") or ev.get("sport_key"),
                "country": None,
                "kickoff": kickoff,
                "kickoff_chile": to_chile(parse_iso(kickoff)).isoformat(),
                "status": "NS",
                "odds": ev.get("odds") or {},
                "bsd_event_id": ev.get("id"),
                "odds_event_id": ev.get("id"),
            }
        )
    return joined
