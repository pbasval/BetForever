from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from pipeline.io_util import read_json, write_json
from pipeline.paths import USAGE_SUMMARY
from pipeline.timeutil import chile_today


def load_usage() -> dict[str, Any]:
    data = read_json(USAGE_SUMMARY, default=None)
    if not data:
        return {"by_day": {}, "by_month": {}, "calls": []}
    return data


def record_call(
    *,
    model: str,
    node: str,
    prompt_tokens: int,
    output_tokens: int,
    usd: float,
    ok: bool,
    error: str | None = None,
) -> dict[str, Any]:
    data = load_usage()
    day = chile_today().isoformat()
    month = day[:7]
    entry = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "day": day,
        "model": model,
        "node": node,
        "prompt_tokens": prompt_tokens,
        "output_tokens": output_tokens,
        "usd": round(usd, 8),
        "ok": ok,
        "error": error,
    }
    data.setdefault("calls", []).append(entry)
    # keep last 400 calls in the hot file
    data["calls"] = data["calls"][-400:]
    by_day = data.setdefault("by_day", {})
    rec = by_day.setdefault(day, {"usd": 0.0, "prompt_tokens": 0, "output_tokens": 0, "calls": 0})
    rec["usd"] = round(rec["usd"] + usd, 8)
    rec["prompt_tokens"] += prompt_tokens
    rec["output_tokens"] += output_tokens
    rec["calls"] += 1
    by_month = data.setdefault("by_month", {})
    mrec = by_month.setdefault(month, {"usd": 0.0, "prompt_tokens": 0, "output_tokens": 0, "calls": 0})
    mrec["usd"] = round(mrec["usd"] + usd, 8)
    mrec["prompt_tokens"] += prompt_tokens
    mrec["output_tokens"] += output_tokens
    mrec["calls"] += 1
    write_json(USAGE_SUMMARY, data)
    return data


def spent_today_usd() -> float:
    data = load_usage()
    day = chile_today().isoformat()
    return float((data.get("by_day") or {}).get(day, {}).get("usd") or 0.0)
