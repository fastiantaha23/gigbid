"""In-process cosine vector index over normalised embeddings (numpy).

Chosen over a separate vector DB for the deployed open profile because each tenant's
corpus is < 5k chunks and a brute-force matmul is ~1 ms; see docs/adr/0002-vector-store.md.
Embeddings are cached on disk (data/processed/emb_cache) and that volume is the "vector store"
service in docker compose.
"""
from __future__ import annotations

import numpy as np

from rag.index.embeddings import embedder


class VectorIndex:
    def __init__(self, texts: list[str]) -> None:
        self.emb = embedder()
        self.m = self.emb.embed(texts) if texts else np.zeros((0, 8), np.float32)

    def add(self, texts: list[str]) -> None:
        v = self.emb.embed(texts)
        self.m = v if self.m.shape[0] == 0 else np.vstack([self.m, v])

    def scores(self, query: str) -> np.ndarray:
        q = self.emb.embed([query])[0]
        return self.m @ q

    def scores_many(self, queries: list[str]) -> np.ndarray:
        return self.emb.embed(queries) @ self.m.T
