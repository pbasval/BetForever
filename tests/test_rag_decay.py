from datetime import date

from pipeline.rag.decay import is_hot, recency_weight


def test_recency_half_life():
    today = date(2026, 12, 13)
    w0 = recency_weight("2026-12-13", today)
    w90 = recency_weight("2026-09-14", today)
    w180 = recency_weight("2026-06-16", today)
    assert abs(w0 - 1.0) < 1e-6
    assert abs(w90 - 0.5) < 0.02
    assert w180 < w90 < w0


def test_hot_window_18_months():
    today = date(2026, 12, 13)
    assert is_hot("2025-08-01", today)
    assert not is_hot("2024-01-01", today)
