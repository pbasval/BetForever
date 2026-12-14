from __future__ import annotations

from pipeline.io_util import write_json
from pipeline.paths import COUPONS, DATA, MATCHES, USAGE_DIR
from pipeline.timeutil import chile_now


def refresh_manifest() -> None:
    coupons = sorted(
        p.stem
        for p in COUPONS.glob("*.json")
        if len(p.stem) == 10 and p.stem[4] == "-" and p.stem[7] == "-"
    )
    matches = sorted(p.stem for p in MATCHES.glob("*.json"))
    write_json(
        DATA / "manifest.json",
        {
            "updated_at": chile_now().isoformat(),
            "coupons": coupons,
            "matches": matches,
            "live_sample": (COUPONS / "live_sample.json").exists(),
            "usage": (USAGE_DIR / "summary.json").exists(),
        },
    )
