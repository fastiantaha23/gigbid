"""V9 skill graph (GraphRAG-lite): skills -> projects (+industry, +outcomes) -> evidence items.
Answers "have I done X for a client in Y industry?" directly via SkillGraph.have_i_done."""
from rag.corpus import Corpus
from rag.variants.base import top

NAME = "v9_skill_graph"


def retrieve(corpus: Corpus, job: dict, k: int = 10) -> list[dict]:
    projs = corpus.graph.projects_for(job.get("required_skills", []), job.get("client_industry"))
    order = {"case_study": 0, "readme": 1, "code": 2, "review": 3}
    out = {}
    for p, s in projs[:4]:
        members = sorted((it for it in corpus.evidence if it.get("project") == p), key=lambda it: order.get(it["type"], 9))
        for j, it in enumerate(members):
            out[it["id"]] = s - 0.01 * j
    return top(out, k)
