from __future__ import annotations

import os
from typing import Any

from pipeline.config import load_config
from pipeline.coupon import build_coupon
from pipeline.gemini_orch.client import budget_ok, has_api_key
from pipeline.gemini_orch.nodes import context_brief, forecast_match
from pipeline.gemini_orch.usage import spent_today_usd
from pipeline.http import request_json
from pipeline.ingest.odds import BSD_API, normalize_bsd_shortcut_odds, normalize_live_odds_rows
from pipeline.io_util import read_json, write_json
from pipeline.manifest import refresh_manifest
from pipeline.parlay import build_parlay_picks
from pipeline.paths import COUPONS, PLAYBOOK
from pipeline.scope import league_matches_hints, resolve_league_hints
from pipeline.staking import best_edge_candidate, best_value_pick
from pipeline.teams import load_teams, match_team_context
from pipeline.timeutil import chile_today, parse_iso, to_chile
from pipeline.value_legs import collect_value_legs


def run_live_sample() -> dict[str, Any]:
    """Elige un partido en curso del alcance de ligas y genera oportunidades (simple + same-match)."""
    cfg = load_config()
    day = chile_today()
    warnings: list[str] = []
    hints = resolve_league_hints(cfg.get("scope_leagues"))
    key = os.environ.get("BSD_API_KEY", "").strip()
    if not key:
        coupon = _empty_live(day, cfg, ["Sin BSD_API_KEY; no se puede listar partidos en vivo."])
        return coupon

    headers = {"Authorization": f"Token {key}", "Accept": "application/json"}
    try:
        live_rows = _fetch_live_events(headers)
    except Exception as exc:  # noqa: BLE001
        coupon = _empty_live(day, cfg, [f"bsd live: {exc}"])
        return coupon

    if hints:
        scoped = [ev for ev in live_rows if league_matches_hints(ev.get("league"), hints)]
    else:
        scoped = [ev for ev in live_rows if _default_live_league(ev.get("league"))]
    if not scoped:
        scoped = live_rows
        warnings.append("Ningún live en el alcance; se usa el mejor live disponible.")

    match = _pick_best_live(scoped, headers, warnings)
    if not match:
        coupon = _empty_live(day, cfg, warnings + ["No hay partidos en vivo con cuotas usable."])
        return coupon

    if not has_api_key():
        coupon = _empty_live(
            day,
            cfg,
            warnings + [f"Sin GEMINI_API_KEY. Partido candidato: {match.get('home')} vs {match.get('away')}"],
        )
        # Igual persistimos el candidato para la UI
        coupon["candidate"] = {
            "home": match.get("home"),
            "away": match.get("away"),
            "league": match.get("league"),
            "minute": match.get("minute"),
            "home_score": match.get("home_score"),
            "away_score": match.get("away_score"),
            "bsd_event_id": match.get("bsd_event_id"),
        }
        write_json(COUPONS / "live_sample.json", coupon)
        refresh_manifest()
        return coupon

    playbook = read_json(PLAYBOOK, default={"rules": [], "biases": []})
    teams_store = load_teams()
    team_stats = match_team_context(teams_store, match)
    daily_budget = float(cfg["daily_budget_usd"])
    context = {}
    if budget_ok(daily_budget):
        ctx_res = context_brief(match, allow_search=False, team_stats=team_stats)
        context = ctx_res.get("data") if ctx_res.get("ok") else {"team_stats": team_stats}
        if not isinstance(context, dict):
            context = {"team_stats": team_stats}
    context = dict(context or {})
    context["live"] = {
        "minute": match.get("minute"),
        "home_score": match.get("home_score"),
        "away_score": match.get("away_score"),
        "status": match.get("status"),
    }

    fc = forecast_match(match, context, [], playbook, use_pro=False)
    if not fc.get("ok") or not isinstance(fc.get("data"), dict):
        warnings.append(f"Forecast live falló: {fc.get('error')}")
        coupon = _empty_live(day, cfg, warnings)
        coupon["candidate"] = {
            "home": match.get("home"),
            "away": match.get("away"),
            "league": match.get("league"),
            "bsd_event_id": match.get("bsd_event_id"),
        }
        write_json(COUPONS / "live_sample.json", coupon)
        refresh_manifest()
        return coupon

    data = fc["data"]
    from pipeline.analyze import _normalize_probs

    _normalize_probs(data)
    try:
        data["confidence"] = float(data.get("confidence") or 0.4)
    except (TypeError, ValueError):
        data["confidence"] = 0.4

    remaining = float(cfg["bankroll_clp"]) * float(cfg["max_daily_exposure_pct"])
    match_odds = match.get("odds") or {}
    meta = {
        "match_id": match.get("id") or match.get("bsd_event_id"),
        "bsd_event_id": match.get("bsd_event_id"),
        "home": match.get("home"),
        "away": match.get("away"),
        "league": match.get("league"),
        "kickoff_chile": match.get("kickoff_chile"),
        "rationale": data.get("rationale"),
        "status": "propuesta",
        "model": fc.get("model"),
        "type": "single",
        "live": True,
        "minute": match.get("minute"),
        "home_score": match.get("home_score"),
        "away_score": match.get("away_score"),
    }
    picks: list[dict[str, Any]] = []
    pick = best_value_pick(data, match_odds, cfg, remaining)
    if pick:
        remaining -= pick["stake_clp"]
        picks.append({**pick, **meta})
    else:
        near = best_edge_candidate(data, match_odds)
        if near:
            from pipeline.staking import select_relaxed_picks

            relaxed = select_relaxed_picks([{**near, **meta}], cfg, remaining, max_n=1)
            picks.extend(relaxed)
            if relaxed:
                remaining -= relaxed[0]["stake_clp"]
                warnings.append("Muestra live con sugerencia conservadora (bajo umbral).")

    leg_pool = collect_value_legs(data, match_odds, cfg, meta)
    if remaining >= float(cfg["min_stake_clp"]) and leg_pool:
        # Solo same-match en muestra de un partido
        parlays = build_parlay_picks(leg_pool, cfg, remaining, max_same_match=2, max_multi=0)
        picks.extend(parlays)

    status = "ok" if picks else "empty"
    warnings.insert(
        0,
        (
            f"Muestra en vivo: {match.get('home')} vs {match.get('away')} "
            f"({match.get('league')}) {match.get('home_score')}-{match.get('away_score')} "
            f"min {match.get('minute')}"
        ),
    )
    coupon = build_coupon(
        day=day.isoformat(),
        status=status,
        warnings=warnings,
        picks=picks,
        incomplete=False,
        kill_switch=False,
        usage_usd=spent_today_usd(),
        scope_leagues=list(cfg.get("scope_leagues") or []),
        live=True,
    )
    coupon["candidate"] = {
        "home": match.get("home"),
        "away": match.get("away"),
        "league": match.get("league"),
        "minute": match.get("minute"),
        "home_score": match.get("home_score"),
        "away_score": match.get("away_score"),
        "bsd_event_id": match.get("bsd_event_id"),
    }
    write_json(COUPONS / "live_sample.json", coupon)
    refresh_manifest()
    return coupon


