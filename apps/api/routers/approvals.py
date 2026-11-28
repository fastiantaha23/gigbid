from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException, Request

from agent import db
from apps.api import dispatch
from apps.api.auth.security import current_user
from apps.api.routers.common import bid_state, conv_state, get_settings, pending_payload
from apps.api.schemas.models import ApprovalIn, RunRef

router = APIRouter(prefix="/approvals", tags=["approvals"])


@router.get("", response_model=list[dict])
async def pending(user: dict = Depends(current_user)) -> list[dict]:
    """Every pending approval survives refreshes and restarts: it lives in the checkpointer."""
    out = []
    for r in db.q("SELECT job_id FROM job_runs WHERE tenant=? AND status='awaiting_approval'", (user["tenant"],)):
        st = await bid_state(user["tenant"], r["job_id"])
        p = pending_payload(st)
        if p:
            out.append({"kind": "proposal", "job_id": r["job_id"], "title": p.get("title"), "price": p.get("price", {}).get("amount"),
                        "connects": p.get("dry_run", {}).get("connects_cost")})
    for r in db.q("SELECT conversation_id, thread_id FROM conversations WHERE tenant=? AND status='awaiting_approval'", (user["tenant"],)):
        st = await conv_state(r["thread_id"])
        if pending_payload(st):
            out.append({"kind": "message", "conversation_id": r["conversation_id"]})
    return out


@router.post("/proposal/{job_id}", response_model=RunRef)
async def decide_proposal(job_id: str, body: ApprovalIn, request: Request, user: dict = Depends(current_user)) -> RunRef:
    st = await bid_state(user["tenant"], job_id)
    if not pending_payload(st):
        raise HTTPException(409, "no pending approval for this job (already decided?)")
    if body.action == "reject" and not (body.reason or "").strip():
        raise HTTPException(422, "a reason is required to reject")
    if body.action == "edit" and not (body.edited_text or "").strip():
        raise HTTPException(422, "edited_text is required for an edit")
    s = get_settings(user)
    db.ex("UPDATE job_runs SET status='resuming' WHERE tenant=? AND job_id=?", (user["tenant"], job_id))
    run_id = await dispatch.run_bid(user["tenant"], s.persona, job_id, resume=body.model_dump(), trace_id=request.state.trace_id)
    return RunRef(run_id=run_id, status="resuming", trace_id=request.state.trace_id)


@router.post("/message/{conversation_id}", response_model=RunRef)
async def decide_message(conversation_id: str, body: ApprovalIn, request: Request, user: dict = Depends(current_user)) -> RunRef:
    r = db.one("SELECT thread_id, data FROM conversations WHERE tenant=? AND conversation_id=?", (user["tenant"], conversation_id))
    if not r:
        raise HTTPException(404, "conversation not found")
    st = await conv_state(r["thread_id"])
    if not pending_payload(st):
        raise HTTPException(409, "no pending approval for this conversation")
    conv = json.loads(r["data"])["conversation"]
    s = get_settings(user)
    run_id = await dispatch.run_conversation(user["tenant"], s.persona, conv, resume=body.model_dump(), trace_id=request.state.trace_id)
    return RunRef(run_id=run_id, status="resuming", trace_id=request.state.trace_id)
