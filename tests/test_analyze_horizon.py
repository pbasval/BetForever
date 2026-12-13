from datetime import date

from pipeline import analyze as analyze_mod
from pipeline import paths
from pipeline.analyze import run_analyze_horizon
from pipeline.cli import main


def test_run_analyze_horizon_writes_three_coupons(monkeypatch, tmp_path):
    monkeypatch.setattr(paths, "COUPONS", tmp_path / "coupons")
    monkeypatch.setattr(paths, "MATCHES", tmp_path / "matches")
    monkeypatch.setattr(analyze_mod, "COUPONS", tmp_path / "coupons")
    monkeypatch.setattr(analyze_mod, "MATCHES", tmp_path / "matches")
    monkeypatch.setattr("pipeline.manifest.COUPONS", tmp_path / "coupons")
    monkeypatch.setattr("pipeline.manifest.MATCHES", tmp_path / "matches")
    monkeypatch.setattr("pipeline.manifest.DATA", tmp_path)
    monkeypatch.setattr("pipeline.manifest.USAGE_DIR", tmp_path)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("FOOTBALL_API_KEY", raising=False)
    monkeypatch.delenv("ODDS_API_KEY", raising=False)
    monkeypatch.delenv("FOOTBALL_DATA_TOKEN", raising=False)

    out = run_analyze_horizon(date(2026, 12, 13), days=3)
    assert out["days"] == 3
    assert [c["date"] for c in out["coupons"]] == ["2026-12-13", "2026-12-14", "2026-12-15"]
    for d in ("2026-12-13", "2026-12-14", "2026-12-15"):
        assert (tmp_path / "coupons" / f"{d}.json").exists()


def test_cli_analyze_days_flag(monkeypatch, tmp_path, capsys):
    calls = []

    def fake_horizon(start, days):
        calls.append((start, days))
        return {"start": start.isoformat(), "days": days, "coupons": [], "results": []}

    monkeypatch.setattr("pipeline.cli.run_analyze_horizon", fake_horizon)
    code = main(["analyze", "--date", "2026-12-13", "--days", "3"])
    assert code == 0
    assert calls == [(date(2026, 12, 13), 3)]
    printed = capsys.readouterr().out
    assert '"days": 3' in printed
