"""V1 requirement decomposition: one dense retrieval per extracted requirement, merged with RRF."""
from rag.corpus import Corpus, aggregate
from rag.variants.base import job_query, ranked, requirements, rrf, top

NAME = "v1_decompose"


def retrieve(corpus: Corpus, job: dict, k: int = 10) -> list[dict]:
    reqs = requirements(job) or [job_query(job)]
    mat = corpus.vec_struct.scores_many(reqs)
    lists = [ranked(aggregate(corpus.structural, row))[:20] for row in mat]
    return top(rrf(lists), k)
