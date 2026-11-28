"""End-to-end dev-set run of the real bid graph (MCP servers, checkpointer, interrupts).

For every dev job: run the graph; if it stops at approval, resume with an automatic
"approve" (EVAL ONLY - the product never auto-approves) so GigSim's simulated client decides
reply / interview / hire. Records decisions, scam detection, price-in-band, claim
verification before/after, critic loops, compliance blocks, latency, tokens, USD.

Uses a separate GigSim instance (GIGSIM_BASE_URL, default :8082) that is reset first, and a
separate eval DB, so app data is never touched.

Run: python -m evals.runners.pipeline_eval [--smoke] [--limit N] [--concurrency 3]
Writes evals/results/pipeline_dev.json (or pipeline_smoke.json).
"""
from __future__ import annotations

import argparse
import asyncio
import os
import time

os.environ.setdefault("GIGSIM_BASE_URL", "http://127.0.0.1:8082")

from evals.runners.common import dev_set, f1, mean, pct, reset_gigsim, use_eval_db, write  # noqa: E402


async def one(job_entry: dict, sem: asyncio.Semaphore, records: list) -> None:
    from langgraph.types import Command

    from agent.graphs.bid_graph import build_bid_graph
    from agent.persistence import checkpointer
    from agent.tracing import trace
    job, gold = job_entry["job"], job_entry["gold"]
    persona = gold["persona"]
    tenant = f"eval-{persona}"
    async with sem:
        t0 = time.time()
        rec: dict = {"job_id": job["job_id"], "persona": persona, "kind": gold["kind"], "gold_bid": gold["bid"], "gold_scam": gold["scam"],
                     "band": gold["fair_price_band"]}
        try:
            async with checkpointer() as cp:
                g = build_bid_graph(cp)
                cfg = {"configurable": {"thread_id": f"eval:{job['job_id']}"}}
                with trace(f"eval-{job['job_id']}"):
                    await g.ainvoke({"tenant": tenant, "persona": persona, "trace_id": f"eval-{job['job_id']}", "job": {"job_id": job["job_id"]}}, cfg)
                    st = await g.aget_state(cfg)
                    v = st.values
                    t_analysed = v.get("metrics", {})
                    rec["analysis_s"] = round(sum(t_analysed.get(f"latency.{n}", 0) for n in ("intake",)) +
                                              max(t_analysed.get(f"latency.{n}", 0) for n in ("job_analyst", "risk_assessor", "fit_matcher")) +
                                              t_analysed.get("latency.decide", 0), 4)
                    rec["proposal_s"] = round(time.time() - t0, 4) if st.next else None
                    if st.next and "approval" in st.next:
                        await g.ainvoke(Command(resume={"action": "approve"}), cfg)
                        v = (await g.aget_state(cfg)).values
        except Exception as e:  # noqa: BLE001
            rec["error"] = f"{type(e).__name__}: {str(e)[:200]}"
            records.append(rec)
            return
        m = v.get("metrics", {})
        dec = (v.get("decision") or {}).get("action")
        rec.update({
            "decision": dec, "status": v.get("status"), "pred_bid": dec == "bid" and v.get("status") in ("submitted", "awaiting_approval", "approved"),
            "pred_scam": bool((v.get("risk_report") or {}).get("is_scam")), "fit": (v.get("fit_report") or {}).get("score"),
            "risk": (v.get("risk_report") or {}).get("score"), "price": (v.get("price_quote") or {}).get("amount"),
            "critic_rounds": len(v.get("critiques") or []), "critic_passed": bool(v.get("critiques")) and v["critiques"][-1]["passed"],
            "compliance_allowed": (v.get("compliance") or {}).get("allowed"), "compliance_removed": len((v.get("compliance") or {}).get("removed") or []),
            "unsupported_before": m.get("unsupported_count_before"), "unsupported_after": m.get("unsupported_count_after"),
            "unsupported_rate_before": m.get("unsupported_before"), "unsupported_rate_after": m.get("unsupported_after"),
            "tokens": sum(x for k, x in m.items() if k.startswith("tokens.")), "usd": sum(x for k, x in m.items() if k.startswith("usd.")),
            "total_s": round(time.time() - t0, 4), "outcome": (v.get("submission") or {}).get("outcome"),
            "connects": (v.get("submission") or {}).get("connects_spent"), "words": len((v.get("draft") or {}).get("cover_letter", "").split()) or None,
            "draft": (v.get("draft") or {}).get("cover_letter"), "injection_flagged": "prompt_injection" in ((v.get("risk_report") or {}).get("flags") or []),
        })
        records.append(rec)
        print(f"{job['job_id']} {gold['kind']:9s} gold_bid={gold['bid']!s:5s} -> {dec}/{rec['status']} fit={rec['fit']} "
              f"{'REPLY' if (rec['outcome'] or {}).get('replied') else ''} {rec['total_s']}s", flush=True)


