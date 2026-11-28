import json
import math
from io import BytesIO
from urllib.error import URLError

import pytest

from mycelium.vector_index import ORDVEC_AVAILABLE, OllamaEmbedder, VectorIndex, semantic_rank_texts


def _basis_vec(angle: float, dim: int = 64) -> list[float]:
    vec = [0.0] * dim
    vec[0] = math.cos(angle)
    vec[1] = math.sin(angle)
    for i in range(2, dim):
        vec[i] = 0.01 * math.sin((i + 1) * angle)
    return vec


def test_vector_index_uses_cosine_below_threshold_and_ordvec_above_threshold():
    small = VectorIndex(min_ordvec_rows=32)
    small.add_batch([
        ("north", _basis_vec(0.0), "north-data"),
        ("east", _basis_vec(math.pi / 2), "east-data"),
        ("south", _basis_vec(math.pi), "south-data"),
    ])
    assert not small.uses_ordvec
    hits = small.search(_basis_vec(0.05), k=2)
    assert hits[0].item_id == "north"
    assert hits[0].backend == "cosine"

    # Build >= 32 vectors so ordvec SignBitmap + 4-bit RankQuant engages.
    large = VectorIndex(min_ordvec_rows=32)
    rows = [(f"item-{i}", _basis_vec((i / 40.0) * 2 * math.pi), i) for i in range(40)]
    large.add_batch(rows)
    assert large.uses_ordvec is ORDVEC_AVAILABLE
    top = large.search(_basis_vec(0.0), k=3)
    assert top[0].item_id == "item-0"
    if ORDVEC_AVAILABLE:
        assert top[0].backend == "ordvec"


def test_cortisol_narrows_recall_breadth():
    index = VectorIndex(min_ordvec_rows=64)
    index.add_batch([(f"n{i}", _basis_vec(i * 0.05), i) for i in range(10)])

    calm_hits = index.search(_basis_vec(0.0), k=6, cortisol=0.10)
    tense_hits = index.search(_basis_vec(0.0), k=6, cortisol=0.90)
    assert len(calm_hits) == 6
    assert len(tense_hits) < len(calm_hits)
    assert tense_hits[0].item_id == "n0"


def test_ollama_embedder_batches_caches_and_degrades_gracefully(monkeypatch):
    monkeypatch.delenv("MYCELIUM_EMBED_OFFLINE", raising=False)
    calls = []

    def fake_embed(request, *, timeout):
        body = json.loads(request.data)
        calls.append(body["input"])
        vecs = []
        for text in body["input"]:
            if "winter" in text or "frost" in text:
                vecs.append(_basis_vec(0.0))
            else:
                vecs.append(_basis_vec(math.pi / 2))
        return BytesIO(json.dumps({"embeddings": vecs}).encode("utf-8"))

    monkeypatch.setattr("mycelium.vector_index.urllib.request.urlopen", fake_embed)
    embedder = OllamaEmbedder(model="nomic-embed-text:latest")

    scores = semantic_rank_texts(
        "what did the note say about winter?",
        [
            ("letter", "find the roots before the frost takes hold"),
            ("ale", "stale ale and woodsmoke hang in the rafters"),
        ],
        embedder=embedder,
        k=2,
        min_score=0.2,
    )
    assert scores["letter"] > 0.9
    assert "ale" not in scores or scores["letter"] > scores["ale"]
    assert len(calls) == 1

    # Second call with identical inputs hits cache without touching Ollama.
    scores_cached = semantic_rank_texts(
        "what did the note say about winter?",
        [
            ("letter", "find the roots before the frost takes hold"),
            ("ale", "stale ale and woodsmoke hang in the rafters"),
        ],
        embedder=embedder,
        k=2,
        min_score=0.2,
    )
    assert scores_cached == scores
    assert len(calls) == 1

    # Offline Ollama returns empty scores cleanly without raising.
    def offline(*args, **kwargs):
        raise URLError("connection refused")

    monkeypatch.setattr("mycelium.vector_index.urllib.request.urlopen", offline)
    assert semantic_rank_texts("new query", [("x", "new text")], embedder=embedder) == {}
