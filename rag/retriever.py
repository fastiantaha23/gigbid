"""Retriever factory: the variant is chosen by config (rag.shipped_variant), never in code."""
from __future__ import annotations

import importlib

from agent import settings
from rag.corpus import get_corpus

VARIANTS = ["v0_naive", "v1_decompose", "v2_hybrid", "v3_rerank", "v4_outcome", "v5_multivector",
            "v6_contextual", "v7_hyde", "v8_corrective", "v9_skill_graph", "v10_graded"]


def variant(name: str | None = None):
    return importlib.import_module(f"rag.variants.{name or settings.get('rag.shipped_variant', 'v8_corrective')}")


def retrieve(persona: str, job: dict, k: int = 10, name: str | None = None) -> list[dict]:
    return variant(name).retrieve(get_corpus(persona), job, k)


def search_evidence(persona: str, requirement: str, k: int = 5, filters: dict | None = None,
                    name: str | None = None) -> list[dict]:
    """Single-requirement search used by the Portfolio MCP tool."""
    corpus = get_corpus(persona)
    job = {"title": requirement, "description": requirement, "required_skills": []}
    hits = variant(name).retrieve(corpus, job, k * 3)
    out = []
    for h in hits:
        it = corpus.items[h["id"]]
        if filters:
            if filters.get("type") and it["type"] not in ([filters["type"]] if isinstance(filters["type"], str) else filters["type"]):
                continue
            if filters.get("since") and (it.get("date") or "") < filters["since"]:
                continue
            if filters.get("industry") and it.get("client_industry") != filters["industry"]:
                continue
        out.append({"id": it["id"], "type": it["type"], "title": it["title"], "project": it.get("project"),
                    "snippet": corpus.snippet(it["id"]), "source": it["source"], "date": it.get("date"),
                    "outcome": it.get("outcome"), "score": h["score"]})
        if len(out) >= k:
            break
    return out
