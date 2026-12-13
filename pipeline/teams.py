"""Estadísticas rodantes por equipo. Se actualizan solo con resultados ya conocidos (post-partido)."""

from __future__ import annotations

from typing import Any

from pipeline.io_util import read_json, write_json
from pipeline.names import normalize, similar
from pipeline.paths import TEAMS
from pipeline.timeutil import chile_now

DEFAULT_TEAM: dict[str, Any] = {
    "name": "",
    "matches": 0,
    "wins": 0,
    "draws": 0,
    "losses": 0,
    "gf": 0,
    "ga": 0,
    "btts": 0,
    "over25": 0,
    "form": [],  # últimos resultados: W/D/L (más reciente al final)
    "updated_at": None,
}


def empty_store() -> dict[str, Any]:
    return {"updated_at": None, "teams": {}, "applied_ids": []}


def load_teams() -> dict[str, Any]:
    data = read_json(TEAMS, default=None)
    if not isinstance(data, dict):
        return empty_store()
    data.setdefault("teams", {})
    data.setdefault("applied_ids", [])
    return data


def save_teams(store: dict[str, Any]) -> None:
    store["updated_at"] = chile_now().isoformat()
    # Evitar crecimiento infinito del índice de partidos ya aplicados
    ids = list(store.get("applied_ids") or [])
    store["applied_ids"] = ids[-2000:]
    write_json(TEAMS, store)


def team_key(name: str) -> str:
    return normalize(name) or "unknown"


def ensure_team(store: dict[str, Any], name: str) -> dict[str, Any]:
    teams = store.setdefault("teams", {})
    key = team_key(name)
    if key not in teams:
        # intentar alias por similaridad
        for existing_key, row in teams.items():
            if similar(name, row.get("name") or existing_key):
                return row
        teams[key] = {**DEFAULT_TEAM, "name": name}
    row = teams[key]
    if not row.get("name"):
        row["name"] = name
    return row


def get_team_snapshot(store: dict[str, Any], name: str) -> dict[str, Any] | None:
    """Snapshot seguro para prompts (sin goles del partido actual)."""
    if not name:
        return None
    teams = store.get("teams") or {}
    key = team_key(name)
    row = teams.get(key)
    if not row:
        for existing_key, cand in teams.items():
            if similar(name, cand.get("name") or existing_key):
                row = cand
                break
    if not row or int(row.get("matches") or 0) <= 0:
        return {"name": name, "matches": 0, "note": "sin historial local"}
    m = max(1, int(row["matches"]))
    return {
        "name": row.get("name") or name,
        "matches": m,
        "ppg": round((3 * int(row.get("wins") or 0) + int(row.get("draws") or 0)) / m, 3),
        "gf_avg": round(int(row.get("gf") or 0) / m, 3),
        "ga_avg": round(int(row.get("ga") or 0) / m, 3),
        "btts_rate": round(int(row.get("btts") or 0) / m, 3),
        "over25_rate": round(int(row.get("over25") or 0) / m, 3),
        "form": list(row.get("form") or [])[-5:],
    }


def match_fingerprint(match: dict[str, Any]) -> str:
    mid = match.get("id")
    if mid:
        return str(mid)
    return "|".join(
        [
            normalize(str(match.get("home") or "")),
            normalize(str(match.get("away") or "")),
            str(match.get("kickoff") or "")[:16],
            str(match.get("home_goals")),
            str(match.get("away_goals")),
        ]
    )


def apply_finished_match(store: dict[str, Any], match: dict[str, Any]) -> bool:
    """Actualiza propiedades de ambos equipos con un resultado FT. Idempotente por fingerprint."""
    home = match.get("home")
    away = match.get("away")
    hg = match.get("home_goals")
    ag = match.get("away_goals")
    if home is None or away is None or hg is None or ag is None:
        return False
    try:
        hg_i, ag_i = int(hg), int(ag)
    except (TypeError, ValueError):
        return False

    fp = match_fingerprint(match)
    applied = store.setdefault("applied_ids", [])
    if fp in applied:
        return False

    home_row = ensure_team(store, str(home))
    away_row = ensure_team(store, str(away))
    _update_side(home_row, gf=hg_i, ga=ag_i, is_home=True)
    _update_side(away_row, gf=ag_i, ga=hg_i, is_home=False)
    applied.append(fp)
    return True


def _update_side(row: dict[str, Any], *, gf: int, ga: int, is_home: bool) -> None:
    del is_home  # reserved for future home/away splits
    row["matches"] = int(row.get("matches") or 0) + 1
    row["gf"] = int(row.get("gf") or 0) + gf
    row["ga"] = int(row.get("ga") or 0) + ga
    if gf > ga:
        row["wins"] = int(row.get("wins") or 0) + 1
        letter = "W"
    elif gf == ga:
        row["draws"] = int(row.get("draws") or 0) + 1
        letter = "D"
    else:
        row["losses"] = int(row.get("losses") or 0) + 1
        letter = "L"
    if gf > 0 and ga > 0:
        row["btts"] = int(row.get("btts") or 0) + 1
    if gf + ga > 2:
        row["over25"] = int(row.get("over25") or 0) + 1
    form = list(row.get("form") or [])
    form.append(letter)
    row["form"] = form[-10:]
    row["updated_at"] = chile_now().isoformat()


def seed_from_results(results: list[dict[str, Any]], store: dict[str, Any] | None = None) -> dict[str, Any]:
    """Base estadística sin LLM: aplica resultados FT en orden."""
    store = store or empty_store()
    for match in results:
        apply_finished_match(store, match)
    return store


def match_team_context(store: dict[str, Any], match: dict[str, Any]) -> dict[str, Any]:
    return {
        "home_team": get_team_snapshot(store, str(match.get("home") or "")),
        "away_team": get_team_snapshot(store, str(match.get("away") or "")),
    }
