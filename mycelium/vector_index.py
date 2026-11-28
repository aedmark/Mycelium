"""Shared semantic vector index for Mycelium, backed by ordvec (SignBitmap + RankQuant).

Inspired by BoneAmanita's SubconsciousStrata retrieval layer:
- Canonical truth stays in deterministic records (Halcyon / Story.journal).
- Vectors act strictly as a derived semantic ranking & categorization layer.
- Uses ``ordvec`` (SignBitmap coarse pruning + 4-bit RankQuant reranking) once a bank
  reaches ``ORDVEC_MIN_ROWS``, with exact cosine similarity below that threshold or
  when ``ordvec`` is unavailable.
- Modulates recall breadth and floor gently by cortisol (narrowing under high stress).
"""

from __future__ import annotations

import json
import math
import os
import threading
import urllib.error
import urllib.request
from collections import OrderedDict
from dataclasses import dataclass
from typing import Any, Sequence

try:
    import numpy as np
except ImportError:  # pragma: no cover - optional fallback
    np = None  # type: ignore[assignment]

try:
    import ordvec
    from ordvec import RankQuant, SignBitmap

    ORDVEC_AVAILABLE = True
except ImportError:  # pragma: no cover - optional fallback
    ordvec = None  # type: ignore[assignment]
    RankQuant = None  # type: ignore[assignment]
    SignBitmap = None  # type: ignore[assignment]
    ORDVEC_AVAILABLE = False

DEFAULT_EMBED_MODEL = "nomic-embed-text:latest"
DEFAULT_OLLAMA_HOST = "http://127.0.0.1:11434"
ORDVEC_MIN_ROWS = 32
_CACHE_CAPACITY = 2048


@dataclass(frozen=True)
class VectorHit:
    item_id: str
    score: float
    payload: Any
    backend: str


def _pad_to_64(vector: Sequence[float]) -> list[float]:
    values = [float(v) for v in vector]
    rem = len(values) % 64
    if rem:
        values.extend([0.0] * (64 - rem))
    return values


