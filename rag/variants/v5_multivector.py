"""V5 multi-vector items: summary (case study), README and code chunks are indexed separately
and scored independently; a project's score combines its best views, and the project is
returned as one unit (all of its evidence items)."""
from collections import defaultdict

from rag.corpus import Corpus, aggregate
from rag.variants.base import job_query, rrf, top

NAME = "v5_multivector"


def retrieve(corpus: Corpus, job: dict, k: int = 10) -> list[dict]:
    q = job_query(job)
    fused = rrf([[i for i, _ in sorted(aggregate(corpus.structural, corpus.vec_struct.scores(q)).items(), key=lambda x: -x[1])],
                 [i for i, _ in sorted(aggregate(corpus.structural, corpus.bm25_struct.scores(q)).items(), key=lambda x: -x[1])]])
    views: dict[str, dict[str, float]] = defaultdict(dict)
    loose: dict[str, float] = {}
    for iid, s in fused.items():
        it = corpus.items[iid]
        if it.get("project"):
            views[it["project"]][it["type"]] = max(s, views[it["project"]].get(it["type"], 0))
        else:
            loose[iid] = s
    proj_score = {p: max(v.values()) + 0.5 * sum(sorted(v.values())[:-1]) / max(1, len(v) - 1) for p, v in views.items()}
    order = {"case_study": 0, "readme": 1, "code": 2, "review": 3}
    out: dict[str, float] = dict(loose)
    for p, s in proj_score.items():
        members = sorted((it for it in corpus.evidence if it.get("project") == p), key=lambda it: order.get(it["type"], 9))
        for j, it in enumerate(members):
            out[it["id"]] = s - 1e-4 * j
    return top(out, k)
