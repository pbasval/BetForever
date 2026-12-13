from pipeline.rag.store import _dot, _norm, compact, retrieve, upsert_chunks
from pipeline.rag import store as store_mod
from pipeline import rag as rag_pkg


def test_upsert_retrieve_and_compact(tmp_path, monkeypatch):
    monkeypatch.setattr(store_mod, "RAG_INDEX", tmp_path / "index.json")
    monkeypatch.setattr(store_mod, "VECTOR_PATH", tmp_path / "vectors.bin")
    monkeypatch.setattr(store_mod, "RAG_VECTORS", tmp_path / "vectors.npz")
    upsert_chunks(
        [
            {"date": "2026-12-01", "home": "Colo Colo", "away": "Cobreloa", "text": "local fuerte"},
            {"date": "2020-01-01", "home": "Old", "away": "Club", "text": "historia vieja"},
        ],
        [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0]],
    )
    hits = retrieve([1.0, 0.0, 0.0], {"home": "Colo Colo", "away": "Cobreloa"}, k=2)
    assert hits[0]["home"] == "Colo Colo"
    stats = compact(__import__("datetime").date(2026, 12, 13))
    assert stats["archived"] == 1
    assert stats["kept"] == 1


def test_norm_unit():
    v = _norm([3.0, 4.0])
    assert abs(_dot(v, v) - 1.0) < 1e-6


_ = rag_pkg
