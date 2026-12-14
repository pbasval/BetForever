from pipeline.live_sample import _default_live_league, _pick_best_live


def test_default_live_league():
    assert _default_live_league("Premier League")
    assert _default_live_league("Copa Libertadores")
    assert not _default_live_league("U19 Friendly")


def test_pick_best_live_uses_odds(monkeypatch):
    events = [
        {
            "bsd_event_id": 1,
            "home": "Home",
            "away": "Away",
            "league": "Premier League",
            "minute": 35,
        }
    ]

    def fake_odds(_headers, _eid):
        return {"h2h": {"home": 2.1, "draw": 3.2, "away": 3.5}, "totals": {}, "btts": {}}

    monkeypatch.setattr("pipeline.live_sample._fetch_live_odds", fake_odds)
    warnings = []
    hit = _pick_best_live(events, {}, warnings)
    assert hit is not None
    assert hit["home"] == "Home"
    assert hit["odds"]["h2h"]["home"] == 2.1
