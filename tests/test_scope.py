from pipeline.scope import filter_matches_by_scope, league_matches_hints, resolve_league_hints


def test_resolve_league_hints_empty():
    assert resolve_league_hints(None) is None
    assert resolve_league_hints([]) is None


def test_resolve_and_match_premier():
    hints = resolve_league_hints(["premier_league", "chile"])
    assert hints
    assert league_matches_hints("English Premier League", hints)
    assert league_matches_hints("Primera División Chile", hints)
    assert not league_matches_hints("Friendly Cup", hints)


def test_filter_matches():
    hints = resolve_league_hints(["la_liga"])
    matches = [
        {"home": "A", "league": "La Liga"},
        {"home": "B", "league": "Serie A"},
    ]
    out = filter_matches_by_scope(matches, hints)
    assert len(out) == 1
    assert out[0]["home"] == "A"
