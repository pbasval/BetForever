from pipeline.coupon import copy_text
from pipeline.staking import (
    best_edge_candidate,
    best_value_pick,
    evaluate_kill_switch,
    guarantee_one_pick,
    implied_prob,
    kelly_fraction,
    select_relaxed_picks,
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


def test_extract_skips_invalid_and_synthetic_dc_below_one():
    from pipeline.staking import extract_market_odds

    # Favorito extremo: DC 1X sintetizada queda <= 1 y no debe entrar.
    odds = {"h2h": {"home": 1.05, "draw": 12.0, "away": 25.0}}
    markets = extract_market_odds(odds)
    ids = {m["id"] for m in markets}
    assert "1x2_home" in ids
    assert "dc_1x" not in ids
    assert all(m["odds"] > 1 for m in markets)


def test_best_value_pick_survives_invalid_odds():
    cfg = {
        "bankroll_clp": 5000,
        "kelly_fraction": 0.25,
        "max_stake_pct": 0.03,
        "min_stake_clp": 50,
        "edge_threshold": 0.02,
    }
    forecast = {"probs": {"1x2_home": 0.9, "dc_1x": 0.95}, "confidence": 0.6}
    odds = {"h2h": {"home": 1.02, "draw": 15.0, "away": 30.0}}
    # No debe lanzar ValueError aunque la DC sintética sea inválida.
    pick = best_value_pick(forecast, odds, cfg, 400)
    assert pick is None or pick["odds"] > 1


def test_best_value_pick_skips_without_edge():
    cfg = {
        "bankroll_clp": 5000,
        "kelly_fraction": 0.25,
        "max_stake_pct": 0.03,
        "min_stake_clp": 50,
        "edge_threshold": 0.02,
    }
    forecast = {"probs": {"1x2_home": 0.50}, "confidence": 0.5}
    odds = {"h2h": {"home": 2.0, "draw": 3.4, "away": 3.8}}
    assert best_value_pick(forecast, odds, cfg, 400) is None


def test_best_value_pick_takes_edge_at_lower_threshold():
    cfg = {
        "bankroll_clp": 5000,
        "kelly_fraction": 0.25,
        "max_stake_pct": 0.03,
        "min_stake_clp": 50,
        "edge_threshold": 0.02,
    }
    # implied 0.5 → edge 0.03 passes 0.02 but would fail old 0.04
    forecast = {"probs": {"1x2_home": 0.53}, "confidence": 0.6}
    odds = {"h2h": {"home": 2.0, "draw": 3.4, "away": 3.8}}
    pick = best_value_pick(forecast, odds, cfg, 400)
    assert pick is not None
    assert pick["market"] == "Resultado final"
    assert pick["selection"] == "Local"
    assert pick["stake_clp"] >= 50
    assert pick["edge"] > 0.02


def test_best_value_pick_takes_strong_edge():
    cfg = {
        "bankroll_clp": 5000,
        "kelly_fraction": 0.25,
        "max_stake_pct": 0.03,
        "min_stake_clp": 50,
        "edge_threshold": 0.02,
    }
    forecast = {"probs": {"1x2_home": 0.58}, "confidence": 0.6}
    odds = {"h2h": {"home": 2.0, "draw": 3.4, "away": 3.8}}
    pick = best_value_pick(forecast, odds, cfg, 400)
    assert pick is not None
    assert pick["edge"] > 0.04


def test_best_edge_candidate_ignores_threshold():
    # home edge 0.01; away 0.40-1/3.8≈0.137 — picks best raw edge, not threshold
    forecast = {"probs": {"1x2_home": 0.51, "1x2_away": 0.22}, "confidence": 0.4}
    odds = {"h2h": {"home": 2.0, "draw": 3.4, "away": 3.8}}
    near = best_edge_candidate(forecast, odds)
    assert near is not None
    assert near["id"] == "1x2_home"
    assert abs(near["edge"] - 0.01) < 1e-3


def test_select_relaxed_picks_top_two_by_edge():
    cfg = {
        "bankroll_clp": 5000,
        "kelly_fraction": 0.25,
        "max_stake_pct": 0.03,
        "min_stake_clp": 50,
    }
    candidates = [
        {
            "id": "1x2_home",
            "market": "1X2",
            "selection": "Local",
            "odds": 2.0,
            "model_prob": 0.505,
            "implied_prob": 0.5,
            "edge": 0.005,
            "home": "A",
            "away": "B",
        },
        {
            "id": "1x2_away",
            "market": "1X2",
            "selection": "Visita",
            "odds": 3.0,
            "model_prob": 0.35,
            "implied_prob": 1 / 3,
            "edge": 0.0167,
            "home": "C",
            "away": "D",
        },
        {
            "id": "btts_yes",
            "market": "Ambos marcan",
            "selection": "Sí",
            "odds": 1.9,
            "model_prob": 0.52,
            "implied_prob": 1 / 1.9,
            "edge": 0.0,
            "home": "E",
            "away": "F",
        },
    ]
    picks = select_relaxed_picks(candidates, cfg, remaining_daily=400, max_n=2)
    assert len(picks) == 2
    assert picks[0]["home"] == "C"
    assert picks[1]["home"] == "A"
    assert all(p["relaxed"] is True for p in picks)
    assert all(p.get("conservadora") is True for p in picks)
    assert all(p["stake_clp"] >= 50 for p in picks)


def test_guarantee_one_pick_forces_best_near_miss():
    cfg = {
        "bankroll_clp": 5000,
        "kelly_fraction": 0.25,
        "max_stake_pct": 0.03,
        "min_stake_clp": 50,
    }
    candidates = [
        {
            "id": "1x2_home",
            "market": "1X2",
            "selection": "Local",
            "odds": 2.0,
            "model_prob": 0.505,
            "implied_prob": 0.5,
            "edge": 0.005,
            "home": "A",
            "away": "B",
        },
        {
            "id": "1x2_away",
            "market": "1X2",
            "selection": "Visita",
            "odds": 3.0,
            "model_prob": 0.35,
            "implied_prob": 1 / 3,
            "edge": 0.0167,
            "home": "C",
            "away": "D",
        },
    ]
    picks = guarantee_one_pick(candidates, cfg, remaining_daily=400)
    assert len(picks) == 1
    assert picks[0]["home"] == "C"
    assert picks[0]["conservadora"] is True
    assert picks[0]["stake_clp"] >= 50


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
            "selection": "Más de 2.5 goles",
            "odds": 1.85,
            "stake_clp": 120,
        }
    )
    assert text == (
        "Colo Colo vs U. de Chile | Más/Menos 2.5: Más de 2.5 goles | Cuota 1.85 | Apostar $120"
    )
