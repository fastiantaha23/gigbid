"""Execution engine shared by the API (inline mode) and the Arq worker (compose mode).

Every long run happens here, never inside a web request. Runs are recorded in `runs` and
streamed node-by-node into `run_events` (the SSE endpoint tails that table, so streaming
works across processes). Task keys make every unit of work idempotent: a worker restart
never re-analyses a finished job or re-submits a proposal.
"""
from __future__ import annotations

import json
import time
import uuid
from typing import Any

from langgraph.types import Command

from agent import db
from agent.graphs.bid_graph import build_bid_graph
from agent.graphs.conversation_graph import build_conversation_graph
from agent.mcp_client import HEALTH, MarketplaceDegraded, call_tool
from agent.memory import store as memory
from agent.nodes.scout import content_hash
from agent.persistence import checkpointer
from agent.tracing import new_trace_id, trace

db.ex("CREATE TABLE IF NOT EXISTS seen_jobs (tenant TEXT, job_id TEXT, hash TEXT, ts REAL, PRIMARY KEY(tenant, job_id))")


def _summ(node: str, upd: Any) -> dict:
    if not isinstance(upd, dict):
        return {"node": node, "info": str(upd)[:200]}
    keep = {}
    for k in ("status", "decision", "price_quote", "critiques", "compliance", "submission", "risk_report", "fit_report", "intent", "reply", "errors"):
        if k in upd:
            v = upd[k]
            if k == "fit_report":
                v = {"score": v.get("score"), "missing_skills": v.get("missing_skills"), "reasons": v.get("reasons")}
            if k == "risk_report":
                v = {"score": v.get("score"), "flags": v.get("flags"), "is_scam": v.get("is_scam")}
            keep[k] = v
    if "metrics" in upd:
        keep["latency_s"] = upd["metrics"].get(f"latency.{node}")
        keep["tokens"] = upd["metrics"].get(f"tokens.{node}")
    return {"node": node, **keep}


def _event(run_id: str, seq: int, node: str, payload: dict) -> None:
    db.ex("INSERT INTO run_events VALUES (?,?,?,?,?)", (run_id, seq, time.time(), node, db.jdump(payload)))


def job_summary(values: dict) -> dict:
    job = values.get("job", {})
    fit, risk, dec, price = values.get("fit_report") or {}, values.get("risk_report") or {}, values.get("decision") or {}, values.get("price_quote") or {}
    return {"job_id": job.get("job_id"), "title": job.get("title"), "category": job.get("category"), "skills": job.get("required_skills", []),
            "budget": job.get("budget"), "connects_cost": price.get("connects_cost", job.get("connects_cost")), "fit": fit.get("score"),
            "risk": risk.get("score"), "risk_flags": risk.get("flags", []), "is_scam": risk.get("is_scam", False),
            "action": dec.get("action"), "reasons": dec.get("reasons", []), "price": price.get("amount"), "status": values.get("status"),
            "errors": values.get("errors", [])}


async def run_bid(*args, **kwargs) -> dict:
    """Never leaves a job stuck in 'running': an unexpected crash marks the run failed and the job
    retryable; the checkpoint is intact, so 'Analyse' (or the worker) resumes from the last node."""
    try:
        return await _run_bid(*args, **kwargs)
    except Exception as e:  # noqa: BLE001
        tenant, job_id = args[0], args[2]
        err = f"{type(e).__name__}: {str(e)[:200]}"
        db.ex("UPDATE job_runs SET status='queued_degraded', updated=? WHERE tenant=? AND job_id=?", (time.time(), tenant, job_id))
        db.ex("UPDATE runs SET status='failed', ended=? WHERE tenant=? AND thread_id=? AND status='running'", (time.time(), tenant, f"bid:{tenant}:{job_id}"))
        return {"status": "failed", "error": err}


