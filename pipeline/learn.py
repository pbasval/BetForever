from __future__ import annotations

from typing import Any

from pipeline.config import load_config
from pipeline.gemini_orch.client import has_api_key
from pipeline.gemini_orch.nodes import weekly_playbook
from pipeline.io_util import read_json, write_json
from pipeline.manifest import refresh_manifest
from pipeline.paths import CALIBRATION, PLAYBOOK
from pipeline.rag.store import compact
from pipeline.timeutil import chile_now


def run_learn() -> dict[str, Any]:
    cfg = load_config()
    cal = read_json(CALIBRATION, default={}) or {}
    playbook = read_json(PLAYBOOK, default={"rules": [], "biases": [], "lessons": []}) or {}
    compact_stats = compact()
    refresh_manifest()
    if has_api_key():
        result = weekly_playbook(cal, list(playbook.get("lessons") or []))
        if result.get("ok") and isinstance(result.get("data"), dict):
            data = result["data"]
            if isinstance(data.get("rules"), list) and data["rules"]:
                playbook["rules"] = [str(r) for r in data["rules"][:8]]
            if isinstance(data.get("biases"), list):
                playbook["biases"] = data["biases"][:12]
            playbook["updated_at"] = chile_now().isoformat()
            write_json(PLAYBOOK, playbook)
            return {"ok": True, "compact": compact_stats, "playbook_updated": True, "budget": cfg["daily_budget_usd"]}
        return {
            "ok": False,
            "error": result.get("error"),
            "compact": compact_stats,
            "playbook_updated": False,
        }
    write_json(PLAYBOOK, playbook)
    return {"ok": True, "compact": compact_stats, "playbook_updated": False, "reason": "sin GEMINI_API_KEY"}