def _empty_live(day, cfg, warnings: list[str]) -> dict[str, Any]:
    coupon = build_coupon(
        day=day.isoformat(),
        status="empty",
        warnings=warnings,
        picks=[],
        incomplete=True,
        kill_switch=False,
        usage_usd=spent_today_usd(),
        scope_leagues=list(cfg.get("scope_leagues") or []),
        live=True,
    )
    write_json(COUPONS / "live_sample.json", coupon)
    refresh_manifest()
    return coupon


def _default_live_league(name: str | None) -> bool:
    low = f"{name or ''}".lower()
    keys = (
        "premier",
        "la liga",
        "laliga",
        "serie a",
        "bundesliga",
        "ligue 1",
        "champions",
        "libertadores",
        "chile",
        "primera",
        "mls",
        "brasil",
        "brazil",
        "argentina",
    )
    return any(k in low for k in keys)


def _fetch_live_events(headers: dict[str, str]) -> list[dict[str, Any]]:
    payload = request_json(f"{BSD_API}/events/live/", headers=headers, params={"limit": 100})
    rows = payload.get("results") if isinstance(payload, dict) else payload
    if not isinstance(rows, list):
        rows = []
    out: list[dict[str, Any]] = []
    for item in rows:
        if not isinstance(item, dict):
            continue
        home = item.get("home_team") or item.get("home")
        away = item.get("away_team") or item.get("away")
        eid = item.get("id")
        if not home or not away or eid is None:
            continue
        league = item.get("league_name")
        if not league and isinstance(item.get("league"), dict):
            league = item["league"].get("name")
        elif isinstance(item.get("league"), str):
            league = item.get("league")
        kickoff = item.get("event_date") or item.get("kickoff") or item.get("date")
        kickoff_chile = None
        if kickoff:
            try:
                kickoff_chile = to_chile(parse_iso(kickoff)).isoformat()
            except Exception:  # noqa: BLE001
                kickoff_chile = str(kickoff)
        out.append(
            {
                "id": str(eid),
                "bsd_event_id": int(eid),
                "home": home,
                "away": away,
                "league": league,
                "kickoff": kickoff,
                "kickoff_chile": kickoff_chile,
                "status": item.get("status") or item.get("state") or "live",
                "minute": item.get("current_minute")
                if item.get("current_minute") is not None
                else item.get("minute"),
                "home_score": item.get("home_score")
                if item.get("home_score") is not None
                else (item.get("score") or {}).get("home"),
                "away_score": item.get("away_score")
                if item.get("away_score") is not None
                else (item.get("score") or {}).get("away"),
            }
        )
    return out


