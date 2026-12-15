from __future__ import annotations

from datetime import date
from typing import Any

from pipeline.bets import apply_auto_mark_placed
from pipeline.config import load_config, save_config
from pipeline.coupon import build_coupon
from pipeline.gemini_orch.client import budget_ok, embed_texts, has_api_key
from pipeline.gemini_orch.nodes import context_brief, forecast_match
from pipeline.gemini_orch.usage import spent_today_usd
from pipeline.ingest.fixtures import fetch_day_matches
from pipeline.io_util import read_json, write_json
from pipeline.manifest import refresh_manifest
from pipeline.parlay import build_parlay_picks
from pipeline.paths import CALIBRATION, CONTEXT_CACHE, COUPONS, LEDGER, MATCHES, PLAYBOOK
from pipeline.rag.store import retrieve, upsert_chunks
from pipeline.scope import resolve_league_hints
from pipeline.screen import screen_candidates
from pipeline.staking import (
    best_edge_candidate,
    best_value_pick,
    evaluate_kill_switch,
    guarantee_one_pick,
    select_relaxed_picks,
)
from pipeline.teams import load_teams, match_team_context
from pipeline.timeutil import chile_today, kickoff_date_chile
from pipeline.value_legs import collect_value_legs


def _finalize_coupon(coupon: dict[str, Any], cfg: dict[str, Any] | None = None) -> dict[str, Any]:
    cfg = cfg if cfg is not None else load_config()
    apply_auto_mark_placed(coupon, cfg)
    write_json(COUPONS / f"{coupon['date']}.json", coupon)
    refresh_manifest()
    return coupon


def run_analyze_horizon(start: date | None = None, days: int = 3) -> dict[str, Any]:
    """Analiza `days` jornadas Chile a partir de `start` (default: hoy)."""
    start = start or chile_today()
    days = max(1, int(days))
    coupons: list[dict[str, Any]] = []
    for i in range(days):
        day = date.fromordinal(start.toordinal() + i)
        coupons.append(run_analyze(day))
    coupons = _ensure_today_has_pick(coupons)
    return {
        "start": start.isoformat(),
        "days": days,
        "coupons": [{"date": c.get("date"), "status": c.get("status"), "picks": len(c.get("picks") or [])} for c in coupons],
        "results": coupons,
    }


