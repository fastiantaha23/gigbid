"""V4 outcome-aware ranking: V3 scores boosted by the reply/win rate of past proposals that
used the same project as evidence (learning from what actually worked)."""
from rag.corpus import Corpus
from rag.variants.base import job_query, rrf, top
from rag.variants.v2_hybrid import hybrid_lists
from rag.variants.v3_rerank import rerank

NAME = "v4_outcome"
BOOST = 0.25


def retrieve(corpus: Corpus, job: dict, k: int = 10) -> list[dict]:
    q = job_query(job)
    pool = [i for i, _ in sorted(rrf(hybrid_lists(corpus, q)).items(), key=lambda x: -x[1])[:25]]
    base = rerank(corpus, q, pool)
    mx = max(base.values()) if base else 1.0
    out = {}
    for i, s in base.items():
        proj = corpus.items[i].get("project")
        out[i] = s / (mx or 1.0) + BOOST * corpus.project_success.get(proj, 0.0)
    return top(out, k)
