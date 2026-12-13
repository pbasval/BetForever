from __future__ import annotations

import math
from typing import Any


MARKET_LABELS = {
    "1x2_home": ("Resultado final", "Local"),
    "1x2_draw": ("Resultado final", "Empate"),
    "1x2_away": ("Resultado final", "Visita"),
    "dc_1x": ("Doble oportunidad", "Local o empate"),
    "dc_12": ("Doble oportunidad", "Local o visita"),
    "dc_x2": ("Doble oportunidad", "Visita o empate"),
    "ou_over_2_5": ("Más/Menos 2.5", "Más de 2.5 goles"),
    "ou_under_2_5": ("Más/Menos 2.5", "Menos de 2.5 goles"),
    "btts_yes": ("Ambos marcan", "Sí"),
    "btts_no": ("Ambos marcan", "No"),
    "ah_home": ("Hándicap", "Local"),
    "ah_away": ("Hándicap", "Visita"),
}


def implied_prob(decimal_odds: float) -> float:
    if decimal_odds <= 1:
        raise ValueError("odds must be > 1")
    return 1.0 / decimal_odds


def devig_proportional(odds_map: dict[str, float]) -> dict[str, float]:
    raw = {k: implied_prob(v) for k, v in odds_map.items() if v and v > 1}
    total = sum(raw.values())
    if total <= 0:
        return {}
    return {k: p / total for k, p in raw.items()}


def kelly_fraction(prob: float, decimal_odds: float, fraction: float = 0.25) -> float:
    if decimal_odds <= 1 or not 0 < prob < 1:
        return 0.0
    b = decimal_odds - 1.0
    edge = prob * decimal_odds - 1.0
    if edge <= 0:
        return 0.0
    full = edge / b
    return max(0.0, fraction * full)


def stake_clp(
    *,
    bankroll: float,
    prob: float,
    decimal_odds: float,
    kelly_frac: float,
    max_stake_pct: float,
    min_stake: float,
    remaining_daily: float,
) -> int:
    f = kelly_fraction(prob, decimal_odds, kelly_frac)
    f = min(f, max_stake_pct)
    amount = math.floor(bankroll * f)
    amount = min(amount, math.floor(remaining_daily))
    if amount < min_stake:
        return 0
    return int(amount)


def extract_market_odds(match_odds: dict[str, Any]) -> list[dict[str, Any]]:
    """Flatten book odds into Chile-labelled markets."""
    out: list[dict[str, Any]] = []
    h2h = (match_odds or {}).get("h2h") or {}
    mapping = {"home": "1x2_home", "draw": "1x2_draw", "away": "1x2_away"}
    for key, mid in mapping.items():
        if key in h2h and _valid_odds(h2h[key]):
            market, selection = MARKET_LABELS[mid]
            out.append({"id": mid, "market": market, "selection": selection, "odds": float(h2h[key])})
    if {"home", "draw"} <= h2h.keys() or {"home", "away"} <= h2h.keys():
        for dc_id, keys in (("dc_1x", ("home", "draw")), ("dc_12", ("home", "away")), ("dc_x2", ("draw", "away"))):
            if all(k in h2h and _valid_odds(h2h[k]) for k in keys):
                p = sum(1 / float(h2h[k]) for k in keys)
                syn = round(1 / p, 3) if p > 0 else 0.0
                # Favoritos muy cortos pueden sintetizar DC <= 1; no son apostables.
                if _valid_odds(syn):
                    market, selection = MARKET_LABELS[dc_id]
                    out.append({"id": dc_id, "market": market, "selection": selection, "odds": syn})
    totals = (match_odds or {}).get("totals") or {}
    for label, mid in (("Over:2.5", "ou_over_2_5"), ("Under:2.5", "ou_under_2_5")):
        if label in totals and _valid_odds(totals[label]):
            market, selection = MARKET_LABELS[mid]
            out.append({"id": mid, "market": market, "selection": selection, "odds": float(totals[label])})
        else:
            # some books use 2.5 as float string
            for k, v in totals.items():
                if k.lower().startswith("over:") and str(k.split(":")[-1]) in {"2.5", "2.50"} and _valid_odds(v):
                    market, selection = MARKET_LABELS["ou_over_2_5"]
                    out.append({"id": "ou_over_2_5", "market": market, "selection": selection, "odds": float(v)})
                if k.lower().startswith("under:") and str(k.split(":")[-1]) in {"2.5", "2.50"} and _valid_odds(v):
                    market, selection = MARKET_LABELS["ou_under_2_5"]
                    out.append({"id": "ou_under_2_5", "market": market, "selection": selection, "odds": float(v)})
    btts = (match_odds or {}).get("btts") or {}
    for key, mid in (("yes", "btts_yes"), ("no", "btts_no")):
        if key in btts and _valid_odds(btts[key]):
            market, selection = MARKET_LABELS[mid]
            out.append({"id": mid, "market": market, "selection": selection, "odds": float(btts[key])})
    spreads = (match_odds or {}).get("spreads") or {}
    for k, v in spreads.items():
        side, _, point = k.partition(":")
        mid = "ah_home" if side == "home" else "ah_away" if side == "away" else None
        if not mid or not _valid_odds(v):
            continue
        market, selection = MARKET_LABELS[mid]
        out.append(
            {
                "id": f"{mid}_{point}",
                "market": market,
                "selection": f"{selection} {point}",
                "odds": float(v),
                "line": point,
            }
        )
    # de-dupe by id keeping first
    seen: set[str] = set()
    unique = []
    for row in out:
        if row["id"] in seen or not _valid_odds(row.get("odds")):
            continue
        seen.add(row["id"])
        unique.append(row)
    return unique


