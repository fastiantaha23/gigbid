"""V8 corrective RAG: per-requirement hybrid retrieval on contextual chunks, cross-encoder
grading, re-query with skill-graph expansion when evidence is weak, and refusal (no evidence,
so no claim) when nothing clears the threshold. The same loop runs as LangGraph nodes inside
the Fit Matcher (agent/nodes/fit_matcher.py) so its grade/re-query steps are traced."""
from __future__ import annotations

import re

from agent import settings
from rag.corpus import Corpus
from rag.variants.base import job_query, requirements, rrf, top
from rag.variants.v2_hybrid import hybrid_lists
from rag.variants.v3_rerank import rerank

NAME = "v8_corrective"


def expand(corpus: Corpus, req: str) -> str:
    projs = corpus.graph.projects_for([req])[:2]
    extra = {s for p, _ in projs for it in corpus.evidence if it.get("project") == p for s in it.get("skills", [])}
    return req + " " + " ".join(sorted(extra))[:200]


def grade(corpus: Corpus, req: str, ids: list[str]) -> dict[str, float]:
    """Evidence grader: cross-encoder relevance, raised to 0.6 when the item names a skill/tool
    that the requirement names exactly (the cross-encoder is weak on bare tool names).

    Optimisation (E5): the exact-skill check runs first; the cross-encoder only scores items the
    lexical check could not already prove (GRADE_LEXICAL_FIRST=0 restores the old behaviour)."""
    import os
    low = req.lower()
    named = [s for s in corpus.skills if re.search(r"(?<![\w])" + re.escape(s.lower()) + r"(?![\w])", low)]
    lex: dict[str, float] = {}
    for i in ids:
        it = corpus.items[i]
        hay = (it["text"] + " " + " ".join(it.get("skills", []))).lower()
        lex[i] = 0.6 if named and any(n.lower() in hay for n in named) else 0.0
    if os.getenv("GRADE_LEXICAL_FIRST", "1") == "1":
        need = [i for i in ids if lex[i] == 0.0]
    else:
        need = list(ids)
    ce = rerank(corpus, req, need) if need else {}
    return {i: max(ce.get(i, 0.0), lex[i]) for i in ids}


def per_requirement(corpus: Corpus, req: str, threshold: float) -> tuple[dict[str, float], bool, bool]:
    """Returns (scores, requeried, refused)."""
    pool = [i for i, _ in sorted(rrf(hybrid_lists(corpus, req, contextual=True, n=12)).items(), key=lambda x: -x[1])[:12]]
    graded = grade(corpus, req, pool)
    best = max(graded.values(), default=0.0)
    requeried = False
    if best < threshold:
        requeried = True
        q2 = expand(corpus, req)
        pool2 = [i for i, _ in sorted(rrf(hybrid_lists(corpus, q2, contextual=True, n=12)).items(), key=lambda x: -x[1])[:12]]
        graded = {**graded, **grade(corpus, req, pool2)}
        best = max(graded.values(), default=0.0)
    if best < threshold:
        return {}, requeried, True
    return {i: s for i, s in graded.items() if s >= threshold * 0.5}, requeried, False


def retrieve_with_meta(corpus: Corpus, job: dict, k: int = 10) -> tuple[list[dict], dict]:
    threshold = float(settings.get("rag.min_evidence_score", 0.3))
    reqs = requirements(job) or [job_query(job)]
    lists, meta = [], {"requirements": {}, "requeried": 0, "refused": 0}
    for r in reqs:
        scores, rq, refused = per_requirement(corpus, r, threshold)
        meta["requirements"][r] = [i for i, _ in sorted(scores.items(), key=lambda x: -x[1])[:3]]
        meta["requeried"] += int(rq)
        meta["refused"] += int(refused)
        if scores:
            lists.append([i for i, _ in sorted(scores.items(), key=lambda x: -x[1])])
    fused = rrf(lists)
    # also fuse the whole-post hybrid view so project-level context is not lost
    whole = rrf(hybrid_lists(corpus, job_query(job), contextual=True))
    for i, s in whole.items():
        if i in fused:
            fused[i] += s
    return top(fused, k), meta


def retrieve(corpus: Corpus, job: dict, k: int = 10) -> list[dict]:
    return retrieve_with_meta(corpus, job, k)[0]
