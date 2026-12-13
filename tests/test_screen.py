from datetime import datetime
from zoneinfo import ZoneInfo

from pipeline.screen import screen_candidates

CL = ZoneInfo("America/Santiago")


def test_screen_drops_started_and_no_odds():
    now = datetime(2026, 12, 13, 12, 0, tzinfo=CL)
    matches = [
        {
            "home": "A",
            "away": "B",
            "league": "Premier League",
            "kickoff": "2026-12-13T12:00:00+00:00",
            "odds": {"h2h": {"home": 1.9, "draw": 3.5, "away": 4.0}, "bookmaker_count": 6},
        },
        {
            "home": "C",
            "away": "D",
            "league": "Friendly",
            "kickoff": "2026-12-13T20:00:00+00:00",
            "odds": {},
        },
        {
            "home": "E",
            "away": "F",
            "league": "UEFA Champions League",
            "kickoff": "2026-12-13T20:00:00+00:00",
            "odds": {"h2h": {"home": 2.1, "draw": 3.3, "away": 3.4}, "bookmaker_count": 8},
        },
    ]
    # first kickoff 12:00 UTC = 09:00 Chile, already started relative to 12:00 Chile
    out = screen_candidates(matches, 8, now=now)
    assert len(out) == 1
    assert out[0]["home"] == "E"


def test_screen_prefers_later_kickoff_when_tier_similar():
    now = datetime(2026, 12, 13, 10, 0, tzinfo=CL)
    matches = [
        {
            "home": "Soon",
            "away": "A",
            "league": "Friendly Cup",
            "kickoff": "2026-12-13T16:00:00-03:00",
            "odds": {"h2h": {"home": 2.0, "draw": 3.3, "away": 3.5}, "bookmaker_count": 4},
        },
        {
            "home": "Later",
            "away": "B",
            "league": "Friendly Cup",
            "kickoff": "2026-12-13T22:00:00-03:00",
            "odds": {"h2h": {"home": 2.0, "draw": 3.3, "away": 3.5}, "bookmaker_count": 4},
        },
    ]
    out = screen_candidates(matches, 2, now=now)
    assert len(out) == 2
    assert out[0]["home"] == "Later"