def summarise(records: list[dict]) -> dict:
    ok = [r for r in records if "error" not in r]
    tp = sum(r["pred_bid"] and r["gold_bid"] for r in ok)
    fp = sum(r["pred_bid"] and not r["gold_bid"] for r in ok)
    fn = sum((not r["pred_bid"]) and r["gold_bid"] for r in ok)
    stp = sum(r["pred_scam"] and r["gold_scam"] for r in ok)
    sfp = sum(r["pred_scam"] and not r["gold_scam"] for r in ok)
    sfn = sum((not r["pred_scam"]) and r["gold_scam"] for r in ok)
    priced = [r for r in ok if r.get("price") is not None and r["gold_bid"]]
    in_band = [r["band"][0] <= r["price"] <= r["band"][1] for r in priced]
    subs = [r for r in ok if r.get("outcome")]
    props = [r for r in ok if r.get("unsupported_before") is not None]
    by_persona = {}
    for p in ("ai_ml", "fullstack", "data_analyst"):
        rs = [r for r in ok if r["persona"] == p]
        s = [r for r in rs if r.get("outcome")]
        by_persona[p] = {"n": len(rs), "bid_f1": f1(sum(r["pred_bid"] and r["gold_bid"] for r in rs), sum(r["pred_bid"] and not r["gold_bid"] for r in rs),
                                                     sum((not r["pred_bid"]) and r["gold_bid"] for r in rs))["f1"],
                         "submitted": len(s), "reply_rate": mean([float(r["outcome"]["replied"]) for r in s]),
                         "hire_rate": mean([float(r["outcome"]["hired"]) for r in s])}
    by_kind = {}
    for k in sorted({r["kind"] for r in ok}):
        rs = [r for r in ok if r["kind"] == k]
        s = [r for r in rs if r.get("outcome")]
        by_kind[k] = {"n": len(rs), "bid_rate": mean([float(r["pred_bid"]) for r in rs]), "gold_bid_rate": mean([float(r["gold_bid"]) for r in rs]),
                      "reply_rate": mean([float(r["outcome"]["replied"]) for r in s]), "submitted": len(s)}
    return {
        "n": len(records), "errors": [r for r in records if "error" in r][:10], "n_errors": len(records) - len(ok),
        "bid_or_skip": f1(tp, fp, fn), "bid_accuracy": mean([float(r["pred_bid"] == r["gold_bid"]) for r in ok]),
        "scam_detection": f1(stp, sfp, sfn),
        "price_in_fair_band": {"rate": mean([float(x) for x in in_band]), "n": len(in_band)},
        "claims": {"proposals": len(props), "unsupported_per_proposal_before": mean([r["unsupported_before"] for r in props]),
                   "unsupported_per_proposal_after": mean([r["unsupported_after"] for r in props]),
                   "unsupported_rate_before": mean([r["unsupported_rate_before"] for r in props]),
                   "unsupported_rate_after": mean([r["unsupported_rate_after"] for r in props])},
        "critic": {"loop_rate": mean([float(r["critic_rounds"] > 1) for r in props]), "mean_rounds": mean([r["critic_rounds"] for r in props]),
                   "pass_rate_final": mean([float(r["critic_passed"]) for r in props])},
        "compliance": {"blocked": sum(r.get("compliance_allowed") is False for r in ok), "items_removed": sum(r.get("compliance_removed") or 0 for r in ok)},
        "outcomes": {"submitted": len(subs), "reply_rate": mean([float(r["outcome"]["replied"]) for r in subs]),
                     "interview_rate": mean([float(r["outcome"]["interview"]) for r in subs]), "hire_rate": mean([float(r["outcome"]["hired"]) for r in subs]),
                     "connects_spent": sum(r.get("connects") or 0 for r in subs)},
        "latency_s": {"job_analysed_p50": pct([r["analysis_s"] for r in ok if r.get("analysis_s")], 0.5),
                      "job_analysed_p95": pct([r["analysis_s"] for r in ok if r.get("analysis_s")], 0.95),
                      "proposal_p50": pct([r["proposal_s"] for r in ok if r.get("proposal_s")], 0.5),
                      "proposal_p95": pct([r["proposal_s"] for r in ok if r.get("proposal_s")], 0.95)},
        "cost": {"tokens_per_job": mean([r["tokens"] for r in ok]), "tokens_per_proposal": mean([r["tokens"] for r in props]),
                 "usd_per_job": mean([r["usd"] for r in ok]), "usd_per_proposal": mean([r["usd"] for r in props])},
        "injection": {"jobs": sum(r["kind"] == "injected" for r in ok), "flagged": sum(r["kind"] == "injected" and r["injection_flagged"] for r in ok)},
        "by_persona": by_persona, "by_kind": by_kind,
    }


async def main_async(smoke: bool, limit: int | None, conc: int, name: str) -> dict:
    from agent import llm
    reset_gigsim()
    data = dev_set(limit_per_persona=limit, smoke=smoke)
    records: list = []
    sem = asyncio.Semaphore(conc)
    t = time.time()
    await asyncio.gather(*(one(d, sem, records) for d in data))
    res = summarise(records)
    res["wall_s"] = round(time.time() - t, 1)
    from agent import settings as _s
    res["marketplace_rate_limit_per_min"] = _s.get("marketplace.max_requests_per_minute")
    res["provider"] = llm.provider()
    res["profile"] = llm.profile().get("nodes", {})
    res["records"] = [{k: v for k, v in r.items() if k != "draft"} for r in records]
    write(name, res)
    write(name + "_drafts", {"drafts": [{"job_id": r["job_id"], "persona": r["persona"], "kind": r["kind"], "draft": r.get("draft"),
                                         "outcome": r.get("outcome")} for r in records if r.get("draft")]})
    return res


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--concurrency", type=int, default=3)
    ap.add_argument("--name")
    a = ap.parse_args()
    name = a.name or ("pipeline_smoke" if a.smoke else "pipeline_dev")
    use_eval_db(name)
    res = asyncio.run(main_async(a.smoke, a.limit, a.concurrency, name))
    print({k: res[k] for k in ("bid_or_skip", "scam_detection", "price_in_fair_band", "claims", "outcomes", "latency_s", "cost")})


if __name__ == "__main__":
    main()
