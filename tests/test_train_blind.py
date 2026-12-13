from pipeline.train import _best_1x2


def test_best_1x2_picks_argmax():
    pick, prob = _best_1x2({"1x2_home": 0.2, "1x2_draw": 0.35, "1x2_away": 0.45})
    assert pick == "1x2_away"
    assert prob == 0.45


def test_train_walkforward_never_passes_score(monkeypatch, tmp_path):
    from pipeline import train as train_mod
    from pipeline import paths
    from pipeline.train import run_train

    monkeypatch.setattr(paths, "TEAMS", tmp_path / "teams.json")
    monkeypatch.setattr(paths, "TRAIN_RUNS", tmp_path / "runs")
    monkeypatch.setattr(train_mod, "TRAIN_RUNS", tmp_path / "runs")
    monkeypatch.setattr("pipeline.teams.TEAMS", tmp_path / "teams.json")

    seen = []

    def fake_forecast(match, context, rag_snippets, playbook, use_pro):
        seen.append({"match": match, "context": context})
        assert "home_goals" not in match
        assert "away_goals" not in match
        assert "home_goals" not in (context or {})
        assert context.get("blind") is True
        return {
            "ok": True,
            "data": {
                "probs": {"1x2_home": 0.5, "1x2_draw": 0.25, "1x2_away": 0.25},
                "rationale": "test",
            },
            "model": "test",
        }

    monkeypatch.setattr(train_mod, "forecast_match", fake_forecast)
    monkeypatch.setattr(train_mod, "has_api_key", lambda: True)
    monkeypatch.setattr(train_mod, "budget_ok", lambda *_a, **_k: True)
    monkeypatch.setattr(train_mod, "load_config", lambda: {"daily_budget_usd": 1.0})
    monkeypatch.setattr(
        "pipeline.ingest.fixtures.fetch_finished_results",
        lambda lookback_days=7: [
            {
                "id": "1",
                "home": "Home FC",
                "away": "Away FC",
                "home_goals": 1,
                "away_goals": 0,
                "kickoff": "2026-12-11T20:00:00-03:00",
                "league": "Test",
            }
        ],
    )

    out = run_train(lookback_days=7, max_matches=5)
    assert len(seen) == 1
    assert out["summary"]["scored"] == 1
    assert out["matches"][0]["score"] == "1-0"  # solo en el log post-hoc
    assert out["matches"][0]["suggested"] == "1x2_home"
    assert out["matches"][0]["outcome"] == "ganada"
