"""V2 hybrid: BM25 + dense on structural chunks, fused with reciprocal rank fusion."""
from rag.corpus import Corpus, aggregate
from rag.variants.base import job_query, ranked, rrf, top

NAME = "v2_hybrid"


def hybrid_lists(corpus: Corpus, query: str, contextual: bool = False, n: int = 30) -> list[list[str]]:
    table = corpus.contextual if contextual else corpus.structural
    vec = corpus.vec_ctx if contextual else corpus.vec_struct
    bm = corpus.bm25_ctx if contextual else corpus.bm25_struct
    return [ranked(aggregate(table, vec.scores(query)))[:n], ranked(aggregate(table, bm.scores(query)))[:n]]


def retrieve(corpus: Corpus, job: dict, k: int = 10) -> list[dict]:
    return top(rrf(hybrid_lists(corpus, job_query(job))), k)
