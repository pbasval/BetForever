from pipeline import live_board as lb_mod
from pipeline.io_util import read_json


def test_live_board_without_key_writes_empty(tmp_path, monkeypatch):
    coupons = tmp_path / "coupons"
    live_dir = tmp_path / "live"
    learning = tmp_path / "learning"
    coupons.mkdir()
    live_dir.mkdir()
    learning.mkdir()
    board = live_dir / "board.json"

    monkeypatch.setattr(lb_mod, "COUPONS", coupons)
    monkeypatch.setattr(lb_mod, "LIVE_DIR", live_dir)
    monkeypatch.setattr(lb_mod, "LIVE_BOARD", board)
    monkeypatch.setattr("pipeline.bets.BETS", learning / "bets.json")
    monkeypatch.setattr(lb_mod, "refresh_manifest", lambda: None)
    monkeypatch.delenv("BSD_API_KEY", raising=False)

    result = lb_mod.run_live_board()
    assert result["ok"] is False
    payload = read_json(board)
    assert payload["entries"] == []
    assert any("BSD_API_KEY" in w for w in payload["warnings"])


def test_live_board_with_mock_bsd(tmp_path, monkeypatch):
    coupons = tmp_path / "coupons"
    live_dir = tmp_path / "live"
    learning = tmp_path / "learning"
    coupons.mkdir()
    live_dir.mkdir()
    learning.mkdir()
    board = live_dir / "board.json"
    (coupons / "2026-12-14.json").write_text(
        """{
  "date": "2026-12-14",
  "picks": [{
    "id": "1x2_home",
    "match_id": "m1",
    "home": "Alpha FC",
    "away": "Beta United",
    "league": "Test",
    "market": "1X2",
    "selection": "Local",
    "odds": 2.0,
    "stake_clp": 100,
    "status": "colocada",
    "placed": true,
    "bsd_event_id": 42
  }]
}
""",
        encoding="utf-8",
    )
    (learning / "bets.json").write_text('{"entries": []}', encoding="utf-8")

    monkeypatch.setattr(lb_mod, "COUPONS", coupons)
    monkeypatch.setattr(lb_mod, "LIVE_DIR", live_dir)
    monkeypatch.setattr(lb_mod, "LIVE_BOARD", board)
    monkeypatch.setattr("pipeline.bets.BETS", learning / "bets.json")
    monkeypatch.setattr(lb_mod, "refresh_manifest", lambda: None)
    monkeypatch.setenv("BSD_API_KEY", "test-token")

    def fake_request(url, headers=None, params=None, timeout=30, retries=3):
        if "/events/42/" in url and "/stats" not in url and "/odds" not in url:
            return {
                "id": 42,
                "home_team": "Alpha FC",
                "away_team": "Beta United",
                "status": "live",
                "current_minute": 67,
                "home_score": 1,
                "away_score": 0,
            }
        if "/stats" in url:
            return {
                "stats": {
                    "home": {"ball_possession": 55, "total_shots": 8, "shots_on_target": 3, "corner_kicks": 4},
                    "away": {"ball_possession": 45, "total_shots": 5, "shots_on_target": 1, "corner_kicks": 2},
                }
            }
        if "/odds/" in url and "is_live" in str(params or {}):
            return {
                "results": [
                    {"market": "1x2", "outcome": "HOME", "decimal_odds": 1.55},
                ]
            }
        if url.endswith("/odds/"):
            return {"odds": {"home_win": 1.55, "draw": 4.0, "away_win": 6.0}}
        return {"results": []}

    monkeypatch.setattr(lb_mod, "request_json", fake_request)

    result = lb_mod.run_live_board()
    assert result["ok"] is True
    assert result["entries"] == 1
    payload = read_json(board)
    entry = payload["entries"][0]
    assert entry["bet_id"] == "2026-12-14-m1-1x2_home"
    assert entry["home_score"] == 1
    assert entry["away_score"] == 0
    assert entry["minute"] == 67
    assert entry["live_odds"] == 1.55
    assert entry["error"] is None
