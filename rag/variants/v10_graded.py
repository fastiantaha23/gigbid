"""V10 (shipped): candidates from the base variant(s) chosen by evaluation, fused by RRF, then
the corrective grader from V8 (cross-encoder + exact-skill match) drops weak items and refuses
when nothing clears rag.min_evidence_score.

Base variants come from config (rag.base_variants). The dev-set comparison picked
v5_multivector: near-best Recall@5 on clean posts and the only top variant that did not drop
when clients paraphrase tool names (evals/results/rag_variants*.json). Grading is what lets the
Fit Matcher say "no evidence" so skip decisions and claim verification stay honest
(evals/results/ablation.json).
"""
from __future__ import annotations

import importlib

from agent import settings
from rag.corpus import Corpus
from rag.variants.base import rrf, top
from rag.variants.v8_corrective import grade

NAME = "v10_graded"
OPTS: dict = {"base": None, "grading": True}


def bases() -> list[str]:
    return OPTS["base"] or settings.get("rag.base_variants", ["v5_multivector"])


def retrieve_with_meta(corpus: Corpus, job: dict, k: int = 10) -> tuple[list[dict], dict]:
    lists = [[h["id"] for h in importlib.import_module(f"rag.variants.{b}").retrieve(corpus, job, 12)] for b in bases()]
    fused = rrf(lists)
    meta = {"refused": False, "bases": bases()}
    if OPTS["grading"] and fused:
        threshold = float(settings.get("rag.min_evidence_score", 0.3))
        query = (job.get("title", "") + ". " + " ".join(job.get("required_skills", []))).strip(". ")
        pool = [i for i, _ in sorted(fused.items(), key=lambda x: -x[1])[:10]]
        g = grade(corpus, query, pool)
        if max(g.values(), default=0.0) < threshold:
            meta["refused"] = True
            return [], meta
        fused = {i: s for i, s in fused.items() if i not in g or g[i] >= threshold * 0.5}
    return top(fused, k), meta


def retrieve(corpus: Corpus, job: dict, k: int = 10) -> list[dict]:
    return retrieve_with_meta(corpus, job, k)[0]
