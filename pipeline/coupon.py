from __future__ import annotations

from typing import Any


def copy_text(pick: dict[str, Any]) -> str:
    odds = pick.get("odds")
    stake = pick.get("stake_clp")
    if pick.get("type") == "parlay" or pick.get("legs"):
        legs = pick.get("legs") or []
        parts = []
        for leg in legs:
            home = leg.get("home") or "?"
            away = leg.get("away") or "?"
            label = f"{leg.get('market') or ''}: {leg.get('selection') or ''}".strip(": ")
            parts.append(f"{home} vs {away} — {label} @ {leg.get('odds')}")
        joined = " || ".join(parts) if parts else (pick.get("selection") or "Combinada")
        kind = "mismo partido" if pick.get("parlay_kind") == "same_match" else "multi"
        return f"COMBINADA ({kind}) | {joined} | Cuota total {odds} | Apostar ${stake}"
    home = pick.get("home") or "Local"
    away = pick.get("away") or "Visita"
    market = pick.get("market") or ""
    selection = pick.get("selection") or ""
    label = f"{market}: {selection}" if market and selection else (market or selection)
    return f"{home} vs {away} | {label} | Cuota {odds} | Apostar ${stake}"


def build_coupon(
    *,
    day: str,
    status: str,
    warnings: list[str],
    picks: list[dict[str, Any]],
    incomplete: bool,
    kill_switch: bool,
    kill_reason: str = "",
    usage_usd: float = 0.0,
    scope_leagues: list[str] | None = None,
    live: bool = False,
) -> dict[str, Any]:
    for pick in picks:
        pick["copy_text"] = copy_text(pick)
        pick.setdefault("status", "propuesta")
        pick.setdefault("type", "parlay" if pick.get("legs") else "single")
    return {
        "date": day,
        "status": status,
        "incomplete": incomplete,
        "kill_switch": kill_switch,
        "kill_switch_reason": kill_reason,
        "warnings": warnings,
        "usage_usd": round(usage_usd, 6),
        "picks": picks,
        "scope_leagues": list(scope_leagues or []),
        "live": bool(live),
        "note": (
            "Cupón de referencia para casas chilenas (Betano, Superbet, Coolbet, Latamwin, etc.). "
            "Coloca la apuesta a mano y márcala como apostada aquí cuando la hayas puesto. "
            "Incluye simples y combinadas cuando el edge/confianza lo justifican."
        ),
    }
