from __future__ import annotations

import math
import struct
import uuid
from datetime import date
from typing import Any

from pipeline.io_util import read_json, write_json
from pipeline.paths import RAG_INDEX, RAG_VECTORS
from pipeline.rag.decay import is_hot, recency_weight
from pipeline.timeutil import chile_today

# Keep filename from plan (.npz) but store a compact binary: n, dim, float32 rows.
VECTOR_PATH = RAG_VECTORS.with_suffix(".bin")


def load_index() -> dict[str, Any]:
    data = read_json(RAG_INDEX, default={"chunks": []}) or {"chunks": []}
    data.setdefault("chunks", [])
    return data


def _load_vectors() -> list[list[float]]:
    path = VECTOR_PATH if VECTOR_PATH.exists() else RAG_VECTORS
    if not path.exists() or path.suffix == ".npz":
        if VECTOR_PATH.exists():
            path = VECTOR_PATH
        else:
            return []
    data = path.read_bytes()
    if len(data) < 8:
        return []
    n, dim = struct.unpack_from("<II", data, 0)
    expected = 8 + n * dim * 4
    if len(data) < expected or dim == 0:
        return []
    out: list[list[float]] = []
    offset = 8
    for _ in range(n):
        row = struct.unpack_from("<" + "f" * dim, data, offset)
        out.append([float(x) for x in row])
        offset += dim * 4
    return out


def _save_vectors(vectors: list[list[float]]) -> None:
    VECTOR_PATH.parent.mkdir(parents=True, exist_ok=True)
    if not vectors:
        if VECTOR_PATH.exists():
            VECTOR_PATH.unlink()
        return
    dim = len(vectors[0])
    buf = bytearray(struct.pack("<II", len(vectors), dim))
    for row in vectors:
        padded = (row + [0.0] * dim)[:dim]
        buf.extend(struct.pack("<" + "f" * dim, *padded))
    VECTOR_PATH.write_bytes(buf)


def upsert_chunks(chunks: list[dict[str, Any]], embeddings: list[list[float]]) -> None:
    if len(chunks) != len(embeddings):
        raise ValueError("chunks and embeddings length mismatch")
    index = load_index()
    existing = _load_vectors()
    for ch in chunks:
        ch.setdefault("id", uuid.uuid4().hex[:12])
        ch.setdefault("date", chile_today().isoformat())
        index["chunks"].append(ch)
    existing.extend(embeddings)
    n = min(len(index["chunks"]), len(existing))
    index["chunks"] = index["chunks"][:n]
    existing = existing[:n]
    write_json(RAG_INDEX, index)
    _save_vectors(existing)


def retrieve(query_vec: list[float], query_meta: dict[str, Any], k: int = 8) -> list[dict[str, Any]]:
    index = load_index()
    chunks = index.get("chunks") or []
    vectors = _load_vectors()
    if not chunks or not vectors:
        return []
    qn = _norm(query_vec)
    today = chile_today()
    home = (query_meta.get("home") or "").lower()
    away = (query_meta.get("away") or "").lower()
    scored: list[tuple[float, int]] = []
    for i, ch in enumerate(chunks):
        if i >= len(vectors):
            break
        cos = _dot(_norm(vectors[i]), qn)
        w = recency_weight(str(ch.get("date") or ""), today)
        bonus = 0.0
        teams = " ".join(str(ch.get(x) or "") for x in ("home", "away", "team")).lower()
        if home and home in teams:
            bonus += 0.08
        if away and away in teams:
            bonus += 0.08
        scored.append((cos * w + bonus, i))
    scored.sort(reverse=True)
    out = []
    for score, i in scored[:k]:
        item = dict(chunks[i])
        item["score"] = round(float(score), 4)
        out.append(item)
    return out


def compact(today: date | None = None) -> dict[str, int]:
    today = today or chile_today()
    index = load_index()
    chunks = index.get("chunks") or []
    vectors = _load_vectors()
    kept_chunks: list[dict[str, Any]] = []
    kept_vecs: list[list[float]] = []
    archived = 0
    for i, ch in enumerate(chunks):
        if is_hot(str(ch.get("date") or ""), today):
            kept_chunks.append(ch)
            if i < len(vectors):
                kept_vecs.append(vectors[i])
        else:
            archived += 1
    kept_chunks = kept_chunks[-800:]
    kept_vecs = kept_vecs[-800:]
    index["chunks"] = kept_chunks
    write_json(RAG_INDEX, index)
    _save_vectors(kept_vecs)
    if RAG_VECTORS.exists() and RAG_VECTORS.suffix == ".npz":
        RAG_VECTORS.unlink()
    return {"kept": len(kept_chunks), "archived": archived}


def _dot(a: list[float], b: list[float]) -> float:
    n = min(len(a), len(b))
    return sum(a[i] * b[i] for i in range(n))


def _norm(v: list[float]) -> list[float]:
    mag = math.sqrt(sum(x * x for x in v)) or 1e-9
    return [x / mag for x in v]
