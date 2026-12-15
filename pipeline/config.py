from __future__ import annotations

from copy import deepcopy
from typing import Any

from pipeline.io_util import read_json, write_json
from pipeline.paths import CONFIG_PATH

DEFAULTS: dict[str, Any] = {
    "bankroll_clp": 5000,
    "kelly_fraction": 0.25,
    "max_stake_pct": 0.03,
    "max_daily_exposure_pct": 0.08,
    "edge_threshold": 0.015,
    "min_stake_clp": 50,
    "kill_switch": False,
    "kill_switch_reason": "",
    "kill_drawdown_pct": 0.25,
    "kill_yield_30d": -0.1,
    "timezone": "America/Santiago",
    "max_candidates": 12,
    "daily_budget_usd": 0.4,
    "starting_bankroll_clp": 5000,
    # Ligas elegidas en la web (ids de pipeline.scope.SCOPE_LEAGUES). Vacío = todas las curadas.
    "scope_leagues": [],
    # Umbral mínimo de confidence del forecast para legs de combinada.
    "parlay_min_confidence": 0.45,
    "parlay_max_legs": 3,
    # Si true, analyze marca picks como colocados (tracking bankroll sin PAT en la web).
    "auto_mark_placed": True,
}


def load_config() -> dict[str, Any]:
    raw = read_json(CONFIG_PATH, default={}) or {}
    cfg = deepcopy(DEFAULTS)
    cfg.update(raw)
    return cfg


def save_config(cfg: dict[str, Any]) -> None:
    write_json(CONFIG_PATH, cfg)
