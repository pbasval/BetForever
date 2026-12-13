"""Entrenamiento semanal ciego: sugiere sin ver el marcador; luego puntúa y actualiza teams."""

from __future__ import annotations

from typing import Any

from pipeline.config import load_config
from pipeline.gemini_orch.client import budget_ok, has_api_key
from pipeline.gemini_orch.nodes import forecast_match
from pipeline.io_util import write_json
from pipeline.paths import TRAIN_RUNS
from pipeline.settle import settle_pick
from pipeline.teams import (
    apply_finished_match,
    empty_store,
    load_teams,
    match_team_context,
    save_teams,
)
from pipeline.timeutil import chile_now, chile_today


def run_train(lookback_days: int = 7, max_matches: int = 24) -> dict[str, Any]:
    """
    Walk-forward ciego:
    por cada partido FT (cronológico): forecast SIN marcador ni Google Search,
    luego contrasta y recién ahí actualiza stats del equipo.
    """
    from pipeline.ingest.fixtures import fetch_finished_results

    cfg = load_config()
    lookback_days = max(1, int(lookback_days))
    max_matches = max(1, int(max_matches))
    results = fetch_finished_results(lookback_days=lookback_days)
    results_sorted = sorted(
        [r for r in results if r.get("home") and r.get("away") and r.get("home_goals") is not None],
        key=lambda r: r.get("kickoff") or "",
    )

    store = load_teams()
    if not isinstance(store.get("teams"), dict):
        store = empty_store()

    run: dict[str, Any] = {
        "started_at": chile_now().isoformat(),
        "lookback_days": lookback_days,
        "matches": [],
        "summary": {},
    }

    sample = results_sorted[-max_matches:]

    if not has_api_key():
        for match in sample:
            apply_finished_match(store, match)
        save_teams(store)
        run["finished_at"] = chile_now().isoformat()
        run["summary"] = {
            "ok": True,
            "reason": "sin GEMINI_API_KEY; solo actualización estadística",
            "n": len(sample),
            "teams": len(store.get("teams") or {}),
        }
        _write_run(run)
        return run

    correct = 0
    scored = 0
    skipped = 0

    for match in sample:
        if not budget_ok(float(cfg["daily_budget_usd"])):
            run["summary"]["budget_stop"] = True
            break

        blind_match = {
            "home": match.get("home"),
            "away": match.get("away"),
            "league": match.get("league") or "unknown",
            "country": match.get("country"),
            "kickoff": match.get("kickoff"),
            "kickoff_chile": match.get("kickoff"),
            "odds": {},
        }
        # Stats previas al partido actual (todavía no se aplicó este resultado)
        team_ctx = match_team_context(store, blind_match)
        context = {
            "team_stats": team_ctx,
            "injuries": [],
            "notes": ["train ciego: sin búsqueda web ni marcador"],
            "motivation": "",
            "confidence": 0.4,
            "blind": True,
        }
        fc = forecast_match(
            blind_match,
            context,
            rag_snippets=[],
            playbook={"rules": [], "biases": [], "mode": "train_blind"},
            use_pro=False,
        )
        if not fc.get("ok") or not isinstance(fc.get("data"), dict):
            skipped += 1
            apply_finished_match(store, match)
            continue

        data = fc["data"]
        probs = data.get("probs") if isinstance(data.get("probs"), dict) else {}
        pick_id, model_prob = _best_1x2(probs)
        outcome = settle_pick(
            {"id": pick_id},
            int(match["home_goals"]),
            int(match["away_goals"]),
        )
        scored += 1
        if outcome == "ganada":
            correct += 1

        run["matches"].append(
            {
                "home": match.get("home"),
                "away": match.get("away"),
                "kickoff": match.get("kickoff"),
                "score": f"{match.get('home_goals')}-{match.get('away_goals')}",
                "suggested": pick_id,
                "model_prob": model_prob,
                "outcome": outcome,
                "rationale": data.get("rationale"),
            }
        )
        # Recién ahora el resultado entra a las propiedades del equipo
        apply_finished_match(store, match)

    save_teams(store)
    run["finished_at"] = chile_now().isoformat()
    run["summary"] = {
        "ok": True,
        "scored": scored,
        "correct": correct,
        "accuracy": None if not scored else round(correct / scored, 4),
        "skipped": skipped,
        "teams": len(store.get("teams") or {}),
    }
    _write_run(run)
    return run


def _best_1x2(probs: dict[str, Any]) -> tuple[str, float]:
    candidates = {
        "1x2_home": float(probs.get("1x2_home") or 0),
        "1x2_draw": float(probs.get("1x2_draw") or 0),
        "1x2_away": float(probs.get("1x2_away") or 0),
    }
    best = max(candidates.items(), key=lambda x: x[1])
    return best[0], best[1]


def _write_run(run: dict[str, Any]) -> None:
    TRAIN_RUNS.mkdir(parents=True, exist_ok=True)
    day = chile_today().isoformat()
    stamp = chile_now().strftime("%H%M%S")
    write_json(TRAIN_RUNS / f"{day}_{stamp}.json", run)
