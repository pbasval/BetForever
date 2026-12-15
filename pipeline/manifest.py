from __future__ import annotations

from pipeline.io_util import read_json, write_json
from pipeline.paths import COUPONS, DATA, LIVE_BOARD, MATCHES, USAGE_DIR
from pipeline.timeutil import chile_now


def refresh_manifest() -> None:
    coupons = sorted(
        p.stem
        for p in COUPONS.glob("*.json")
        if len(p.stem) == 10 and p.stem[4] == "-" and p.stem[7] == "-"
    )
    matches = sorted(p.stem for p in MATCHES.glob("*.json"))
    live_board = read_json(LIVE_BOARD, default=None) if LIVE_BOARD.exists() else None
    write_json(
        DATA / "manifest.json",
        {
            "updated_at": chile_now().isoformat(),
            "coupons": coupons,
            "matches": matches,
            "live_sample": (COUPONS / "live_sample.json").exists(),
            "live_board": bool(live_board),
            "live_board_updated_at": (live_board or {}).get("updated_at") if isinstance(live_board, dict) else None,
            "usage": (USAGE_DIR / "summary.json").exists(),
        },
    )
