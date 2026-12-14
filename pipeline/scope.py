from __future__ import annotations

from typing import Any

# Catálogo de ligas seleccionables en la UI (id estable + hints para match de nombre).
SCOPE_LEAGUES: list[dict[str, Any]] = [
    {"id": "premier_league", "label": "Premier League", "hints": ["premier league"]},
    {"id": "la_liga", "label": "La Liga", "hints": ["la liga", "laliga"]},
    {"id": "serie_a", "label": "Serie A", "hints": ["serie a"]},
    {"id": "bundesliga", "label": "Bundesliga", "hints": ["bundesliga"]},
    {"id": "ligue_1", "label": "Ligue 1", "hints": ["ligue 1"]},
    {"id": "champions", "label": "Champions League", "hints": ["champions league", "uefa champions"]},
    {"id": "europa", "label": "Europa League", "hints": ["europa league"]},
    {"id": "libertadores", "label": "Libertadores", "hints": ["libertadores"]},
    {"id": "sudamericana", "label": "Sudamericana", "hints": ["sudamericana"]},
    {"id": "brasil", "label": "Brasil", "hints": ["brasileir", "brazil"]},
    {"id": "argentina", "label": "Argentina", "hints": ["liga profesional", "argentina"]},
    {"id": "chile", "label": "Chile", "hints": ["primera división", "primera division", "chile"]},
    {"id": "mls", "label": "MLS", "hints": ["major league soccer", "mls"]},
    {"id": "liga_mx", "label": "Liga MX", "hints": ["liga mx", "liga bbva mx"]},
    {"id": "championship", "label": "Championship", "hints": ["championship"]},
    {"id": "eredivisie", "label": "Eredivisie", "hints": ["eredivisie"]},
    {"id": "portugal", "label": "Primeira Liga", "hints": ["primeira liga"]},
]


def scope_league_ids() -> list[str]:
    return [str(x["id"]) for x in SCOPE_LEAGUES]


def resolve_league_hints(scope_ids: list[str] | None) -> list[str] | None:
    """Convierte ids de UI a hints de nombre. None/[] = sin filtro extra (todas las curadas)."""
    if not scope_ids:
        return None
    wanted = {str(x).strip().lower() for x in scope_ids if str(x).strip()}
    if not wanted:
        return None
    hints: list[str] = []
    for row in SCOPE_LEAGUES:
        if str(row["id"]).lower() in wanted:
            hints.extend(str(h).lower() for h in (row.get("hints") or []))
    return hints or None


def league_matches_hints(league_name: str | None, hints: list[str] | None) -> bool:
    """True si la liga coincide con algún hint. Sin hints → True."""
    if not hints:
        return True
    low = f"{league_name or ''}".lower()
    if not low:
        return False
    return any(h in low for h in hints)


def filter_matches_by_scope(matches: list[dict[str, Any]], hints: list[str] | None) -> list[dict[str, Any]]:
    if not hints:
        return list(matches)
    return [m for m in matches if league_matches_hints(m.get("league") or m.get("sport_title"), hints)]
