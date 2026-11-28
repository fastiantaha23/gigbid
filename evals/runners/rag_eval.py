"""R&D question B: compare retrieval variants V0..V9 on the dev set.

Metrics per variant (overall, per persona, per job kind): evidence Recall@5, MRR, nDCG@10,
p50/p95 retrieval latency. Gold = the evidence items of the project(s) a job was generated
from. Recall@5 = |gold ∩ top5| / min(5, |gold|).

Run: python -m evals.runners.rag_eval [--variants v0_naive,v8_corrective] [--smoke]
Writes evals/results/rag_variants.json and rag_variants.csv.
"""
from __future__ import annotations

import argparse
import csv
import math
import time
from collections import defaultdict

from evals.runners.common import RESULTS, dev_set, mean, pct, write


def metrics(ranked: list[str], gold: set[str]) -> dict:
    top5 = ranked[:5]
    rec = len(gold & set(top5)) / min(5, len(gold))
    rr = next((1 / (i + 1) for i, x in enumerate(ranked) if x in gold), 0.0)
    dcg = sum(1 / math.log2(i + 2) for i, x in enumerate(ranked[:10]) if x in gold)
    idcg = sum(1 / math.log2(i + 2) for i in range(min(10, len(gold))))
    return {"recall@5": rec, "mrr": rr, "ndcg@10": dcg / idcg if idcg else 0.0}


SYNONYMS = {"scikit-learn": "sklearn", "PostgreSQL": "Postgres DB", "Postgres": "PostgreSQL", "Next.js": "NextJS", "Node.js": "NodeJS",
            "TypeScript": "TS", "JavaScript": "JS", "Power BI": "PowerBI", "time series": "timeseries", "computer vision": "CV/vision",
            "classification": "classifier", "RAG": "retrieval-augmented generation", "LLM": "large language model", "A/B testing": "split testing",
            "data modeling": "data modelling", "Excel": "spreadsheets", "Docker": "containers", "Tableau": "Tableau dashboards",
            "model evaluation": "evaluating models", "cohort analysis": "cohorts", "SQL": "sql queries", "Python": "python3"}


def perturb(job: dict) -> dict:
    """Robustness check: clients rarely spell tools exactly like the portfolio does."""
    import re as _re
    j = dict(job)
    j["required_skills"] = [SYNONYMS.get(s, s.lower()) for s in job.get("required_skills", [])]
    d = job.get("description", "")
    for a, b in SYNONYMS.items():
        d = _re.sub(r"(?<![\w])" + _re.escape(a) + r"(?![\w])", b, d)
    j["description"] = d
    return j


def run(variants: list[str], smoke: bool = False, perturbed: bool = False) -> dict:
    from rag.corpus import get_corpus
    from rag.index.embeddings import embedder, reranker
    from rag.retriever import variant
    jobs = [d for d in dev_set(smoke=smoke) if d["gold"]["relevant_evidence"]]
    out: dict = {"n_jobs": len(jobs), "embedder": embedder().name, "reranker": reranker().name, "variants": {}}
    for p in ("ai_ml", "fullstack", "data_analyst"):  # warm indexes outside the timed loop
        c = get_corpus(p)
        _ = c.vec_fixed, c.vec_struct, c.vec_ctx, c.bm25_struct, c.bm25_ctx
    for v in variants:
        mod = variant(v)
        rows, lat = [], []
        for d in jobs:
            corpus = get_corpus(d["gold"]["persona"])
            t = time.perf_counter()
            hits = mod.retrieve(corpus, perturb(d["job"]) if perturbed else d["job"], 10)
            lat.append(time.perf_counter() - t)
            m = metrics([h["id"] for h in hits], set(d["gold"]["relevant_evidence"]))
            rows.append({**m, "persona": d["gold"]["persona"], "kind": d["gold"]["kind"]})
        agg = lambda rs: {k: mean([r[k] for r in rs]) for k in ("recall@5", "mrr", "ndcg@10")} | {"n": len(rs)}  # noqa: E731
        by_p, by_k = defaultdict(list), defaultdict(list)
        for r in rows:
            by_p[r["persona"]].append(r)
            by_k[r["kind"]].append(r)
        out["variants"][v] = {"overall": agg(rows), "by_persona": {k: agg(x) for k, x in by_p.items()},
                              "by_kind": {k: agg(x) for k, x in by_k.items()},
                              "latency_s": {"p50": pct(lat, 0.5), "p95": pct(lat, 0.95)}}
        print(f"{v:16s} R@5={out['variants'][v]['overall']['recall@5']} MRR={out['variants'][v]['overall']['mrr']} "
              f"nDCG={out['variants'][v]['overall']['ndcg@10']} p95={out['variants'][v]['latency_s']['p95']}s", flush=True)
    if hasattr(embedder(), "flush"):
        embedder().flush()
    return out


def main() -> None:
    from rag.retriever import VARIANTS
    ap = argparse.ArgumentParser()
    ap.add_argument("--variants", default=",".join(VARIANTS))
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--perturbed", action="store_true", help="paraphrase skill names (robustness)")
    a = ap.parse_args()
    res = run(a.variants.split(","), a.smoke, a.perturbed)
    res["perturbed"] = a.perturbed
    name = ("rag_variants_smoke" if a.smoke else "rag_variants") + ("_perturbed" if a.perturbed else "")
    write(name, res)
    with (RESULTS / f"{name}.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["variant", "recall@5", "mrr", "ndcg@10", "p50_s", "p95_s"])
        for v, r in res["variants"].items():
            w.writerow([v, r["overall"]["recall@5"], r["overall"]["mrr"], r["overall"]["ndcg@10"], r["latency_s"]["p50"], r["latency_s"]["p95"]])


if __name__ == "__main__":
    main()
