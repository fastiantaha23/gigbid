"""V3 cross-encoder reranking of the V2 hybrid candidate pool (25 items)."""
from rag.corpus import Corpus
from rag.index.embeddings import reranker
from rag.variants.base import job_query, rrf, sigmoid, top
from rag.variants.v2_hybrid import hybrid_lists

NAME = "v3_rerank"


def rerank(corpus: Corpus, query: str, ids: list[str]) -> dict[str, float]:
    rr = reranker()
    scores = rr.score(query, [corpus.item_text(i)[:1200] for i in ids])
    squash = rr.name != "lexical-coverage"  # cross-encoder returns logits
    return {i: (sigmoid(s) if squash else s) for i, s in zip(ids, scores)}


def retrieve(corpus: Corpus, job: dict, k: int = 10) -> list[dict]:
    q = job_query(job)
    pool = [i for i, _ in sorted(rrf(hybrid_lists(corpus, q)).items(), key=lambda x: -x[1])[:25]]
    return top(rerank(corpus, q, pool), k)
