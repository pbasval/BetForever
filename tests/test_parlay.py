from pipeline.parlay import build_parlay_picks
from pipeline.settle import settle_parlay


CFG = {
    "bankroll_clp": 5000,
    "kelly_fraction": 0.25,
    "max_stake_pct": 0.03,
    "edge_threshold": 0.015,
    "min_stake_clp": 50,
    "parlay_min_confidence": 0.4,
    "parlay_max_legs": 3,
}


def _leg(**kwargs):
    base = {
        "confidence": 0.6,
        "status": "propuesta",
    }
    base.update(kwargs)
    return base


def test_same_match_under_btts():
    pool = [
        _leg(
            id="ou_under_2_5",
            market="Más/Menos 2.5",
            selection="Menos de 2.5 goles",
            odds=1.85,
            model_prob=0.62,
            edge=0.08,
            match_id="m1",
            home="A",
            away="B",
            league="Premier League",
        ),
        _leg(
            id="btts_no",
            market="Ambos marcan",
            selection="No",
            odds=1.9,
            model_prob=0.6,
            edge=0.07,
            match_id="m1",
            home="A",
            away="B",
            league="Premier League",
        ),
    ]
    out = build_parlay_picks(pool, CFG, remaining_daily=400, max_same_match=2, max_multi=0)
    assert len(out) >= 1
    assert out[0]["type"] == "parlay"
    assert out[0]["parlay_kind"] == "same_match"
    assert len(out[0]["legs"]) == 2
    assert out[0]["odds"] > 1.85


def test_multi_match_two_leagues():
    pool = [
        _leg(
            id="1x2_home",
            market="Resultado final",
            selection="Local",
            odds=1.9,
            model_prob=0.6,
            edge=0.07,
            match_id="m1",
            home="A",
            away="B",
            league="Premier League",
        ),
        _leg(
            id="ou_under_2_5",
            market="Más/Menos 2.5",
            selection="Menos de 2.5 goles",
            odds=1.95,
            model_prob=0.58,
            edge=0.07,
            match_id="m2",
            home="C",
            away="D",
            league="La Liga",
        ),
    ]
    out = build_parlay_picks(pool, CFG, remaining_daily=400, max_same_match=0, max_multi=2)
    assert len(out) >= 1
    assert out[0]["parlay_kind"] == "multi_match"


def test_settle_parlay_all_win():
    pick = {
        "type": "parlay",
        "legs": [
            {"id": "1x2_home", "home": "A", "away": "B"},
            {"id": "ou_under_2_5", "home": "C", "away": "D"},
        ],
    }
    results = [
        {"home": "A", "away": "B", "home_goals": 2, "away_goals": 0},
        {"home": "C", "away": "D", "home_goals": 0, "away_goals": 1},
    ]
    outcome, meta = settle_parlay(pick, results)
    assert outcome == "ganada"
    assert meta and len(meta["legs"]) == 2


def test_settle_parlay_one_loss():
    pick = {
        "type": "parlay",
        "legs": [
            {"id": "1x2_home", "home": "A", "away": "B"},
            {"id": "btts_yes", "home": "C", "away": "D"},
        ],
    }
    results = [
        {"home": "A", "away": "B", "home_goals": 2, "away_goals": 0},
        {"home": "C", "away": "D", "home_goals": 1, "away_goals": 0},
    ]
    outcome, _ = settle_parlay(pick, results)
    assert outcome == "perdida"
