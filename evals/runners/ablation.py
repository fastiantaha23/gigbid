"""Ablate the shipped retrieval pipeline (V10) one component at a time, per persona and job kind.
Also checks refusal: on 'foreign' jobs (skills the persona lacks) the right answer is no evidence.

Run: python -m evals.runners.ablation
"""
from __future__ import annotations

from evals.runners.common import dev_set, mean, write
from evals.runners.rag_eval import metrics


def main() -> None:
    from rag.corpus import get_corpus
    from rag.variants import v10_graded as v10
    from evals.runners.rag_eval import perturb
    data = dev_set()
    gold_jobs = [d for d in data if d["gold"]["relevant_evidence"]]
    foreign = [d for d in data if d["gold"]["kind"] == "foreign"]
    configs = {"shipped: v5 + grading": {"base": ["v5_multivector"]}, "-grading (v5 alone)": {"base": ["v5_multivector"], "grading": False},
               "swap base -> v9 graph": {"base": ["v9_skill_graph"]}, "swap base -> v6 contextual": {"base": ["v6_contextual"]},
               "add v9 to base (v5+v9)": {"base": ["v5_multivector", "v9_skill_graph"]}, "swap base -> v0 naive": {"base": ["v0_naive"]}}
    out = {}
    for name, off in configs.items():
        v10.OPTS.update({"base": None, "grading": True, **off})
        rows = []
        for d in gold_jobs:
            hits = v10.retrieve(get_corpus(d["gold"]["persona"]), d["job"], 10)
            hp = v10.retrieve(get_corpus(d["gold"]["persona"]), perturb(d["job"]), 10)
            rows.append({**metrics([h["id"] for h in hits], set(d["gold"]["relevant_evidence"])), "persona": d["gold"]["persona"], "kind": d["gold"]["kind"],
                         "recall@5_perturbed": metrics([h["id"] for h in hp], set(d["gold"]["relevant_evidence"]))["recall@5"]})
        refused = [not v10.retrieve(get_corpus(d["gold"]["persona"]), d["job"], 10) for d in foreign]
        out[name] = {"recall@5": mean([r["recall@5"] for r in rows]), "recall@5_perturbed": mean([r["recall@5_perturbed"] for r in rows]), "mrr": mean([r["mrr"] for r in rows]), "ndcg@10": mean([r["ndcg@10"] for r in rows]),
                     "refusal_rate_on_foreign_jobs": mean([float(x) for x in refused]),
                     "by_persona": {p: mean([r["recall@5"] for r in rows if r["persona"] == p]) for p in ("ai_ml", "fullstack", "data_analyst")},
                     "by_kind": {k: mean([r["recall@5"] for r in rows if r["kind"] == k]) for k in sorted({r["kind"] for r in rows})}}
        print(name, out[name]["recall@5"], out[name]["recall@5_perturbed"], out[name]["refusal_rate_on_foreign_jobs"], flush=True)
    v10.OPTS.update({"base": None, "grading": True})
    write("ablation", {"pipeline": "v10_graded", "n_gold_jobs": len(gold_jobs), "n_foreign_jobs": len(foreign), "results": out})


if __name__ == "__main__":
    main()