def _valid_odds(value: Any) -> bool:
    try:
        return float(value) > 1.0
    except (TypeError, ValueError):
        return False


def _resolve_prob(probs: dict[str, float], market_id: str) -> float | None:
    p = probs.get(market_id)
    if p is not None:
        return float(p)
    # allow prefix for asian handicap ids
    for k, v in probs.items():
        if market_id.startswith(k):
            return float(v)
    return None


def best_edge_candidate(
    forecast: dict[str, Any],
    match_odds: dict[str, Any],
) -> dict[str, Any] | None:
    """Best market by raw edge (model_prob - implied), even if below threshold."""
    probs: dict[str, float] = forecast.get("probs") or {}
    markets = extract_market_odds(match_odds)
    best: dict[str, Any] | None = None
    best_edge = float("-inf")
    for mkt in markets:
        p = _resolve_prob(probs, mkt["id"])
        if p is None or not _valid_odds(mkt.get("odds")):
            continue
        implied = implied_prob(mkt["odds"])
        edge = float(p) - implied
        if edge > best_edge or best is None:
            best_edge = edge
            best = {
                **mkt,
                "model_prob": round(float(p), 4),
                "implied_prob": round(implied, 4),
                "edge": round(edge, 4),
                "confidence": forecast.get("confidence"),
            }
    return best


def best_value_pick(
    forecast: dict[str, Any],
    match_odds: dict[str, Any],
    cfg: dict[str, Any],
    remaining_daily: float,
) -> dict[str, Any] | None:
    probs: dict[str, float] = forecast.get("probs") or {}
    markets = extract_market_odds(match_odds)
    best: dict[str, Any] | None = None
    best_edge = cfg["edge_threshold"]
    for mkt in markets:
        p = _resolve_prob(probs, mkt["id"])
        if p is None or not _valid_odds(mkt.get("odds")):
            continue
        implied = implied_prob(mkt["odds"])
        edge = float(p) - implied
        if edge < cfg["edge_threshold"]:
            continue
        stake = stake_clp(
            bankroll=cfg["bankroll_clp"],
            prob=float(p),
            decimal_odds=mkt["odds"],
            kelly_frac=cfg["kelly_fraction"],
            max_stake_pct=cfg["max_stake_pct"],
            min_stake=cfg["min_stake_clp"],
            remaining_daily=remaining_daily,
        )
        if stake <= 0:
            continue
        if edge > best_edge or (best is None):
            best_edge = edge
            best = {
                **mkt,
                "model_prob": round(float(p), 4),
                "implied_prob": round(implied, 4),
                "edge": round(edge, 4),
                "stake_clp": stake,
                "confidence": forecast.get("confidence"),
            }
    return best


def select_relaxed_picks(
    candidates: list[dict[str, Any]],
    cfg: dict[str, Any],
    remaining_daily: float,
    *,
    max_n: int = 2,
) -> list[dict[str, Any]]:
    """Top near-misses by edge when strict value picks are empty.

    Stake uses Kelly; if Kelly yields 0, falls back to min_stake_clp (capped by remaining).
    """
    ranked = sorted(candidates, key=lambda c: float(c.get("edge") or 0), reverse=True)
    out: list[dict[str, Any]] = []
    remaining = float(remaining_daily)
    min_stake = int(cfg["min_stake_clp"])
    for cand in ranked:
        if len(out) >= max_n or remaining < min_stake:
            break
        stake = stake_clp(
            bankroll=cfg["bankroll_clp"],
            prob=float(cand["model_prob"]),
            decimal_odds=float(cand["odds"]),
            kelly_frac=cfg["kelly_fraction"],
            max_stake_pct=cfg["max_stake_pct"],
            min_stake=min_stake,
            remaining_daily=remaining,
        )
        if stake <= 0:
            stake = min(min_stake, int(math.floor(remaining)))
        if stake < min_stake:
            continue
        remaining -= stake
        out.append(
            {
                **cand,
                "stake_clp": stake,
                "relaxed": True,
                "conservadora": True,
            }
        )
    return out


def guarantee_one_pick(
    near_misses: list[dict[str, Any]],
    cfg: dict[str, Any],
    remaining_daily: float,
) -> list[dict[str, Any]]:
    """Si no hay picks estrictos, fuerza al menos 1 near-miss (conservadora)."""
    return select_relaxed_picks(near_misses, cfg, remaining_daily, max_n=1)


def evaluate_kill_switch(cfg: dict[str, Any], ledger: dict[str, Any], yield_30d: float | None) -> tuple[bool, str]:
    if cfg.get("kill_switch"):
        return True, cfg.get("kill_switch_reason") or "Pausa manual."
    start = float(cfg.get("starting_bankroll_clp") or cfg["bankroll_clp"])
    current = float(cfg["bankroll_clp"])
    peak = float(ledger.get("peak_bankroll_clp") or start)
    peak = max(peak, current, start)
    if peak > 0 and (peak - current) / peak >= float(cfg["kill_drawdown_pct"]):
        return True, f"Drawdown desde máximo ≥ {cfg['kill_drawdown_pct']:.0%}."
    if yield_30d is not None and yield_30d <= float(cfg["kill_yield_30d"]):
        return True, f"Yield 30d ({yield_30d:.1%}) ≤ umbral {cfg['kill_yield_30d']:.0%}."
    return False, ""
