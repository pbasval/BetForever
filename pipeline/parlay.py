from __future__ import annotations

import itertools
import math
from typing import Any

from pipeline.staking import implied_prob, stake_clp

# Pares mismos-partido permitidos (familia A, familia B) con factor de correlación < 1.
# joint_prob ≈ p1 * p2 * corr (corr baja si los mercados se refuerzan).
SAME_MATCH_PAIRS: tuple[tuple[str, str, float], ...] = (
    ("ou_under_2_5", "btts_no", 0.82),
    ("ou_over_2_5", "btts_yes", 0.82),
    ("ou_under_2_5", "dc_1x", 0.9),
    ("ou_under_2_5", "dc_x2", 0.9),
    ("ou_over_2_5", "dc_12", 0.9),
    ("1x2_home", "ou_under_2_5", 0.88),
    ("1x2_away", "ou_under_2_5", 0.88),
    ("1x2_home", "btts_no", 0.85),
    ("1x2_away", "btts_no", 0.85),
    ("1x2_draw", "ou_under_2_5", 0.88),
    ("dc_1x", "btts_no", 0.88),
    ("dc_x2", "btts_no", 0.88),
)

# Familias incompatibles en el mismo partido (nested / mutuamente excluyentes).
_MUTEX_GROUPS = (
    {"1x2_home", "1x2_draw", "1x2_away", "dc_1x", "dc_12", "dc_x2"},
    {"ou_over_2_5", "ou_under_2_5"},
    {"btts_yes", "btts_no"},
)


def _base_id(mid: str | None) -> str:
    s = str(mid or "")
    if s.startswith("ah_home"):
        return "ah_home"
    if s.startswith("ah_away"):
        return "ah_away"
    return s


def _corr_for_pair(a: str, b: str) -> float | None:
    ba, bb = _base_id(a), _base_id(b)
    for x, y, corr in SAME_MATCH_PAIRS:
        if (ba == x and bb == y) or (ba == y and bb == x):
            return corr
    return None


def _mutex(a: str, b: str) -> bool:
    ba, bb = _base_id(a), _base_id(b)
    if ba == bb:
        return True
    for group in _MUTEX_GROUPS:
        if ba in group and bb in group:
            return True
    return False


def build_parlay_picks(
    leg_pool: list[dict[str, Any]],
    cfg: dict[str, Any],
    remaining_daily: float,
    *,
    max_same_match: int = 2,
    max_multi: int = 2,
) -> list[dict[str, Any]]:
    """Arma combinadas same-match y multi-partido priorizando edge/confianza."""
    min_conf = float(cfg.get("parlay_min_confidence") or 0.45)
    edge_floor = float(cfg["edge_threshold"])
    max_legs = max(2, int(cfg.get("parlay_max_legs") or 3))
    remaining = float(remaining_daily)
    out: list[dict[str, Any]] = []

    eligible = [
        leg
        for leg in leg_pool
        if float(leg.get("edge") or 0) >= edge_floor * 0.85
        and float(leg.get("confidence") or 0) >= min_conf
        and float(leg.get("odds") or 0) > 1
        and float(leg.get("model_prob") or 0) > 0
    ]
    if len(eligible) < 2:
        return []

    same = _best_same_match(eligible, cfg, remaining, max_n=max_same_match, edge_floor=edge_floor)
    for p in same:
        remaining -= float(p["stake_clp"])
        out.append(p)

    multi = _best_multi_match(
        eligible,
        cfg,
        remaining,
        max_n=max_multi,
        max_legs=max_legs,
        edge_floor=edge_floor,
    )
    used_sets = {frozenset(leg.get("match_id") for leg in p["legs"]) for p in out}
    for p in multi:
        key = frozenset(leg.get("match_id") for leg in p["legs"])
        if key in used_sets:
            continue
        if remaining < float(cfg["min_stake_clp"]):
            break
        remaining -= float(p["stake_clp"])
        out.append(p)
        used_sets.add(key)

    return out


def _best_same_match(
    legs: list[dict[str, Any]],
    cfg: dict[str, Any],
    remaining: float,
    *,
    max_n: int,
    edge_floor: float,
) -> list[dict[str, Any]]:
    by_match: dict[Any, list[dict[str, Any]]] = {}
    for leg in legs:
        mid = leg.get("match_id")
        if mid is None:
            continue
        by_match.setdefault(mid, []).append(leg)

    candidates: list[dict[str, Any]] = []
    for _mid, group in by_match.items():
        if len(group) < 2:
            continue
        for a, b in itertools.combinations(group, 2):
            if _mutex(a.get("id"), b.get("id")):
                continue
            corr = _corr_for_pair(a.get("id"), b.get("id"))
            if corr is None:
                continue
            built = _combine_legs([a, b], cfg, remaining, corr=corr, kind="same_match")
            if built and float(built["edge"]) >= edge_floor:
                candidates.append(built)

    candidates.sort(key=lambda p: (float(p.get("edge") or 0), float(p.get("confidence") or 0)), reverse=True)
    return _take_staked(candidates, cfg, remaining, max_n)