def _ensure_today_has_pick(coupons: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Si el cupón de hoy está vacío (y no pausado), anticipa 1 pick del primer día posterior con picks."""
    if not coupons:
        return coupons
    today = coupons[0]
    if today.get("kill_switch"):
        return coupons
    if today.get("picks"):
        return coupons

    for later in coupons[1:]:
        later_picks = later.get("picks") or []
        if not later_picks:
            continue
        pick = dict(later_picks[0])
        src = later.get("date") or ""
        pick["anticipated_from"] = src
        warnings = list(today.get("warnings") or [])
        warnings = [w for w in warnings if "Cupón vacío" not in w]
        warnings.append(f"Sin candidatos futuros hoy; se anticipa 1 pick de {src}.")
        filled = build_coupon(
            day=str(today.get("date") or ""),
            status="ok",
            warnings=warnings,
            picks=[pick],
            incomplete=bool(today.get("incomplete")),
            kill_switch=False,
            kill_reason="",
            usage_usd=float(today.get("usage_usd") or 0),
            scope_leagues=list(today.get("scope_leagues") or []),
        )
        coupons[0] = _finalize_coupon(filled)
        break
    return coupons


def run_analyze(day: date | None = None) -> dict[str, Any]:
    day = day or chile_today()
    cfg = load_config()
    ledger = read_json(LEDGER, default={"peak_bankroll_clp": cfg["bankroll_clp"], "entries": []})
    cal = read_json(CALIBRATION, default={}) or {}
    kill, reason = evaluate_kill_switch(cfg, ledger, cal.get("last_yield_30d"))
    if kill and not cfg.get("kill_switch"):
        cfg["kill_switch"] = True
        cfg["kill_switch_reason"] = reason
        save_config(cfg)

    # Sin gastar APIs deportivas ni Gemini si está pausado
    if kill:
        coupon = build_coupon(
            day=day.isoformat(),
            status="paused",
            warnings=[reason],
            picks=[],
            incomplete=False,
            kill_switch=True,
            kill_reason=reason,
            usage_usd=spent_today_usd(),
        )
        write_json(COUPONS / f"{day.isoformat()}.json", coupon)
        refresh_manifest()
        return coupon

    league_hints = resolve_league_hints(cfg.get("scope_leagues"))
    bundle = fetch_day_matches(day, league_hints=league_hints)
    write_json(MATCHES / f"{day.isoformat()}.json", bundle)
    warnings = list(bundle.get("warnings") or [])
    incomplete = bool(bundle.get("incomplete"))
    if league_hints:
        warnings.append(f"Alcance: {', '.join(cfg.get('scope_leagues') or [])}")

    day_s = day.isoformat()
    matches = [
        m
        for m in (bundle.get("matches") or [])
        if (m.get("kickoff") or m.get("kickoff_chile"))
        and kickoff_date_chile(m.get("kickoff") or m.get("kickoff_chile")) == day_s
    ]
    # Con alcance estrecho, no hace falta pedir 12 candidatos.
    max_cand = int(cfg["max_candidates"])
    if league_hints:
        max_cand = min(max_cand, max(4, len(matches)))
    candidates = screen_candidates(matches, max_cand)
    if not candidates:
        warnings.append("Sin candidatos con cuotas futuras. Cupón vacío.")
        coupon = build_coupon(
            day=day.isoformat(),
            status="empty" if not incomplete else "datos_incompletos",
            warnings=warnings,
            picks=[],
            incomplete=incomplete,
            kill_switch=False,
            usage_usd=spent_today_usd(),
        )
        write_json(COUPONS / f"{day.isoformat()}.json", coupon)
        refresh_manifest()
        return coupon

    if not has_api_key():
        warnings.append("Sin GEMINI_API_KEY: no se generan picks (no se inventan probabilidades).")
        coupon = build_coupon(
            day=day.isoformat(),
            status="datos_incompletos",
            warnings=warnings,
            picks=[],
            incomplete=True,
            kill_switch=False,
            usage_usd=spent_today_usd(),
        )
        write_json(COUPONS / f"{day.isoformat()}.json", coupon)
        refresh_manifest()
        return coupon

    playbook = read_json(PLAYBOOK, default={"rules": [], "biases": []})
    teams_store = load_teams()
    picks: list[dict[str, Any]] = []
    near_misses: list[dict[str, Any]] = []
    leg_pool: list[dict[str, Any]] = []
    remaining = float(cfg["bankroll_clp"]) * float(cfg["max_daily_exposure_pct"])
    daily_cap = remaining
    rag_chunks_to_add: list[dict[str, Any]] = []
    rag_texts: list[str] = []
    daily_budget = float(cfg["daily_budget_usd"])

    for match in candidates:
        if not budget_ok(daily_budget):
            warnings.append("Presupuesto diario de tokens alcanzado; se detiene el análisis.")
            break
        team_stats = match_team_context(teams_store, match)
        top = _is_top_league(match)
        allow_search = top and budget_ok(daily_budget * 0.5)
        context = _cached_or_fresh_context(match, day_s, allow_search=allow_search, team_stats=team_stats)
        snippets = _rag_snippets(match)
        # Flash por defecto; Pro solo liga top y presupuesto holgado
        use_pro = top and budget_ok(daily_budget * 0.7)
        fc = forecast_match(match, context or {}, snippets, playbook, use_pro=use_pro)
        if not fc.get("ok") or not isinstance(fc.get("data"), dict):
            warnings.append(f"Forecast falló {match.get('home')} vs {match.get('away')}: {fc.get('error')}")
            continue
        data = fc["data"]
        _normalize_probs(data)
        if data.get("confidence") is not None:
            try:
                data["confidence"] = float(data["confidence"])
            except (TypeError, ValueError):
                data["confidence"] = 0.4
        else:
            data["confidence"] = 0.4
        match_odds = match.get("odds") or {}
        pick = best_value_pick(data, match_odds, cfg, remaining)
        rationale = data.get("rationale")
        text = (
            f"{match.get('home')} vs {match.get('away')} ({match.get('league')}): "
            f"{rationale or ''} ctx={context}"
        )[:1200]
        rag_chunks_to_add.append(
            {
                "date": day.isoformat(),
                "home": match.get("home"),
                "away": match.get("away"),
                "league": match.get("league"),
                "text": text,
                "kind": "preview",
            }
        )
        rag_texts.append(text)
        meta = {
            "match_id": match.get("id"),
            "bsd_event_id": match.get("bsd_event_id"),
            "home": match.get("home"),
            "away": match.get("away"),
            "league": match.get("league"),
            "kickoff_chile": match.get("kickoff_chile"),
            "rationale": rationale,
            "status": "propuesta",
            "model": fc.get("model"),
            "type": "single",
        }
        leg_pool.extend(collect_value_legs(data, match_odds, cfg, meta))
        if not pick:
            near = best_edge_candidate(data, match_odds)
            if near is not None:
                near_misses.append({**near, **meta})
            continue
        remaining -= pick["stake_clp"]
        picks.append({**pick, **meta})

    if not picks and near_misses:
        # Garantía: al menos 1 pick conservador si hubo forecasts
        relaxed = select_relaxed_picks(near_misses, cfg, daily_cap, max_n=2)
        if not relaxed:
            relaxed = guarantee_one_pick(near_misses, cfg, daily_cap)
        if relaxed:
            picks.extend(relaxed)
            warnings.append(
                f"Cupón rellenado con {len(relaxed)} sugerencia(s) conservadora(s) (bajo umbral de valor)."
            )

    if remaining >= float(cfg["min_stake_clp"]) and leg_pool:
        parlays = build_parlay_picks(leg_pool, cfg, remaining)
        if parlays:
            picks.extend(parlays)
            warnings.append(f"Se agregaron {len(parlays)} combinada(s) con edge/confianza filtrados.")

    if rag_texts and has_api_key() and budget_ok(daily_budget):
        try:
            vecs = embed_texts(rag_texts)
            if len(vecs) == len(rag_chunks_to_add):
                upsert_chunks(rag_chunks_to_add, vecs)
        except Exception as exc:  # noqa: BLE001
            warnings.append(f"RAG upsert: {exc}")

    status = "ok" if picks else ("empty" if not incomplete else "datos_incompletos")
    coupon = build_coupon(
        day=day.isoformat(),
        status=status,
        warnings=warnings,
        picks=picks,
        incomplete=incomplete,
        kill_switch=False,
        usage_usd=spent_today_usd(),
        scope_leagues=list(cfg.get("scope_leagues") or []),
    )
    return _finalize_coupon(coupon, cfg)


def _is_top_league(match: dict[str, Any]) -> bool:
    league = f"{match.get('league') or ''}".lower()
    return any(k in league for k in ("champions", "premier", "libertadores", "mundial", "la liga"))


def _context_cache_path(match: dict[str, Any], day_s: str):
    mid = match.get("id") or f"{match.get('home')}_{match.get('away')}"
    safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in str(mid))[:80]
    return CONTEXT_CACHE / f"{safe}_{day_s}.json"


def _cached_or_fresh_context(
    match: dict[str, Any],
    day_s: str,
    *,
    allow_search: bool,
    team_stats: dict[str, Any] | None,
) -> dict[str, Any]:
    path = _context_cache_path(match, day_s)
    cached = read_json(path, default=None)
    if isinstance(cached, dict) and cached.get("data"):
        context = dict(cached["data"])
        if team_stats and "team_stats" not in context:
            context["team_stats"] = team_stats
        return context

    ctx_res = context_brief(match, allow_search=allow_search, team_stats=team_stats)
    context = ctx_res.get("data") if ctx_res.get("ok") else {"team_stats": team_stats}
    if not isinstance(context, dict):
        context = {"team_stats": team_stats}
    if team_stats and "team_stats" not in context:
        context["team_stats"] = team_stats
    try:
        write_json(path, {"data": context, "model": ctx_res.get("model"), "ok": bool(ctx_res.get("ok"))})
    except Exception:  # noqa: BLE001
        pass
    return context


def _rag_snippets(match: dict[str, Any]) -> list[str]:
    query = f"{match.get('home')} {match.get('away')} {match.get('league')} forma reciente lesiones"
    try:
        vecs = embed_texts([query])
    except Exception:
        return []
    if not vecs:
        return []
    hits = retrieve(vecs[0], {"home": match.get("home"), "away": match.get("away")}, k=8)
    return [str(h.get("text") or "") for h in hits if h.get("text")]


def _normalize_probs(data: dict[str, Any]) -> None:
    probs = data.get("probs")
    if not isinstance(probs, dict):
        data["probs"] = {}
        return
    clean = {}
    for k, v in probs.items():
        try:
            fv = float(v)
        except (TypeError, ValueError):
            continue
        clean[str(k)] = min(0.95, max(0.02, fv))
    data["probs"] = clean
