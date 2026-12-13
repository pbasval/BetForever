from pipeline.ingest.odds import normalize_bsd_shortcut_odds, normalize_live_odds_rows


def test_normalize_bsd_shortcut_odds():
    raw = {
        "odds": {
            "home_win": 1.95,
            "draw": 3.4,
            "away_win": 4.1,
            "over_25_goals": 1.85,
            "under_25_goals": 2.05,
            "btts_yes": 1.9,
            "btts_no": 1.95,
        }
    }
    odds = normalize_bsd_shortcut_odds(raw)
    assert odds["h2h"]["home"] == 1.95
    assert odds["h2h"]["draw"] == 3.4
    assert odds["h2h"]["away"] == 4.1
    assert odds["totals"]["Over:2.5"] == 1.85
    assert odds["totals"]["Under:2.5"] == 2.05
    assert odds["btts"]["yes"] == 1.9
    assert odds["btts"]["no"] == 1.95


def test_normalize_bsd_ignores_null_and_invalid():
    odds = normalize_bsd_shortcut_odds({"odds": {"home_win": None, "draw": 1.0, "away_win": 3.2}})
    assert "home" not in odds["h2h"]
    assert "draw" not in odds["h2h"]
    assert odds["h2h"]["away"] == 3.2


def test_normalize_live_odds_rows_for_dc():
    rows = [
        {"market": "1x2", "outcome": "HOME", "decimal_odds": 2.1},
        {"market": "1x2", "outcome": "DRAW", "decimal_odds": 3.3},
        {"market": "1x2", "outcome": "AWAY", "decimal_odds": 3.5},
        {"market": "double_chance", "outcome": "1X", "decimal_odds": 1.35},
        {"market": "over_under_25", "outcome": "under", "decimal_odds": 1.9},
    ]
    mapped = normalize_live_odds_rows(rows)
    assert mapped["1x2_home"] == 2.1
    assert mapped["dc_1x"] == 1.35
    assert mapped["ou_under_2_5"] == 1.9
