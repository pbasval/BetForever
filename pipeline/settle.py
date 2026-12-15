from __future__ import annotations

from typing import Any

from pipeline.config import load_config, save_config
from pipeline.gemini_orch.client import budget_ok, has_api_key
from pipeline.gemini_orch.nodes import review_pick
from pipeline.ingest.fixtures import fetch_finished_results
from pipeline.io_util import read_json, write_json
from pipeline.manifest import refresh_manifest
from pipeline.names import similar
from pipeline.paths import CALIBRATION, COUPONS, LEDGER, PLAYBOOK
from pipeline.teams import apply_finished_match, load_teams, save_teams
from pipeline.timeutil import chile_today


def settle_pick(pick: dict[str, Any], home_goals: int, away_goals: int) -> str:
    mid = pick.get("id") or ""
    if mid.startswith("1x2_home"):
        return "ganada" if home_goals > away_goals else "perdida"
    if mid.startswith("1x2_draw"):
        return "ganada" if home_goals == away_goals else "perdida"
    if mid.startswith("1x2_away"):
        return "ganada" if home_goals < away_goals else "perdida"
    if mid.startswith("dc_1x"):
        return "ganada" if home_goals >= away_goals else "perdida"
    if mid.startswith("dc_12"):
        return "ganada" if home_goals != away_goals else "perdida"
    if mid.startswith("dc_x2"):
        return "ganada" if home_goals <= away_goals else "perdida"
    if mid.startswith("ou_over_2_5"):
        return "ganada" if home_goals + away_goals > 2 else "perdida"
    if mid.startswith("ou_under_2_5"):
        return "ganada" if home_goals + away_goals < 3 else "perdida"
    if mid.startswith("btts_yes"):
        return "ganada" if home_goals > 0 and away_goals > 0 else "perdida"
    if mid.startswith("btts_no"):
        return "ganada" if home_goals == 0 or away_goals == 0 else "perdida"
    if mid.startswith("ah_"):
        line = pick.get("line")
        try:
            line_f = float(line)
        except (TypeError, ValueError):
            return "nula"
        if "home" in mid:
            diff = home_goals - away_goals + line_f
        else:
            diff = away_goals - home_goals + line_f
        if diff > 0:
            return "ganada"
        if diff == 0:
            return "nula"
        return "perdida"
    return "nula"


def settle_parlay(pick: dict[str, Any], results: list[dict[str, Any]]) -> tuple[str | None, dict[str, Any] | None]:
    """Liquida combinada: todas las legs deben tener resultado. Retorna (outcome, result_meta)."""
    legs = pick.get("legs") or []
    if len(legs) < 2:
        return None, None
    outcomes: list[str] = []
    leg_results: list[dict[str, Any]] = []
    for leg in legs:
        match = _find_result(leg, results)
        if not match:
            return None, None
        out = settle_pick(leg, match["home_goals"], match["away_goals"])
        outcomes.append(out)
        leg_results.append(
            {
                "home": leg.get("home"),
                "away": leg.get("away"),
                "home_goals": match["home_goals"],
                "away_goals": match["away_goals"],
                "outcome": out,
            }
        )
    if any(o == "perdida" for o in outcomes):
        outcome = "perdida"
    elif any(o == "nula" for o in outcomes):
        outcome = "nula"
    elif all(o == "ganada" for o in outcomes):
        outcome = "ganada"
    else:
        outcome = "nula"
    return outcome, {"legs": leg_results}


