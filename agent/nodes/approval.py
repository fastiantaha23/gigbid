"""Human-in-the-loop (R4, C5): dry-run preview, interrupt() for approval, exactly-once execution."""
from __future__ import annotations

import difflib
import hashlib
import time

from langgraph.types import interrupt

from agent import db
from agent.mcp_client import call_tool
from agent.memory import store as memory
from agent.nodes.common import node
from agent.nodes.compliance import check_text


def idem(*parts: str) -> str:
    return hashlib.sha256("|".join(parts).encode()).hexdigest()[:32]


@node("preview")
async def preview(state: dict) -> dict:
    d, q = state["draft"], state["price_quote"]
    res = await call_tool("approval_executor", "create_proposal_draft", {
        "user_id": state["tenant"], "job_id": state["job"]["job_id"], "cover_letter": d["cover_letter"], "bid_amount": q["amount"],
        "screening_answers": d.get("screening_answers", []), "idempotency_key": idem(state["trace_id"], "preview"), "dry_run": True})
    return {"dry_run": res, "status": "awaiting_approval"}


@node("approval", retries=0, timeout=10 ** 7)
async def approval(state: dict) -> dict:
    ev_by_id = {e["id"]: e for e in state.get("evidence_full", [])}
    payload = {
        "kind": "proposal", "job_id": state["job"]["job_id"], "title": state["job"]["title"],
        "draft": state["draft"],
        "claims": [{**c, "evidence": [{"id": i, "title": ev_by_id.get(i, {}).get("title"), "snippet": (ev_by_id.get(i, {}).get("text") or "")[:300]}
                                      for i in c.get("evidence_ids", [])]} for c in state["draft"].get("claims", [])],
        "risk": state["risk_report"], "price": state["price_quote"], "dry_run": state["dry_run"],
        "critiques": state.get("critiques", []), "compliance": state.get("compliance"),
    }
    decision = interrupt(payload)   # the graph pauses here; the UI resumes it with Command(resume=...)
    action = decision.get("action")
    rec = {"action": action, "reason": decision.get("reason"), "at": time.time(), "by": state["tenant"]}
    if action == "approve":
        return {"approval": rec, "status": "approved"}
    if action == "reject":
        db.ex("INSERT INTO rejections VALUES (?,?,?,?)", (state["tenant"], state["job"]["job_id"], decision.get("reason") or "no reason", time.time()))
        return {"approval": rec, "status": "rejected"}
    # edit: diff, style-memory observation, compliance re-check, then back to preview + approval
    before, after = state["draft"]["cover_letter"], decision.get("edited_text") or state["draft"]["cover_letter"]
    diff = "\n".join(difflib.unified_diff(before.splitlines(), after.splitlines(), lineterm="", n=0))
    db.ex("INSERT INTO edits VALUES (?,?,?,?,?,?)", (state["tenant"], state["job"]["job_id"], before, after, diff, time.time()))
    promoted = memory.record_edit(state["tenant"], state["job"]["job_id"], before, after)
    v = check_text(after, state.get("risk_report", {}).get("flags"))
    draft = {**state["draft"], "cover_letter": v.cleaned_text or after, "user_edited": True}
    return {"approval": {**rec, "diff": diff, "promoted_style_rules": promoted}, "draft": draft, "compliance": v.model_dump(),
            "status": "awaiting_approval" if v.allowed else "needs_attention"}


def route_after_approval(state: dict) -> str:
    st = state.get("status")
    if st == "approved":
        return "execute"
    if st == "awaiting_approval":  # after an edit
        return "preview"
    return "end"


@node("execute", retries=2)
async def execute(state: dict) -> dict:
    """Exactly once: idempotency keys derive from the thread, so a crash/restart/retry re-sends
    the same keys and GigSim returns the original result instead of submitting again."""
    tenant, job, d, q = state["tenant"], state["job"], state["draft"], state["price_quote"]
    thread = state["trace_id"]
    action_key = idem(tenant, job["job_id"], thread, "submit")
    prev = db.one("SELECT result FROM executed_actions WHERE action_key=?", (action_key,))
    if prev:
        import json
        return {"submission": json.loads(prev["result"]), "status": "submitted"}
    draft = await call_tool("approval_executor", "create_proposal_draft", {
        "user_id": tenant, "job_id": job["job_id"], "cover_letter": d["cover_letter"], "bid_amount": q["amount"],
        "screening_answers": d.get("screening_answers", []), "idempotency_key": idem(action_key, "draft")})
    sub = await call_tool("approval_executor", "submit_proposal", {"user_id": tenant, "proposal_id": draft["proposal_id"],
                                                                    "idempotency_key": idem(action_key, "submit")})
    result = {"proposal_id": draft["proposal_id"], "status": sub["status"], "connects_spent": sub.get("connects_spent", 0), "outcome": sub.get("outcome")}
    db.ex("INSERT OR IGNORE INTO executed_actions VALUES (?,?,?)", (action_key, db.jdump(result), time.time()))
    db.ex("INSERT OR REPLACE INTO pipeline VALUES (?,?,?,?,?,?,?,?,?)", (tenant, job["job_id"], draft["proposal_id"], "submitted", job["title"],
                                                                         job.get("category"), result["connects_spent"], q["amount"], time.time()))
    return {"submission": result, "status": "submitted"}
