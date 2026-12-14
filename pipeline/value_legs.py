from __future__ import annotations

from typing import Any

from pipeline.staking import _resolve_prob, _valid_odds, extract_market_odds, implied_prob


def collect_value_legs(
    forecast: dict[str, Any],
    match_odds: dict[str, Any],
    cfg: dict[str, Any],
    meta: dict[str, Any],
    *,
    edge_scale: float = 0.85,
) -> list[dict[str, Any]]:
    """Todas las selecciones con edge >= umbral*scale (para armar combinadas)."""
    probs: dict[str, float] = forecast.get("probs") or {}
    markets = extract_market_odds(match_odds)
    floor = float(cfg["edge_threshold"]) * float(edge_scale)
    out: list[dict[str, Any]] = []
    for mkt in markets:
        p = _resolve_prob(probs, mkt["id"])
        if p is None or not _valid_odds(mkt.get("odds")):
            continue
        implied = implied_prob(mkt["odds"])
        edge = float(p) - implied
        if edge < floor:
            continue
        out.append(
            {
                **mkt,
                "model_prob": round(float(p), 4),
                "implied_prob": round(implied, 4),
                "edge": round(edge, 4),
                "confidence": forecast.get("confidence"),
                **meta,
            }
        )
    return out
