from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from pipeline.io_util import read_json, write_json
from pipeline.paths import BETS


def load_bets() -> dict[str, Any]:
    raw = read_json(BETS, default={"entries": []}) or {}
    if not isinstance(raw.get("entries"), list):
        raw["entries"] = []
    return raw


def save_bets(store: dict[str, Any]) -> None:
    payload = {**store, "updated_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")}
    write_json(BETS, payload)


def bet_entry_id(coupon_date: str, pick: dict[str, Any]) -> str:
    return f"{coupon_date}-{pick.get('match_id') or pick.get('id')}-{pick.get('id')}"


def bet_entry_from_pick(coupon_date: str, pick: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": bet_entry_id(coupon_date, pick),
        "date": coupon_date,
        "recorded_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "home": pick.get("home"),
        "away": pick.get("away"),
        "league": pick.get("league"),
        "kickoff_chile": pick.get("kickoff_chile"),
        "match_id": pick.get("match_id"),
        "bsd_event_id": pick.get("bsd_event_id") or None,
        "market": pick.get("market"),
        "selection": pick.get("selection"),
        "pick_id": pick.get("id"),
        "odds": pick.get("odds"),
        "stake_clp": pick.get("stake_clp"),
        "status": "colocada",
        "outcome": None,
        "type": pick.get("type") or "single",
    }


def apply_auto_mark_placed(coupon: dict[str, Any], cfg: dict[str, Any] | None = None) -> dict[str, Any]:
    """Marca picks del cupón como colocados y los registra en bets.json si auto_mark_placed."""
    if cfg is not None and not cfg.get("auto_mark_placed", True):
        return coupon
    picks = coupon.get("picks") or []
    if not picks:
        return coupon
    day = str(coupon.get("date") or "")
    store = load_bets()
    existing = {e.get("id") for e in store.get("entries") or [] if isinstance(e, dict)}
    changed = False
    for pick in picks:
        if pick.get("status") in {"omitida", "ganada", "perdida", "nula", "no_colocada"}:
            continue
        if pick.get("status") != "colocada" or not pick.get("placed"):
            pick["status"] = "colocada"
            pick["placed"] = True
            changed = True
        entry = bet_entry_from_pick(day, pick)
        if entry["id"] not in existing:
            store.setdefault("entries", []).insert(0, entry)
            existing.add(entry["id"])
            changed = True
    if changed:
        store["entries"] = (store.get("entries") or [])[:500]
        save_bets(store)
    return coupon