def _cosine_python(a: Sequence[float], b: Sequence[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na <= 1e-12 or nb <= 1e-12:
        return 0.0
    return dot / (na * nb)


class OllamaEmbedder:
    """Cached batch embedder against local Ollama ``/api/embed``."""

    def __init__(
        self,
        model: str | None = None,
        host: str = DEFAULT_OLLAMA_HOST,
        *,
        timeout: float = 5.0,
    ):
        self.model = (model or os.environ.get("MYCELIUM_EMBED_MODEL") or DEFAULT_EMBED_MODEL).strip()
        self.host = host.rstrip("/")
        self.api_url = f"{self.host}/api/embed"
        self.timeout = timeout
        self._lock = threading.RLock()
        self._cache: OrderedDict[tuple[str, str], list[float]] = OrderedDict()

    def embed_batch(self, texts: Sequence[str]) -> list[list[float]] | None:
        """Embed a sequence of texts, serving cached vectors and batching misses."""
        if os.environ.get("MYCELIUM_EMBED_OFFLINE") == "1":
            return None
        if not texts:
            return []

        cleaned = [t.strip()[:2048] for t in texts]
        results: list[list[float] | None] = [None] * len(cleaned)
        missing_indices: list[int] = []
        missing_texts: list[str] = []

        with self._lock:
            for idx, text in enumerate(cleaned):
                key = (self.model, text)
                if key in self._cache:
                    self._cache.move_to_end(key)
                    results[idx] = self._cache[key]
                else:
                    missing_indices.append(idx)
                    missing_texts.append(text)

        if missing_texts:
            payload = {"model": self.model, "input": missing_texts}
            req = urllib.request.Request(
                self.api_url,
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"},
            )
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    body = json.loads(resp.read().decode("utf-8"))
            except (urllib.error.URLError, TimeoutError, OSError, ValueError):
                return None

            embeddings = body.get("embeddings")
            if not isinstance(embeddings, list) or len(embeddings) != len(missing_texts):
                return None

            with self._lock:
                for idx, text, raw_vec in zip(missing_indices, missing_texts, embeddings):
                    if not isinstance(raw_vec, list) or not raw_vec:
                        return None
                    vec = [float(v) for v in raw_vec]
                    key = (self.model, text)
                    self._cache[key] = vec
                    self._cache.move_to_end(key)
                    while len(self._cache) > _CACHE_CAPACITY:
                        self._cache.popitem(last=False)
                    results[idx] = vec

        return [vec for vec in results if vec is not None]

    def embed(self, text: str) -> list[float] | None:
        batch = self.embed_batch([text])
        return batch[0] if batch else None


class VectorIndex:
    """In-memory vector index using ``ordvec`` (SignBitmap + 4-bit RankQuant) with cosine fallback."""

    def __init__(self, *, min_ordvec_rows: int = ORDVEC_MIN_ROWS):
        self.min_ordvec_rows = max(1, int(min_ordvec_rows))
        self._ids: list[str] = []
        self._payloads: list[Any] = []
        self._raw_vectors: list[list[float]] = []
        self._bank: Any = None
        self._bitmap: Any = None
        self._quantizer: Any = None
        self._dim: int = 0

    def __len__(self) -> int:
        return len(self._ids)

    @property
    def uses_ordvec(self) -> bool:
        return (
            ORDVEC_AVAILABLE
            and np is not None
            and self._bitmap is not None
            and self._quantizer is not None
        )

    def add_batch(self, items: Sequence[tuple[str, Sequence[float], Any]]) -> None:
        """Add ``(item_id, vector, payload)`` rows and refresh the ordvec structures."""
        if not items:
            return
        for item_id, vec, payload in items:
            padded = _pad_to_64(vec)
            if self._dim == 0:
                self._dim = len(padded)
            elif len(padded) != self._dim:
                raise ValueError(f"Expected vector dimension {self._dim}, got {len(padded)}.")
            self._ids.append(item_id)
            self._payloads.append(payload)
            self._raw_vectors.append(padded)

        if np is not None:
            self._bank = np.ascontiguousarray(self._raw_vectors, dtype=np.float32)
            if ORDVEC_AVAILABLE and len(self._ids) >= self.min_ordvec_rows:
                bitmap = SignBitmap(self._dim)
                quantizer = RankQuant(self._dim, 4)
                bitmap.add(self._bank)
                quantizer.add(self._bank)
                self._bitmap = bitmap
                self._quantizer = quantizer
            else:
                self._bitmap = None
                self._quantizer = None

    def search(
        self,
        query_vector: Sequence[float],
        k: int = 5,
        *,
        cortisol: float = 0.10,
        min_score: float = 0.0,
    ) -> list[VectorHit]:
        """Search for the top-k most similar vectors, modulated by biological cortisol."""
        total = len(self._ids)
        if total == 0 or k <= 0:
            return []

        clamped_cort = max(0.0, min(1.0, float(cortisol)))
        effective_k = (
            max(1, int(round(k * (1.0 - clamped_cort * 0.5))))
            if clamped_cort > 0.4
            else k
        )
        effective_k = min(effective_k, total)
        effective_min = max(min_score, (clamped_cort - 0.4) * 0.35) if clamped_cort > 0.4 else min_score

        padded_q = _pad_to_64(query_vector)
        if len(padded_q) != self._dim:
            raise ValueError(f"Query vector dimension {len(padded_q)} does not match index dimension {self._dim}.")

        hits: list[VectorHit] = []
        if self.uses_ordvec:
            q_arr = np.ascontiguousarray(padded_q, dtype=np.float32)
            coarse_k = min(effective_k * 8, total)
            candidates = np.ascontiguousarray(
                self._bitmap.top_m_candidates(q_arr, coarse_k).astype(np.uint32)
            )
            scores, indices = self._quantizer.search_asymmetric_subset(q_arr, candidates, effective_k)
            for idx, score in zip(indices, scores):
                i = int(idx)
                s = float(score)
                if 0 <= i < total and s >= effective_min:
                    hits.append(VectorHit(self._ids[i], s, self._payloads[i], "ordvec"))
            if hits:
                hits.sort(key=lambda h: h.score, reverse=True)
                return hits[:effective_k]

        if np is not None and self._bank is not None:
            q_arr = np.ascontiguousarray(padded_q, dtype=np.float32)
            norm_q = float(np.linalg.norm(q_arr))
            if norm_q <= 1e-12:
                return []
            norms = np.linalg.norm(self._bank, axis=1)
            valid = norms > 1e-12
            scores_arr = np.zeros(total, dtype=np.float32)
            scores_arr[valid] = np.dot(self._bank[valid], q_arr) / (norms[valid] * norm_q)
            order = np.argsort(scores_arr)[::-1][:effective_k]
            for idx in order:
                i = int(idx)
                s = float(scores_arr[i])
                if s >= effective_min:
                    hits.append(VectorHit(self._ids[i], s, self._payloads[i], "cosine"))
            return hits

        scored = [
            (_cosine_python(padded_q, vec), i)
            for i, vec in enumerate(self._raw_vectors)
        ]
        scored.sort(key=lambda pair: pair[0], reverse=True)
        for s, i in scored[:effective_k]:
            if s >= effective_min:
                hits.append(VectorHit(self._ids[i], float(s), self._payloads[i], "cosine"))
        return hits


def semantic_rank_texts(
    query: str,
    items: Sequence[tuple[str, str]],
    *,
    embedder: OllamaEmbedder | None = None,
    k: int = 6,
    cortisol: float = 0.10,
    min_score: float = 0.35,
) -> dict[str, float]:
    """Rank ``(item_id, text)`` pairs semantically against ``query``.

    Returns ``{item_id: score}`` or ``{}`` cleanly when embeddings are offline/unavailable.
    """
    if not query.strip() or not items:
        return {}
    active_embedder = embedder or OllamaEmbedder()
    texts = [query, *(text for _, text in items)]
    vectors = active_embedder.embed_batch(texts)
    if not vectors or len(vectors) != len(texts):
        return {}

    query_vec, item_vecs = vectors[0], vectors[1:]
    index = VectorIndex()
    index.add_batch([(item_id, vec, None) for (item_id, _), vec in zip(items, item_vecs)])
    hits = index.search(query_vec, k=k, cortisol=cortisol, min_score=min_score)
    return {hit.item_id: hit.score for hit in hits}
