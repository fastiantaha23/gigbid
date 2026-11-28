"""Per-persona corpus with all indexes the variants need (built lazily, cached)."""
from __future__ import annotations

import re
import threading
from collections import defaultdict
from functools import cached_property

import numpy as np

from rag.index.bm25 import BM25Index
from rag.index.graph import SkillGraph
from rag.index.vector import VectorIndex
from rag.ingest.loaders import context_line, fixed_chunks, load_persona, structural_chunks

EVIDENCE_TYPES = {"cv", "case_study", "readme", "code", "review"}


class Corpus:
    def __init__(self, persona: str) -> None:
        self.persona = persona
        data = load_persona(persona)
        self.profile = {k: v for k, v in data.items() if k != "items"}
        self.items = {it["id"]: it for it in data["items"]}
        self.evidence = [it for it in data["items"] if it["type"] in EVIDENCE_TYPES]
        self.proposals = [it for it in data["items"] if it["type"] == "past_proposal"]
        # project -> reply/won rate from labelled past proposals (outcome memory seed)
        stats: dict[str, list[int]] = defaultdict(lambda: [0, 0])
        for p in self.proposals:
            stats[p["project"]][1] += 1
            stats[p["project"]][0] += 1 if p["outcome"] in ("won", "replied") else 0
        self.project_success = {k: v[0] / v[1] for k, v in stats.items()}

    # --- chunk tables: (item_id, text) ---------------------------------------
    @cached_property
    def fixed(self) -> list[tuple[str, str]]:
        return [(it["id"], c) for it in self.evidence for c in fixed_chunks(it["text"])]

    @cached_property
    def structural(self) -> list[tuple[str, str]]:
        return [(it["id"], c) for it in self.evidence for c in structural_chunks(it)]

    @cached_property
    def contextual(self) -> list[tuple[str, str]]:
        return [(it["id"], context_line(it) + " " + c) for it in self.evidence for c in structural_chunks(it)]

    def _vi(self, table: str) -> VectorIndex:
        vi = VectorIndex([t for _, t in getattr(self, table)])
        if hasattr(vi.emb, "flush"):
            vi.emb.flush()  # persist new embeddings so restarts are warm
        return vi

    @cached_property
    def vec_fixed(self) -> VectorIndex:
        return self._vi("fixed")

    @cached_property
    def vec_struct(self) -> VectorIndex:
        return self._vi("structural")

    @cached_property
    def vec_ctx(self) -> VectorIndex:
        return self._vi("contextual")

    @cached_property
    def bm25_struct(self) -> BM25Index:
        return BM25Index([t for _, t in self.structural])

    @cached_property
    def bm25_ctx(self) -> BM25Index:
        return BM25Index([t for _, t in self.contextual])

    @cached_property
    def graph(self) -> SkillGraph:
        return SkillGraph(list(self.items.values()))

    @cached_property
    def skills(self) -> list[str]:
        return sorted({s for it in self.evidence for s in it.get("skills", [])})

    def item_text(self, item_id: str) -> str:
        it = self.items[item_id]
        return f"{it['title']}. {it['text']}"

    def snippet(self, item_id: str, n: int = 220) -> str:
        return re.sub(r"\s+", " ", self.items[item_id]["text"])[:n]

    def add_item(self, item: dict) -> None:
        """Incremental re-index: drop cached indexes; embeddings of unchanged chunks come from the disk cache."""
        self.items[item["id"]] = item
        if item["type"] in EVIDENCE_TYPES:
            self.evidence.append(item)
        for attr in ("fixed", "structural", "contextual", "vec_fixed", "vec_struct", "vec_ctx", "bm25_struct", "bm25_ctx", "graph", "skills"):
            self.__dict__.pop(attr, None)


_cache: dict[str, Corpus] = {}
_lock = threading.Lock()


def get_corpus(persona: str) -> Corpus:
    with _lock:
        if persona not in _cache:
            _cache[persona] = Corpus(persona)
        return _cache[persona]


def reset_corpus(persona: str | None = None) -> None:
    with _lock:
        if persona:
            _cache.pop(persona, None)
        else:
            _cache.clear()


def aggregate(table: list[tuple[str, str]], scores: np.ndarray) -> dict[str, float]:
    """Chunk scores -> item scores (max)."""
    out: dict[str, float] = {}
    for (iid, _), s in zip(table, scores):
        s = float(s)
        if s > out.get(iid, -1e9):
            out[iid] = s
    return out
