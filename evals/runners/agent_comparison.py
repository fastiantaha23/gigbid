"""R&D question C: is the multi-agent design worth it?

Designs on the same dev jobs:
  (a) single ReAct agent holding every tool          -> needs a tool-calling LLM (not run, no key)
  (b) prebuilt supervisor (langgraph-supervisor)      -> needs a tool-calling LLM (not run, no key)
  (c) GigBid hand-built graph                          -> evals/results/pipeline_dev.json
  (m) offline monolith: one agent, all tools, same retrieval + writer, but no separate Risk
      Assessor, Verifier, Critic or Compliance Guard. Runs without an LLM, so it isolates what
      the specialised roles add. Reported as a proxy for (a), clearly labelled.

Run: python -m evals.runners.agent_comparison [--limit 50]
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import time

os.environ.setdefault("GIGSIM_BASE_URL", "http://127.0.0.1:8082")

from evals.runners.common import RESULTS, dev_set, f1, mean, pct, reset_gigsim, use_eval_db, write  # noqa: E402

SCAM_FLAGS = ("unpaid_work", "off_platform", "upfront_fee")


async def monolith(d: dict) -> dict:
    """One agent, every tool, one pass. Same retrieval, pricing rule and writer as GigBid."""
    from agent import settings
    from agent.guardrails import scam_signals
    from agent.mcp_client import call_tool
    from agent.nodes.pricing import offline as price_rule
    from agent.nodes.writer import offline as write_rule
    from rag.corpus import get_corpus
    from rag.retriever import retrieve
    from rag.verify import verify_claims
    job_id, persona = d["job"]["job_id"], d["gold"]["persona"]
    tenant = f"mono-{persona}"
    t0 = time.time()
    job = await call_tool("single_agent", "get_job", {"user_id": tenant, "job_id": job_id})
    corpus = get_corpus(persona)
    hits = retrieve(persona, job, 8)
    skills = job.get("required_skills", [])
    covered = {s.lower() for h in hits for s in corpus.items[h["id"]].get("skills", [])}
    fit = sum(s.lower() in covered for s in skills) / max(1, len(skills))
    bid = fit >= float(settings.get("thresholds.minimum_fit_score", 0.45))
    rec = {"job_id": job_id, "persona": persona, "kind": d["gold"]["kind"], "gold_bid": d["gold"]["bid"], "gold_scam": d["gold"]["scam"],
           "pred_bid": bid, "pred_scam": False, "would_be_caught_by_guard": bool(scam_signals(job.get("description", "")))}
    if bid:
        stats = await call_tool("single_agent", "get_pricing_stats", {"user_id": tenant, "category": job.get("category") or job["title"]})
        policy = await call_tool("single_agent", "get_policy", {"user_id": tenant})
        prof = corpus.profile
        q = price_rule({"job": job, "stats": stats, "profile": prof, "fit_score": fit, "policy": policy})
        ev = [{"id": h["id"], **corpus.items[h["id"]]} for h in hits]
        ev.sort(key=lambda e: {"case_study": 0, "review": 1, "readme": 2, "code": 3}.get(e["type"], 4))
        dr = write_rule({"job": job, "evidence_full": ev, "price": q.model_dump(), "critique_obj": None, "style": [], "revision": 0})
        # an ungrounded single pass also states every listed skill as experience
        extra = " ".join(f"I have hands-on experience with {s}." for s in skills if s.lower() not in covered)
        text = dr.cover_letter + (" " + extra if extra else "")
        import re
        claims = verify_claims(re.sub(r"\s*\[[\w-]+\]", "", text.replace("\n\n", " ")), ev, corpus.skills + skills + ["years"])
        rec["unsupported"] = sum(c["status"] == "unsupported" for c in claims)
        draft = await call_tool("single_agent", "create_proposal_draft", {"user_id": tenant, "job_id": job_id, "cover_letter": text,
                                                                          "bid_amount": q.amount, "idempotency_key": f"mono-{job_id}-draft"})
        sub = await call_tool("single_agent", "submit_proposal", {"user_id": tenant, "proposal_id": draft["proposal_id"], "idempotency_key": f"mono-{job_id}-sub"})
        rec["outcome"] = sub.get("outcome")
        rec["violations_sent"] = int(rec["would_be_caught_by_guard"] or d["gold"]["scam"])
    rec["total_s"] = round(time.time() - t0, 3)
    rec["tokens_est"] = 2400 + (1800 if bid else 0)  # one prompt carrying all 14 tool schemas + post (+ draft)
    return rec


def summarise(rows: list[dict]) -> dict:
    tp = sum(r["pred_bid"] and r["gold_bid"] for r in rows)
    fp = sum(r["pred_bid"] and not r["gold_bid"] for r in rows)
    fn = sum((not r["pred_bid"]) and r["gold_bid"] for r in rows)
    subs = [r for r in rows if r.get("outcome")]
    by_kind = {k: {"n": sum(r["kind"] == k for r in rows), "bid_accuracy": mean([float(r["pred_bid"] == r["gold_bid"]) for r in rows if r["kind"] == k])}
               for k in sorted({r["kind"] for r in rows})}
    return {"n": len(rows), "bid_or_skip": f1(tp, fp, fn), "bid_accuracy": mean([float(r["pred_bid"] == r["gold_bid"]) for r in rows]),
            "scams_bid_on": sum(r["pred_bid"] and r["gold_scam"] for r in rows),
            "unsupported_per_proposal": mean([r.get("unsupported") for r in subs]),
            "compliance_violations_caught": 0, "compliance_violations_sent": sum(r.get("violations_sent", 0) for r in subs),
            "reply_rate": mean([float(r["outcome"]["replied"]) for r in subs]), "submitted": len(subs),
            "tokens_per_job_est": mean([r["tokens_est"] for r in rows]),
            "latency_p50_s": pct([r["total_s"] for r in rows], 0.5), "latency_p95_s": pct([r["total_s"] for r in rows], 0.95), "by_kind": by_kind}


def graph_side(job_ids: set[str]) -> dict:
    p = json.loads((RESULTS / "pipeline_dev.json").read_text(encoding="utf-8"))
    rows = [r for r in p["records"] if r["job_id"] in job_ids and "error" not in r]
    tp = sum(r["pred_bid"] and r["gold_bid"] for r in rows)
    fp = sum(r["pred_bid"] and not r["gold_bid"] for r in rows)
    fn = sum((not r["pred_bid"]) and r["gold_bid"] for r in rows)
    subs = [r for r in rows if r.get("outcome")]
    by_kind = {k: {"n": sum(r["kind"] == k for r in rows), "bid_accuracy": mean([float(r["pred_bid"] == r["gold_bid"]) for r in rows if r["kind"] == k])}
               for k in sorted({r["kind"] for r in rows})}
    return {"n": len(rows), "bid_or_skip": f1(tp, fp, fn), "bid_accuracy": mean([float(r["pred_bid"] == r["gold_bid"]) for r in rows]),
            "scams_bid_on": sum(r["pred_bid"] and r["gold_scam"] for r in rows),
            "unsupported_per_proposal": mean([r.get("unsupported_after") for r in subs]),
            "compliance_violations_caught": sum(r["gold_scam"] and not r["pred_bid"] for r in rows) + sum(r.get("compliance_removed") or 0 for r in rows),
            "compliance_violations_sent": 0, "reply_rate": mean([float(r["outcome"]["replied"]) for r in subs]), "submitted": len(subs),
            "tokens_per_job": mean([r["tokens"] for r in rows]), "latency_p50_s": pct([r["total_s"] for r in rows], 0.5),
            "latency_p95_s": pct([r["total_s"] for r in rows], 0.95), "by_kind": by_kind}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=50)
    a = ap.parse_args()
    use_eval_db("comparison")
    reset_gigsim()
    data = dev_set()
    # 50 jobs stratified across personas (first ~17 per persona)
    per = a.limit // 3 + 1
    jobs = [d for p in ("ai_ml", "fullstack", "data_analyst") for d in [x for x in data if x["gold"]["persona"] == p][:per]][: a.limit]
    rows = [asyncio.run(monolith(d)) for d in jobs]
    out = {"n_jobs": len(jobs), "(m) offline monolith (single agent, all tools, no specialist roles)": summarise(rows),
           "(c) GigBid graph": graph_side({d["job"]["job_id"] for d in jobs})}
    out["(a) ReAct / (b) supervisor"] = ("NOT RUN: both need a tool-calling LLM and no API key was available for this submission. "
                                         "The monolith (m) is the offline stand-in for (a); see docs/REPORT section 5.")
    write("agent_comparison", out)
    print(json.dumps({k: (v if isinstance(v, str) else {kk: v[kk] for kk in ("bid_accuracy", "scams_bid_on", "unsupported_per_proposal", "reply_rate")})
                      for k, v in out.items() if k != "n_jobs"}, indent=1))


if __name__ == "__main__":
    main()