def _best_multi_match(
    legs: list[dict[str, Any]],
    cfg: dict[str, Any],
    remaining: float,
    *,
    max_n: int,
    max_legs: int,
    edge_floor: float,
) -> list[dict[str, Any]]:
    # Una mejor leg por partido (mayor edge * confidence).
    best_by_match: dict[Any, dict[str, Any]] = {}
    for leg in legs:
        mid = leg.get("match_id")
        if mid is None:
            continue
        score = float(leg.get("edge") or 0) * (0.5 + float(leg.get("confidence") or 0))
        prev = best_by_match.get(mid)
        prev_score = (
            float(prev.get("edge") or 0) * (0.5 + float(prev.get("confidence") or 0)) if prev else float("-inf")
        )
        if score > prev_score:
            best_by_match[mid] = leg

    pool = list(best_by_match.values())
    if len(pool) < 2:
        return []

    candidates: list[dict[str, Any]] = []
    for n in range(2, min(max_legs, len(pool)) + 1):
        for combo in itertools.combinations(sorted(pool, key=lambda x: float(x.get("edge") or 0), reverse=True)[:8], n):
            # Preferir ligas distintas: penalizar si todas iguales.
            leagues = {str(x.get("league") or "") for x in combo}
            corr = 0.92 if len(leagues) >= n else 0.85
            built = _combine_legs(list(combo), cfg, remaining, corr=corr, kind="multi_match")
            if built and float(built["edge"]) >= edge_floor:
                # Bonus suave por diversificación de ligas
                built["edge"] = round(float(built["edge"]) + 0.002 * max(0, len(leagues) - 1), 4)
                candidates.append(built)

    candidates.sort(key=lambda p: (float(p.get("edge") or 0), float(p.get("confidence") or 0)), reverse=True)
    return _take_staked(candidates, cfg, remaining, max_n)


def _combine_legs(
    legs: list[dict[str, Any]],
    cfg: dict[str, Any],
    remaining: float,
    *,
    corr: float,
    kind: str,
) -> dict[str, Any] | None:
    if len(legs) < 2:
        return None
    joint_p = 1.0
    combined_odds = 1.0
    confs: list[float] = []
    for leg in legs:
        joint_p *= float(leg["model_prob"])
        combined_odds *= float(leg["odds"])
        confs.append(float(leg.get("confidence") or 0))
    joint_p *= float(corr)
    joint_p = min(0.95, max(0.02, joint_p))
    if combined_odds <= 1:
        return None
    implied = implied_prob(combined_odds)
    edge = joint_p - implied
    if edge <= 0:
        return None
    stake = stake_clp(
        bankroll=cfg["bankroll_clp"],
        # Kelly más conservador en parlays: mitad de la fracción habitual.
        prob=joint_p,
        decimal_odds=combined_odds,
        kelly_frac=float(cfg["kelly_fraction"]) * 0.5,
        max_stake_pct=float(cfg["max_stake_pct"]) * 0.75,
        min_stake=cfg["min_stake_clp"],
        remaining_daily=remaining,
    )
    # Edge válido pero Kelly fraccional < mínimo: apostar el piso (sigue acotado por remaining).
    if stake <= 0 and edge > 0 and remaining >= float(cfg["min_stake_clp"]):
        stake = min(int(cfg["min_stake_clp"]), int(math.floor(remaining)))
    if stake <= 0:
        return None

    homes = " + ".join(f"{l.get('home')} vs {l.get('away')}" for l in legs)
    markets = " + ".join(f"{l.get('market')}: {l.get('selection')}" for l in legs)
    min_conf = min(confs) if confs else 0.0
    return {
        "id": f"parlay_{kind}_{len(legs)}",
        "type": "parlay",
        "parlay_kind": kind,
        "market": "Combinada",
        "selection": markets,
        "odds": round(combined_odds, 3),
        "model_prob": round(joint_p, 4),
        "implied_prob": round(implied, 4),
        "edge": round(edge, 4),
        "stake_clp": stake,
        "confidence": round(min_conf, 4),
        "home": legs[0].get("home") if kind == "same_match" else "Combinada",
        "away": legs[0].get("away") if kind == "same_match" else f"{len(legs)} legs",
        "league": legs[0].get("league") if kind == "same_match" else "Varias ligas",
        "kickoff_chile": legs[0].get("kickoff_chile"),
        "match_id": legs[0].get("match_id") if kind == "same_match" else None,
        "bsd_event_id": legs[0].get("bsd_event_id") if kind == "same_match" else None,
        "legs": [
            {
                "id": l.get("id"),
                "market": l.get("market"),
                "selection": l.get("selection"),
                "odds": l.get("odds"),
                "model_prob": l.get("model_prob"),
                "edge": l.get("edge"),
                "confidence": l.get("confidence"),
                "home": l.get("home"),
                "away": l.get("away"),
                "league": l.get("league"),
                "match_id": l.get("match_id"),
                "bsd_event_id": l.get("bsd_event_id"),
                "kickoff_chile": l.get("kickoff_chile"),
                "line": l.get("line"),
            }
            for l in legs
        ],
        "rationale": (
            f"Combinada {kind.replace('_', ' ')} ({len(legs)} legs). "
            f"Edge conjunto {edge:.1%} con corr={corr:.2f}. {homes}."
        )[:240],
        "status": "propuesta",
        "corr_factor": corr,
    }


def _take_staked(
    candidates: list[dict[str, Any]],
    cfg: dict[str, Any],
    remaining: float,
    max_n: int,
) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    left = float(remaining)
    min_stake = int(cfg["min_stake_clp"])
    seen_keys: set[frozenset] = set()
    for cand in candidates:
        if len(out) >= max_n or left < min_stake:
            break
        key = frozenset(
            (leg.get("match_id"), leg.get("id")) for leg in (cand.get("legs") or [])
        )
        if key in seen_keys:
            continue
        # Recalcular stake con remaining actual
        rebuilt = _combine_legs(
            cand["legs"],
            cfg,
            left,
            corr=float(cand.get("corr_factor") or 0.9),
            kind=str(cand.get("parlay_kind") or "multi_match"),
        )
        if not rebuilt:
            continue
        left -= float(rebuilt["stake_clp"])
        out.append(rebuilt)
        seen_keys.add(key)
    return out
