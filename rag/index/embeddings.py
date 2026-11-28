"""Open embedding + reranker models on CPU, with a disk cache.

Backends (config models.embeddings_backend):
  fastembed -> BAAI/bge-small-en-v1.5 (ONNX, CPU) and cross-encoder ms-marco-MiniLM-L-6-v2
  hashing   -> dependency-free hashed char-n-gram vectors (used in CI / tiny containers)
"""
from __future__ import annotations

import hashlib
import re
import threading
from functools import lru_cache

import numpy as np

from agent import settings
from agent.settings import ROOT

CACHE = ROOT / "data" / "processed" / "emb_cache"
_lock = threading.Lock()


def _h(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8")).hexdigest()


class HashingEmbedder:
    name = "hashing-3gram-1024"
    dim = 1024

    def embed(self, texts: list[str]) -> np.ndarray:
        out = np.zeros((len(texts), self.dim), dtype=np.float32)
        for i, t in enumerate(texts):
            t = " " + re.sub(r"\s+", " ", t.lower()) + " "
            for w in re.findall(r"[a-z0-9+#.]+", t):
                out[i, int(_h("w" + w)[:8], 16) % self.dim] += 1.0
            for j in range(len(t) - 2):
                out[i, int(_h(t[j:j + 3])[:8], 16) % self.dim] += 0.3
        n = np.linalg.norm(out, axis=1, keepdims=True)
        return out / np.maximum(n, 1e-9)


class FastEmbedder:
    def __init__(self, model: str) -> None:
        from fastembed import TextEmbedding
        self.name = model
        self._m = TextEmbedding(model)
        self.dim = None
        self._mem: dict[str, np.ndarray] = {}
        CACHE.mkdir(parents=True, exist_ok=True)
        self._file = CACHE / (re.sub(r"\W", "_", model) + ".npz")
        if self._file.exists():
            d = np.load(self._file)
            self._mem = {k: d[k] for k in d.files}
        self._dirty = False

    def embed(self, texts: list[str]) -> np.ndarray:
        keys = [_h(t) for t in texts]
        missing = [(k, t) for k, t in zip(keys, texts) if k not in self._mem]
        if missing:
            with _lock:
                vecs = list(self._m.embed([t[:1500] for _, t in missing], batch_size=8))
                for (k, _), v in zip(missing, vecs):
                    self._mem[k] = np.asarray(v, dtype=np.float32)
                self._dirty = True
        arr = np.stack([self._mem[k] for k in keys]) if keys else np.zeros((0, 384), np.float32)
        n = np.linalg.norm(arr, axis=1, keepdims=True)
        return arr / np.maximum(n, 1e-9)

    def flush(self) -> None:
        if self._dirty:
            with _lock:
                np.savez(self._file, **self._mem)
                self._dirty = False


@lru_cache(maxsize=1)
def embedder():
    if settings.get("models.embeddings_backend", "fastembed") == "fastembed":
        try:
            return FastEmbedder(settings.get("models.embeddings"))
        except Exception:  # model download blocked -> degrade, recorded in results metadata
            pass
    return HashingEmbedder()


class LexicalReranker:
    """Fallback when the cross-encoder cannot load: query-term coverage weighted by IDF-ish length."""
    name = "lexical-coverage"

    def score(self, query: str, docs: list[str]) -> list[float]:
        qt = set(re.findall(r"[a-z0-9+#.]{2,}", query.lower()))
        return [len(qt & set(re.findall(r"[a-z0-9+#.]{2,}", d.lower()))) / (1 + len(qt)) for d in docs]


class CrossEncoderReranker:
    def __init__(self, model: str) -> None:
        from fastembed.rerank.cross_encoder import TextCrossEncoder
        self.name = model
        self._m = TextCrossEncoder(model)
        self._mem: dict[str, float] = {}

    def score(self, query: str, docs: list[str]) -> list[float]:
        keys = [_h(query + "\x00" + d) for d in docs]
        todo = [(k, d) for k, d in zip(keys, docs) if k not in self._mem]
        if todo:
            with _lock:
                for (k, _), s in zip(todo, self._m.rerank(query, [d[:1200] for _, d in todo], batch_size=8)):
                    self._mem[k] = float(s)
        return [self._mem[k] for k in keys]


@lru_cache(maxsize=1)
def reranker():
    if settings.get("models.embeddings_backend", "fastembed") == "fastembed":
        try:
            return CrossEncoderReranker(settings.get("models.reranker"))
        except Exception:
            pass
    return LexicalReranker()
