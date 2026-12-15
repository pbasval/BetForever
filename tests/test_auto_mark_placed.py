from pipeline import bets as bets_mod
from pipeline import settle as settle_mod
from pipeline.bets import apply_auto_mark_placed, bet_entry_id
from pipeline.io_util import read_json
from pipeline.settle import run_settle


def test_apply_auto_mark_placed_writes_bets(tmp_path, monkeypatch):
    bets_path = tmp_path / "bets.json"
    monkeypatch.setattr(bets_mod, "BETS", bets_path)
    coupon = {
        "date": "2026-12-14",
        "picks": [
            {
                "id": "1x2_home",
                "match_id": "m1",
                "home": "A",
                "away": "B",
                "league": "Test",
                "market": "1X2",
                "selection": "Local",
                "odds": 2.0,
                "stake_clp": 100,
                "status": "propuesta",
            }
        ],
    }
    out = apply_auto_mark_placed(coupon, {"auto_mark_placed": True})
    pick = out["picks"][0]
    assert pick["status"] == "colocada"
    assert pick["placed"] is True
    store = read_json(bets_path)
    assert store["entries"][0]["id"] == bet_entry_id("2026-12-14", pick)
    assert store["entries"][0]["status"] == "colocada"


def test_apply_auto_mark_placed_respects_flag_off(tmp_path, monkeypatch):
    bets_path = tmp_path / "bets.json"
    monkeypatch.setattr(bets_mod, "BETS", bets_path)
    coupon = {
        "date": "2026-12-14",
        "picks": [{"id": "1x2_home", "match_id": "m1", "status": "propuesta", "odds": 2, "stake_clp": 50}],
    }
    out = apply_auto_mark_placed(coupon, {"auto_mark_placed": False})
    assert out["picks"][0]["status"] == "propuesta"
    assert not bets_path.exists()


def test_settle_auto_marks_propuesta_when_flag_on(tmp_path, monkeypatch):
    coupons = tmp_path / "coupons"
    learning = tmp_path / "learning"
    coupons.mkdir()
    learning.mkdir()
    coupon_path = coupons / "2026-12-10.json"
    coupon_path.write_text(
        """{
  "date": "2026-12-10",
  "picks": [{
    "id": "1x2_home",
    "home": "Alpha FC",
    "away": "Beta United",
    "market": "1X2",
    "selection": "Local",
    "odds": 2.0,
    "stake_clp": 100,
    "status": "propuesta",
    "model_prob": 0.55
  }]
}
""",
        encoding="utf-8",
    )

    cfg = {
        "bankroll_clp": 5000,
        "starting_bankroll_clp": 5000,
        "daily_budget_usd": 0.4,
        "auto_mark_placed": True,
        "kill_switch": False,
    }

    monkeypatch.setattr(settle_mod, "COUPONS", coupons)
    monkeypatch.setattr(settle_mod, "LEDGER", learning / "ledger.json")
    monkeypatch.setattr(settle_mod, "PLAYBOOK", learning / "playbook.json")
    monkeypatch.setattr(settle_mod, "CALIBRATION", learning / "calibration.json")
    monkeypatch.setattr(settle_mod, "load_config", lambda: cfg)
    monkeypatch.setattr(settle_mod, "save_config", lambda c: None)
    monkeypatch.setattr(settle_mod, "fetch_finished_results", lambda lookback_days=4: [
        {"home": "Alpha FC", "away": "Beta United", "home_goals": 2, "away_goals": 1, "id": "r1"}
    ])
    monkeypatch.setattr(settle_mod, "load_teams", lambda: {"teams": {}, "applied_ids": []})
    monkeypatch.setattr(settle_mod, "save_teams", lambda *_a, **_k: None)
    monkeypatch.setattr(settle_mod, "has_api_key", lambda: False)
    monkeypatch.setattr(settle_mod, "refresh_manifest", lambda: None)
    monkeypatch.setattr(settle_mod, "_update_calibration", lambda: None)

    result = run_settle()
    settled = read_json(coupon_path)
    pick = settled["picks"][0]
    assert pick["status"] == "ganada"
    assert pick["placed"] is True
    assert result["pnl_clp"] == 100
    assert cfg["bankroll_clp"] == 5100


def test_settle_propuesta_becomes_no_colocada_when_flag_off(tmp_path, monkeypatch):
    coupons = tmp_path / "coupons"
    learning = tmp_path / "learning"
    coupons.mkdir()
    learning.mkdir()
    coupon_path = coupons / "2026-12-10.json"
    coupon_path.write_text(
        """{
  "date": "2026-12-10",
  "picks": [{
    "id": "1x2_home",
    "home": "Alpha FC",
    "away": "Beta United",
    "market": "1X2",
    "selection": "Local",
    "odds": 2.0,
    "stake_clp": 100,
    "status": "propuesta"
  }]
}
""",
        encoding="utf-8",
    )

    cfg = {
        "bankroll_clp": 5000,
        "starting_bankroll_clp": 5000,
        "daily_budget_usd": 0.4,
        "auto_mark_placed": False,
        "kill_switch": False,
    }

    monkeypatch.setattr(settle_mod, "COUPONS", coupons)
    monkeypatch.setattr(settle_mod, "LEDGER", learning / "ledger.json")
    monkeypatch.setattr(settle_mod, "PLAYBOOK", learning / "playbook.json")
    monkeypatch.setattr(settle_mod, "CALIBRATION", learning / "calibration.json")
    monkeypatch.setattr(settle_mod, "load_config", lambda: cfg)
    monkeypatch.setattr(settle_mod, "save_config", lambda c: None)
    monkeypatch.setattr(settle_mod, "fetch_finished_results", lambda lookback_days=4: [
        {"home": "Alpha FC", "away": "Beta United", "home_goals": 2, "away_goals": 1, "id": "r1"}
    ])
    monkeypatch.setattr(settle_mod, "load_teams", lambda: {"teams": {}, "applied_ids": []})
    monkeypatch.setattr(settle_mod, "save_teams", lambda *_a, **_k: None)
    monkeypatch.setattr(settle_mod, "has_api_key", lambda: False)
    monkeypatch.setattr(settle_mod, "refresh_manifest", lambda: None)
    monkeypatch.setattr(settle_mod, "_update_calibration", lambda: None)

    result = run_settle()
    settled = read_json(coupon_path)
    assert settled["picks"][0]["status"] == "no_colocada"
    assert result["pnl_clp"] == 0
    assert cfg["bankroll_clp"] == 5000