def _pick_best_live(
    events: list[dict[str, Any]],
    headers: dict[str, str],
    warnings: list[str],
) -> dict[str, Any] | None:
    # Prioriza ligas top y minuto medio (más mercado vivo útil).
    ranked = sorted(
        events,
        key=lambda e: (
            10 if _default_live_league(e.get("league")) else 3,
            -abs(int(e.get("minute") or 45) - 40),
        ),
        reverse=True,
    )
    for ev in ranked[:12]:
        eid = ev.get("bsd_event_id")
        if eid is None:
            continue
        try:
            odds = _fetch_live_odds(headers, int(eid))
        except Exception as exc:  # noqa: BLE001
            warnings.append(f"odds live {eid}: {exc}")
            continue
        h2h = (odds.get("h2h") or {})
        if len(h2h) < 2 and not odds.get("totals") and not odds.get("btts"):
            continue
        ev = dict(ev)
        ev["odds"] = odds
        return ev
    return None


def _fetch_live_odds(headers: dict[str, str], event_id: int) -> dict[str, Any]:
    shortcut = request_json(f"{BSD_API}/events/{event_id}/odds/", headers=headers)
    odds = normalize_bsd_shortcut_odds(shortcut if isinstance(shortcut, dict) else {})
    try:
        live_payload = request_json(
            f"{BSD_API}/odds/",
            headers=headers,
            params={
                "event_id": event_id,
                "bookmaker_slug": "consensus",
                "is_live": "true",
                "limit": 100,
            },
        )
        rows = live_payload.get("results") if isinstance(live_payload, dict) else live_payload
        mapped = normalize_live_odds_rows(rows if isinstance(rows, list) else [])
        # Overlay live prices onto shortcut structure when present
        if mapped.get("1x2_home"):
            odds.setdefault("h2h", {})["home"] = mapped["1x2_home"]
        if mapped.get("1x2_draw"):
            odds.setdefault("h2h", {})["draw"] = mapped["1x2_draw"]
        if mapped.get("1x2_away"):
            odds.setdefault("h2h", {})["away"] = mapped["1x2_away"]
        if mapped.get("ou_over_2_5"):
            odds.setdefault("totals", {})["Over:2.5"] = mapped["ou_over_2_5"]
        if mapped.get("ou_under_2_5"):
            odds.setdefault("totals", {})["Under:2.5"] = mapped["ou_under_2_5"]
        if mapped.get("btts_yes"):
            odds.setdefault("btts", {})["yes"] = mapped["btts_yes"]
        if mapped.get("btts_no"):
            odds.setdefault("btts", {})["no"] = mapped["btts_no"]
    except Exception:  # noqa: BLE001
        pass
    return odds
