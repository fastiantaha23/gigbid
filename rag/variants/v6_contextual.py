"""V6 contextual retrieval: a context line (persona, type, project, industry, skills) is
prepended to every chunk before embedding and BM25 indexing; hybrid RRF on top."""
from rag.corpus import Corpus
from rag.variants.base import job_query, rrf, top
from rag.variants.v2_hybrid import hybrid_lists

NAME = "v6_contextual"


def retrieve(corpus: Corpus, job: dict, k: int = 10) -> list[dict]:
    return top(rrf(hybrid_lists(corpus, job_query(job), contextual=True)), k)
