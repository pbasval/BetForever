from __future__ import annotations

from typing import Any


def copy_text(pick: dict[str, Any]) -> str:
    home = pick.get("home") or "Local"
    away = pick.get("away") or "Visita"
    market = pick.get("market")
    selection = pick.get("selection")
    odds = pick.get("odds")
    stake = pick.get("stake_clp")
    return f"{home} vs {away} | {market} · {selection} | Cuota {odds} | ${stake}"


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
) -> dict[str, Any]:
    for pick in picks:
        pick["copy_text"] = copy_text(pick)
        pick.setdefault("status", "propuesta")
    return {
        "date": day,
        "status": status,
        "incomplete": incomplete,
        "kill_switch": kill_switch,
        "kill_switch_reason": kill_reason,
        "warnings": warnings,
        "usage_usd": round(usage_usd, 6),
        "picks": picks,
        "note": "Cupón de referencia para casas chilenas (Betano, Superbet, Coolbet, Latamwin, etc.). Coloca la apuesta a mano y marca 'colocada' en el admin.",
    }
