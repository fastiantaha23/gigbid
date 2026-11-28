"""V0 baseline: fixed 400-char chunks, top-k cosine on the whole job post."""
from rag.corpus import Corpus, aggregate
from rag.variants.base import job_query, top

NAME = "v0_naive"


def retrieve(corpus: Corpus, job: dict, k: int = 10) -> list[dict]:
    return top(aggregate(corpus.fixed, corpus.vec_fixed.scores(job_query(job))), k)
