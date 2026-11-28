"""Signature extension X2: proposal experiments.

Two proposal strategies, same jobs, same evidence, same price:
  A  evidence-led  - opens with the client's problem + one evidenced result (shipped writer)
  B  plan-led      - opens with the delivery plan, evidence follows
Each strategy is submitted from its own GigSim freelancer account; simulated clients decide.
Significance: two-proportion z-test on reply rate (two-sided), plus a 95% CI on the difference.

Run: python -m evals.runners.ab_test   (GigSim on GIGSIM_BASE_URL, default :8082)
"""
from __future__ import annotations

import asyncio
import math
import os

os.environ.setdefault("GIGSIM_BASE_URL", "http://127.0.0.1:8082")

from evals.runners.common import dev_set, reset_gigsim, use_eval_db, write  # noqa: E402


def plan_led(letter: str) -> str:
    pars = letter.split("\n\n")
    if len(pars) < 3:
        return letter
    return "\n\n".join([pars[-1], pars[0], *pars[1:-1]])


def z_test(r1: int, n1: int, r2: int, n2: int) -> dict:
    p1, p2 = r1 / n1, r2 / n2
    p = (r1 + r2) / (n1 + n2)
    se = math.sqrt(p * (1 - p) * (1 / n1 + 1 / n2)) or 1e-9
    z = (p1 - p2) / se
    pval = math.erfc(abs(z) / math.sqrt(2))
    se_d = math.sqrt(p1 * (1 - p1) / n1 + p2 * (1 - p2) / n2)
    return {"p_a": round(p1, 4), "p_b": round(p2, 4), "diff": round(p1 - p2, 4), "z": round(z, 3), "p_value": round(pval, 4),
            "ci95": [round(p1 - p2 - 1.96 * se_d, 4), round(p1 - p2 + 1.96 * se_d, 4)], "significant_at_0.05": pval < 0.05}


async def run() -> dict:
    from agent.mcp_client import call_tool
    from agent.nodes.pricing import offline as price_rule
    from agent.nodes.writer import offline as write_rule
    from rag.corpus import get_corpus
    from rag.retriever import retrieve
    jobs = [d for d in dev_set() if d["gold"]["bid"]]
    res = {"A": [], "B": []}
    for d in jobs:
        persona = d["gold"]["persona"]
        job = await call_tool("single_agent", "get_job", {"user_id": "ab", "job_id": d["job"]["job_id"]})
        corpus = get_corpus(persona)
        ev = [{"id": h["id"], **corpus.items[h["id"]]} for h in retrieve(persona, job, 8)]
        if not ev:
            continue
        ev.sort(key=lambda e: {"case_study": 0, "review": 1, "readme": 2, "code": 3}.get(e["type"], 4))
        stats = await call_tool("single_agent", "get_pricing_stats", {"user_id": "ab", "category": job.get("category") or job["title"]})
        q = price_rule({"job": job, "stats": stats, "profile": corpus.profile, "fit_score": 1.0, "policy": {}})
        base = write_rule({"job": job, "evidence_full": ev, "price": q.model_dump(), "critique_obj": None, "style": [], "revision": 0}).cover_letter
        for arm, text in (("A", base), ("B", plan_led(base))):
            tenant = f"ab-{arm}-{persona}"
            dr = await call_tool("single_agent", "create_proposal_draft", {"user_id": tenant, "job_id": job["job_id"], "cover_letter": text,
                                                                           "bid_amount": q.amount, "idempotency_key": f"ab-{arm}-{job['job_id']}"})
            sub = await call_tool("single_agent", "submit_proposal", {"user_id": tenant, "proposal_id": dr["proposal_id"],
                                                                       "idempotency_key": f"ab-{arm}-{job['job_id']}-s"})
            res[arm].append({"job_id": job["job_id"], "persona": persona, "replied": bool(sub["outcome"]["replied"]), "hired": bool(sub["outcome"]["hired"])})
    a, b = res["A"], res["B"]
    out = {"n_jobs": len(a), "reply": z_test(sum(x["replied"] for x in a), len(a), sum(x["replied"] for x in b), len(b)),
           "hire": z_test(sum(x["hired"] for x in a), len(a), sum(x["hired"] for x in b), len(b)),
           "by_persona": {p: {"A_reply": round(sum(x["replied"] for x in a if x["persona"] == p) / max(1, sum(x["persona"] == p for x in a)), 3),
                              "B_reply": round(sum(x["replied"] for x in b if x["persona"] == p) / max(1, sum(x["persona"] == p for x in b)), 3)}
                          for p in ("ai_ml", "fullstack", "data_analyst")}}
    return out


def main() -> None:
    use_eval_db("ab")
    reset_gigsim()
    out = asyncio.run(run())
    write("ab_test", {"strategies": {"A": "evidence-led opening (shipped)", "B": "plan-led opening"}, **out})
    print(out["reply"], out["hire"])


if __name__ == "__main__":
    main()
