from datetime import date

from pipeline import analyze as analyze_mod
from pipeline import paths
from pipeline.analyze import run_analyze


def test_analyze_without_keys_does_not_invent_picks(monkeypatch, tmp_path):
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
    coupon = run_analyze(date(2026, 12, 13))
    assert coupon["picks"] == []
    assert coupon["incomplete"] is True
    assert (tmp_path / "coupons" / "2026-12-13.json").exists()
