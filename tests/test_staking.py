from pipeline.coupon import copy_text
from pipeline.staking import (
    best_value_pick,
    evaluate_kill_switch,
    implied_prob,
    kelly_fraction,
    stake_clp,
)


def test_implied_prob():
    assert abs(implied_prob(2.0) - 0.5) < 1e-9


def test_quarter_kelly_positive_edge():
    # p=0.55, odds=2.0 → full kelly 0.10 → quarter 0.025
    f = kelly_fraction(0.55, 2.0, 0.25)
    assert abs(f - 0.025) < 1e-9


def test_kelly_no_edge():
    assert kelly_fraction(0.40, 2.0, 0.25) == 0.0


def test_stake_respects_min_and_daily_cap():
    cfg_bankroll = 5000
    amount = stake_clp(
        bankroll=cfg_bankroll,
        prob=0.55,
        decimal_odds=2.0,
        kelly_frac=0.25,
        max_stake_pct=0.03,
        min_stake=100,
        remaining_daily=400,
    )
    assert amount == 125  # 5000 * 0.025
    tiny = stake_clp(
        bankroll=5000,
        prob=0.51,
        decimal_odds=2.0,
        kelly_frac=0.25,
        max_stake_pct=0.03,
        min_stake=100,
        remaining_daily=400,
    )
    assert tiny == 0  # 5000 * 0.25 * 0.02 = 50 < 100


def test_best_value_pick_skips_without_edge():
    cfg = {
        "bankroll_clp": 5000,
        "kelly_fraction": 0.25,
        "max_stake_pct": 0.03,
        "min_stake_clp": 100,
        "edge_threshold": 0.04,
    }
    forecast = {"probs": {"1x2_home": 0.50}, "confidence": 0.5}
    odds = {"h2h": {"home": 2.0, "draw": 3.4, "away": 3.8}}
    assert best_value_pick(forecast, odds, cfg, 400) is None


def test_best_value_pick_takes_edge():
    cfg = {
        "bankroll_clp": 5000,
        "kelly_fraction": 0.25,
        "max_stake_pct": 0.03,
        "min_stake_clp": 100,
        "edge_threshold": 0.04,
    }
    forecast = {"probs": {"1x2_home": 0.58}, "confidence": 0.6}
    odds = {"h2h": {"home": 2.0, "draw": 3.4, "away": 3.8}}
    pick = best_value_pick(forecast, odds, cfg, 400)
    assert pick is not None
    assert pick["market"] == "1X2"
    assert pick["selection"] == "Local"
    assert pick["stake_clp"] >= 100
    assert pick["edge"] > 0.04


def test_kill_switch_drawdown():
    cfg = {
        "kill_switch": False,
        "kill_drawdown_pct": 0.25,
        "kill_yield_30d": -0.1,
        "bankroll_clp": 3700,
        "starting_bankroll_clp": 5000,
    }
    killed, reason = evaluate_kill_switch(cfg, {"peak_bankroll_clp": 5000}, 0.0)
    assert killed
    assert "Drawdown" in reason


def test_copy_text_chile_format():
    text = copy_text(
        {
            "home": "Colo Colo",
            "away": "U. de Chile",
            "market": "Más/Menos 2.5",
            "selection": "Más 2.5",
            "odds": 1.85,
            "stake_clp": 120,
        }
    )
    assert text == "Colo Colo vs U. de Chile | Más/Menos 2.5 · Más 2.5 | Cuota 1.85 | $120"
