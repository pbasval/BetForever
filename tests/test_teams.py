from pipeline.teams import apply_finished_match, empty_store, get_team_snapshot, match_team_context


def test_team_stats_update_and_idempotent():
    store = empty_store()
    match = {
        "id": "m1",
        "home": "Colo Colo",
        "away": "Universidad de Chile",
        "home_goals": 2,
        "away_goals": 1,
        "kickoff": "2026-12-10T20:00:00-03:00",
    }
    assert apply_finished_match(store, match) is True
    assert apply_finished_match(store, match) is False  # no double count

    home = get_team_snapshot(store, "Colo Colo")
    away = get_team_snapshot(store, "U de Chile")
    assert home["matches"] == 1
    assert home["gf_avg"] == 2.0
    assert away["matches"] == 1
    assert away["ga_avg"] == 2.0
    assert home["form"] == ["W"]
    assert away["form"] == ["L"]


def test_match_team_context_blind_has_no_score():
    store = empty_store()
    apply_finished_match(
        store,
        {"id": "a", "home": "A", "away": "B", "home_goals": 3, "away_goals": 0, "kickoff": "2026-01-01"},
    )
    ctx = match_team_context(store, {"home": "A", "away": "B"})
    assert "home_goals" not in ctx
    assert ctx["home_team"]["matches"] == 1
    assert "gf_avg" in ctx["home_team"]
