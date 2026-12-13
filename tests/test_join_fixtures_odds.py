from datetime import date

from pipeline.ingest.fixtures import _join_fixtures_odds


def test_join_keeps_fixture_odds_and_filters_unmatched_by_chile_day():
    day = date(2026, 12, 13)
    fixtures = [
        {
            "id": "1",
            "home": "Colo Colo",
            "away": "U de Chile",
            "league": "Primera División",
            "country": "Chile",
            "kickoff": "2026-12-13T20:00:00-03:00",
            "kickoff_chile": "2026-12-13T20:00:00-03:00",
            "status": "NS",
        }
    ]
    odds_events = [
        {
            "id": "same-day",
            "home": "Colo Colo",
            "away": "Universidad de Chile",
            "sport_title": "Chile Primera",
            "kickoff": "2026-12-13T23:00:00Z",
            "odds": {"h2h": {"home": 2.1, "draw": 3.2, "away": 3.4}, "bookmaker_count": 5},
        },
        {
            "id": "far-future",
            "home": "Manchester United",
            "away": "Bayern Munich",
            "sport_title": "UEFA Champions League",
            "kickoff": "2027-01-20T20:00:00Z",
            "odds": {"h2h": {"home": 3.0, "draw": 3.5, "away": 2.2}, "bookmaker_count": 8},
        },
        {
            "id": "tomorrow-only",
            "home": "Team A",
            "away": "Team B",
            "sport_title": "Friendly",
            "kickoff": "2026-12-14T20:00:00-03:00",
            "odds": {"h2h": {"home": 1.9, "draw": 3.4, "away": 4.0}, "bookmaker_count": 3},
        },
    ]

    joined = _join_fixtures_odds(fixtures, odds_events, day)
    ids = {m["id"] for m in joined}
    assert "1" in ids
    assert "odds-far-future" not in ids
    assert "odds-tomorrow-only" not in ids
    matched = next(m for m in joined if m["id"] == "1")
    assert matched["odds"]["h2h"]["home"] == 2.1
    assert matched["bsd_event_id"] == "same-day"


def test_join_includes_unmatched_odds_only_for_same_chile_day():
    day = date(2026, 12, 14)
    fixtures = []
    odds_events = [
        {
            "id": "tomorrow",
            "home": "Alpha",
            "away": "Beta",
            "sport_title": "Serie A",
            "kickoff": "2026-12-14T22:00:00-03:00",
            "odds": {"h2h": {"home": 2.0, "draw": 3.3, "away": 3.6}},
        },
        {
            "id": "next-week",
            "home": "Gamma",
            "away": "Delta",
            "sport_title": "Serie A",
            "kickoff": "2026-12-20T22:00:00-03:00",
            "odds": {"h2h": {"home": 2.2, "draw": 3.1, "away": 3.4}},
        },
    ]
    joined = _join_fixtures_odds(fixtures, odds_events, day)
    assert len(joined) == 1
    assert joined[0]["id"] == "odds-tomorrow"
    assert joined[0]["home"] == "Alpha"