async def _run_bid(tenant: str, persona: str, job_id: str, resume: dict | None = None, user_settings: dict | None = None,
                  trace_id: str | None = None, replay_checkpoint: str | None = None, run_id: str | None = None) -> dict:
    thread_id = f"bid:{tenant}:{job_id}"
    run_id = run_id or uuid.uuid4().hex[:12]
    trace_id = trace_id or new_trace_id()
    kind = "resume" if resume else ("replay" if replay_checkpoint else "analyze")
    db.ex("INSERT INTO runs VALUES (?,?,?,?,?,?,?,?,?,?)", (run_id, tenant, thread_id, kind, "running", trace_id, time.time(), None, 0, 0.0))
    seq = 0
    status = "running"
    with trace(trace_id):
        async with checkpointer() as cp:
            g = build_bid_graph(cp, memory.store())
            cfg: dict = {"configurable": {"thread_id": thread_id}}
            if replay_checkpoint:
                cfg["configurable"]["checkpoint_id"] = replay_checkpoint
                inp: Any = None
            elif resume is not None:
                inp = Command(resume=resume)
            else:
                existing = await g.aget_state(cfg)
                if existing.values and existing.values.get("status") not in (None, "dead_letter", "needs_attention") and not existing.next:
                    db.ex("UPDATE runs SET status=?, ended=? WHERE run_id=?", ("noop_already_done", time.time(), run_id))
                    return {"run_id": run_id, "status": existing.values.get("status"), "idempotent": True}
                if existing.next:   # resumable after crash / degraded
                    inp = None
                else:
                    inp = {"tenant": tenant, "persona": persona, "trace_id": trace_id, "job": {"job_id": job_id},
                           "user_settings": user_settings or {}}
            _event(run_id, seq, "start", {"node": "start", "kind": kind, "thread_id": thread_id, "trace_id": trace_id})
            try:
                async for chunk in g.astream(inp, cfg, stream_mode="updates"):
                    for node, upd in chunk.items():
                        seq += 1
                        _event(run_id, seq, node, _summ(node, upd) if node != "__interrupt__" else {"node": "approval", "status": "awaiting_approval"})
                st = await g.aget_state(cfg)
                vals = st.values
                status = "awaiting_approval" if st.next and "approval" in st.next else (vals.get("status") or "done")
            except MarketplaceDegraded as e:
                status = "queued_degraded"
                seq += 1
                _event(run_id, seq, "degraded", {"node": "degraded", "error": str(e)[:200]})
                vals = (await g.aget_state(cfg)).values
                db.ex("INSERT OR REPLACE INTO tasks VALUES (?,?,?,?,?,?,?,?)", (f"retry:{thread_id}", "analyze_job",
                                                                              json.dumps({"tenant": tenant, "persona": persona, "job_id": job_id}),
                                                                              "queued", 0, time.time(), time.time(), str(e)[:200]))
            tokens = sum(v for k, v in (vals.get("metrics") or {}).items() if k.startswith("tokens."))
            usd = sum(v for k, v in (vals.get("metrics") or {}).items() if k.startswith("usd."))
            summ = job_summary(vals) if vals.get("job") else {"job_id": job_id, "status": status}
            summ["status"] = status
            db.ex("INSERT OR REPLACE INTO job_runs VALUES (?,?,?,?,?,?)", (tenant, job_id, thread_id, status, db.jdump(summ), time.time()))
    seq += 1
    _event(run_id, seq, "end", {"node": "end", "status": status})
    db.ex("UPDATE runs SET status=?, ended=?, tokens=?, usd=? WHERE run_id=?", (status, time.time(), tokens, usd, run_id))
    return {"run_id": run_id, "status": status, "trace_id": trace_id}


