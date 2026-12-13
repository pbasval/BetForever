from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _run_cashout_case(js_body: str) -> None:
    if not shutil.which("node"):
        pytest.skip("node no disponible")
    # Import relativo desde la raíz del repo (Windows-safe).
    script = f"""
import {{ adviseCashout }} from "./app/src/cashout.js";
{js_body}
"""
    proc = subprocess.run(
        ["node", "--input-type=module", "-e", script],
        capture_output=True,
        text=True,
        cwd=ROOT,
    )
    if proc.returncode != 0:
        raise AssertionError(proc.stderr or proc.stdout or f"exit {proc.returncode}")


def test_under_hold_late_nil_nil():
    _run_cashout_case(
        """
const r = adviseCashout({
  pickId: "ou_under_2_5",
  market: "Over/Under",
  selection: "Under 2.5",
  entryOdds: 1.9,
  stakeClp: 100,
  homeScore: 0,
  awayScore: 0,
  minute: 75,
  status: "live",
  stats: {},
  liveOdds: null,
});
if (r.signal !== "mantener") throw new Error("expected mantener, got " + r.signal);
"""
    )


def test_under_lost_three_goals():
    _run_cashout_case(
        """
const r = adviseCashout({
  pickId: "ou_under_2_5",
  entryOdds: 1.9,
  stakeClp: 100,
  homeScore: 2,
  awayScore: 1,
  minute: 50,
  status: "live",
  stats: {},
  liveOdds: null,
});
if (r.signal !== "cashout") throw new Error("expected cashout, got " + r.signal);
"""
    )


def test_live_odds_cashout_estimate():
    _run_cashout_case(
        """
const r = adviseCashout({
  pickId: "1x2_home",
  market: "1X2",
  selection: "Local",
  entryOdds: 2.5,
  stakeClp: 100,
  homeScore: 0,
  awayScore: 1,
  minute: 70,
  status: "live",
  stats: {},
  liveOdds: 1.2,
});
if (r.estimatedCashoutClp == null) throw new Error("missing cashout estimate");
if (r.estimatedCashoutClp !== 208) throw new Error("bad estimate " + r.estimatedCashoutClp);
"""
    )