def run_settle() -> dict[str, Any]:
    cfg = load_config()
    results = fetch_finished_results(lookback_days=4)
    ledger = read_json(LEDGER, default={"peak_bankroll_clp": cfg["bankroll_clp"], "entries": []})
    playbook = read_json(PLAYBOOK, default={"rules": [], "biases": []})
    lessons: list[str] = playbook.setdefault("lessons", []) if isinstance(playbook, dict) else []
    teams_store = load_teams()
    settled = 0
    pnl = 0
    for path in sorted(COUPONS.glob("*.json")):
        coupon = read_json(path, default=None)
        if not coupon:
            continue
        changed = False
        for pick in coupon.get("picks") or []:
            if pick.get("status") in {"ganada", "perdida", "nula"}:
                continue
            is_parlay = pick.get("type") == "parlay" or bool(pick.get("legs"))
            if is_parlay:
                outcome, result_meta = settle_parlay(pick, results)
                if outcome is None:
                    continue
                pick["result"] = result_meta
                match = None
            else:
                match = _find_result(pick, results)
                if not match:
                    continue
                outcome = settle_pick(pick, match["home_goals"], match["away_goals"])
                pick["result"] = {
                    "home_goals": match["home_goals"],
                    "away_goals": match["away_goals"],
                    "source_id": match.get("id"),
                }
            pick["outcome"] = outcome
            placed = pick.get("status") == "colocada" or pick.get("placed") is True
            if (
                not placed
                and cfg.get("auto_mark_placed", True)
                and pick.get("status") == "propuesta"
            ):
                placed = True
            if placed:
                pick["placed"] = True
                pick["status"] = outcome
                # Historial de apuestas colocadas (antes y después de liquidar)
                ledger["entries"].append(
                    {
                        "date": coupon.get("date"),
                        "pick_id": pick.get("id"),
                        "match": f"{pick.get('home')} vs {pick.get('away')}",
                        "market": pick.get("market"),
                        "selection": pick.get("selection"),
                        "odds": pick.get("odds"),
                        "stake_clp": pick.get("stake_clp"),
                        "delta_clp": 0,
                        "outcome": outcome,
                        "bankroll_after": cfg["bankroll_clp"],
                        "placed": True,
                        "type": pick.get("type") or "single",
                    }
                )
                stake = int(pick.get("stake_clp") or 0)
                odds = float(pick.get("odds") or 0)
                if outcome == "ganada":
                    delta = int(round(stake * (odds - 1)))
                elif outcome == "perdida":
                    delta = -stake
                else:
                    delta = 0
                cfg["bankroll_clp"] = int(cfg["bankroll_clp"]) + delta
                pnl += delta
                ledger["entries"][-1]["delta_clp"] = delta
                ledger["entries"][-1]["bankroll_after"] = cfg["bankroll_clp"]
            elif pick.get("status") == "propuesta":
                pick["status"] = "no_colocada"
            if is_parlay:
                for leg in pick.get("legs") or []:
                    leg_match = _find_result(leg, results)
                    if not leg_match:
                        continue
                    apply_finished_match(
                        teams_store,
                        {
                            "home": leg.get("home"),
                            "away": leg.get("away"),
                            "home_goals": leg_match["home_goals"],
                            "away_goals": leg_match["away_goals"],
                        },
                    )
            elif match:
                apply_finished_match(
                    teams_store,
                    {
                        "home": pick.get("home"),
                        "away": pick.get("away"),
                        "home_goals": match["home_goals"],
                        "away_goals": match["away_goals"],
                    },
                )
            settled += 1
            changed = True
            # Review LLM solo si queda presupuesto holgado (barato / opcional)
            review_budget = float(cfg["daily_budget_usd"]) * 0.35
            if has_api_key() and budget_ok(review_budget):
                rev = review_pick(pick, pick["result"])
                if rev.get("ok") and isinstance(rev.get("data"), dict):
                    pick["lesson"] = rev["data"].get("lesson")
                    if rev["data"].get("lesson"):
                        lessons.append(str(rev["data"]["lesson"]))
        if changed:
            write_json(path, coupon)
    ledger["peak_bankroll_clp"] = max(
        int(ledger.get("peak_bankroll_clp") or 0),
        int(cfg["bankroll_clp"]),
        int(cfg.get("starting_bankroll_clp") or 0),
    )
    write_json(LEDGER, ledger)
    save_teams(teams_store)
    save_config(cfg)
    _update_calibration()
    refresh_manifest()
    playbook["lessons"] = lessons[-80:]
    write_json(PLAYBOOK, playbook)
    return {"settled": settled, "pnl_clp": pnl, "bankroll_clp": cfg["bankroll_clp"]}


def _find_result(pick: dict[str, Any], results: list[dict[str, Any]]) -> dict[str, Any] | None:
    for row in results:
        if similar(pick.get("home") or "", row.get("home") or "") and similar(
            pick.get("away") or "", row.get("away") or ""
        ):
            return row
    return None


def _update_calibration() -> None:
    by_market: dict[str, dict[str, Any]] = {}
    brier_acc = 0.0
    brier_n = 0
    staked_30 = 0
    ret_30 = 0
    today = chile_today()
    for path in sorted(COUPONS.glob("*.json")):
        coupon = read_json(path, default={}) or {}
        for pick in coupon.get("picks") or []:
            outcome = pick.get("outcome")
            if outcome not in {"ganada", "perdida", "nula"}:
                continue
            market = pick.get("market") or "otro"
            rec = by_market.setdefault(market, {"n": 0, "won": 0, "staked": 0, "returned": 0})
            rec["n"] += 1
            if outcome == "ganada":
                rec["won"] += 1
            p = float(pick.get("model_prob") or 0)
            y = 1.0 if outcome == "ganada" else 0.0 if outcome == "perdida" else None
            if y is not None:
                brier_acc += (p - y) ** 2
                brier_n += 1
            day = coupon.get("date") or ""
            try:
                from datetime import date as date_cls

                d = date_cls.fromisoformat(day)
                age = (today - d).days
            except ValueError:
                age = 999
            if age <= 30 and pick.get("status") != "omitida" and pick.get("outcome"):
                # only count placed bankroll effect if ledger did; use stake if status is settled after placed
                if pick.get("placed") and pick.get("outcome") in {"ganada", "perdida", "nula"}:
                    stake = int(pick.get("stake_clp") or 0)
                    staked_30 += stake
                    if outcome == "ganada":
                        ret_30 += int(round(stake * float(pick.get("odds") or 1)))
                    elif outcome == "nula":
                        ret_30 += stake
    yield_30 = ((ret_30 - staked_30) / staked_30) if staked_30 else None
    write_json(
        CALIBRATION,
        {
            "by_market": by_market,
            "last_yield_30d": None if yield_30 is None else round(yield_30, 4),
            "brier": None if not brier_n else round(brier_acc / brier_n, 4),
        },
    )