async def run_conversation(tenant: str, persona: str, conversation: dict, resume: dict | None = None, trace_id: str | None = None,
                           run_id: str | None = None) -> dict:
    n = sum(1 for m in conversation["messages"] if m["from"] == "client")
    thread_id = f"conv:{tenant}:{conversation['conversation_id']}:{n}"
    run_id = run_id or uuid.uuid4().hex[:12]
    trace_id = trace_id or new_trace_id()
    db.ex("INSERT INTO runs VALUES (?,?,?,?,?,?,?,?,?,?)", (run_id, tenant, thread_id, "conversation", "running", trace_id, time.time(), None, 0, 0.0))
    seq = 0
    with trace(trace_id):
        async with checkpointer() as cp:
            g = build_conversation_graph(cp, memory.store())
            cfg = {"configurable": {"thread_id": thread_id}}
            existing = await g.aget_state(cfg)
            if resume is not None:
                inp: Any = Command(resume=resume)
            elif existing.values:
                inp = None if existing.next else None
                if not existing.next:
                    return {"run_id": run_id, "status": existing.values.get("status"), "idempotent": True}
            else:
                inp = {"tenant": tenant, "persona": persona, "trace_id": trace_id, "conversation": conversation}
            async for chunk in g.astream(inp, cfg, stream_mode="updates"):
                for node, upd in chunk.items():
                    seq += 1
                    _event(run_id, seq, node, _summ(node, upd) if node != "__interrupt__" else {"node": "message_approval", "status": "awaiting_approval"})
            st = await g.aget_state(cfg)
            status = "awaiting_approval" if st.next else (st.values.get("status") or "done")
            db.ex("INSERT OR REPLACE INTO conversations VALUES (?,?,?,?,?,?)", (tenant, conversation["conversation_id"], thread_id, status,
                                                                             db.jdump({"conversation": conversation, "intent": st.values.get("intent"),
                                                                                       "reply": st.values.get("reply")}), time.time()))
    db.ex("UPDATE runs SET status=?, ended=? WHERE run_id=?", (status, time.time(), run_id))
    return {"run_id": run_id, "status": status, "thread_id": thread_id}


async def scout_tenant(tenant: str, searches: list[str], limit: int = 10) -> list[str]:
    """Saved searches -> dedup (id + content hash) -> new job ids (queued as tasks)."""
    seen = {r["job_id"] for r in db.q("SELECT job_id FROM seen_jobs WHERE tenant=?", (tenant,))}
    hashes = {r["hash"] for r in db.q("SELECT hash FROM seen_jobs WHERE tenant=?", (tenant,))}
    new = []
    for s in searches:
        res = await call_tool("scout", "search_jobs", {"user_id": tenant, "query": s, "limit": limit})
        for j in res["items"]:
            h = content_hash(j)
            if j["job_id"] in seen or h in hashes:
                continue
            seen.add(j["job_id"])
            hashes.add(h)
            db.ex("INSERT OR IGNORE INTO seen_jobs VALUES (?,?,?,?)", (tenant, j["job_id"], h, time.time()))
            db.ex("INSERT OR IGNORE INTO job_runs VALUES (?,?,?,?,?,?)", (tenant, j["job_id"], f"bid:{tenant}:{j['job_id']}", "queued",
                                                                         db.jdump({**j, "skills": j.get("required_skills", []), "status": "queued"}), time.time()))
            new.append(j["job_id"])
    return new


async def sync_marketplace(tenant: str, persona: str, since: float = 0) -> dict:
    """Pipeline events -> board stages + outcome memory; new client messages -> conversation threads."""
    ev = await call_tool("scout", "get_events", {"user_id": tenant, "since": since})
    by_prop = {r["proposal_id"]: r for r in db.q("SELECT * FROM pipeline WHERE tenant=?", (tenant,))}
    order = ["drafted", "submitted", "viewed", "replied", "interview", "hired", "lost"]
    for e in ev["items"]:
        row = by_prop.get(e.get("proposal_id"))
        if not row:
            continue
        stage = {"proposal_viewed": "viewed", "client_replied": "replied", "interview": "interview", "hired": "hired"}.get(e["type"])
        if stage and order.index(stage) > order.index(row["stage"]):
            db.ex("UPDATE pipeline SET stage=?, updated=? WHERE tenant=? AND proposal_id=?", (stage, time.time(), tenant, row["proposal_id"]))
            if stage == "replied":
                memory.record_outcome(tenant, row["category"] or "general", "evidence-led opening", True)
            row["stage"] = stage
    convs = await call_tool("client_liaison", "list_conversations", {"user_id": tenant})
    started = []
    prices = {r["proposal_id"]: r for r in db.q("SELECT proposal_id, price, title FROM pipeline WHERE tenant=?", (tenant,))}
    for c in convs["items"]:
        row = prices.get(c.get("proposal_id"))
        if row:  # the liaison quotes the approved price, never invents one
            c["price"] = {"amount": row["price"]}
            c["title"] = row["title"]
        if c["messages"] and c["messages"][-1]["from"] == "client":
            r = await run_conversation(tenant, persona, c)
            if not r.get("idempotent"):
                started.append(c["conversation_id"])
    return {"events": len(ev["items"]), "conversations_started": started}


def health() -> dict:
    return HEALTH.as_dict()
