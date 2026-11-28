from __future__ import annotations

import json
import time

from fastapi import APIRouter, Depends, HTTPException, Request

from agent import db
from agent.mcp_client import HEALTH
from apps.api import dispatch
from apps.api.auth.security import current_user
from apps.api.routers.common import bid_history, bid_state, get_settings, pending_payload
from apps.api.schemas.models import InboxOut, JobCard, JobDetail, RunRef
from worker import engine

router = APIRouter(prefix="/jobs", tags=["jobs"])


@router.get("", response_model=InboxOut)
def inbox(status: str | None = None, min_fit: float | None = None, hide_scams: bool = False, user: dict = Depends(current_user)) -> InboxOut:
    rows = db.q("SELECT job_id, status, summary FROM job_runs WHERE tenant=? ORDER BY updated DESC", (user["tenant"],))
    items = []
    for r in rows:
        s = json.loads(r["summary"] or "{}")
        card = JobCard(**{**{k: v for k, v in s.items() if k in JobCard.model_fields}, "job_id": r["job_id"], "status": r["status"]})
        if status and card.status != status:
            continue
        if min_fit is not None and (card.fit or 0) < min_fit:
            continue
        if hide_scams and card.is_scam:
            continue
        items.append(card)
    items.sort(key=lambda c: (c.status != "awaiting_approval", -(c.fit or -1)))
    return InboxOut(items=items, health=HEALTH.as_dict())


@router.post("/scout", response_model=dict)
async def scout_now(user: dict = Depends(current_user)) -> dict:
    s = get_settings(user)
    try:
        new = await engine.scout_tenant(user["tenant"], s.saved_searches, limit=s.scout_limit)
    except Exception as e:  # noqa: BLE001 - degraded mode
        raise HTTPException(503, f"marketplace unavailable: {str(e)[:120]}") from e
    return {"queued": new}


@router.post("/{job_id}/analyze", response_model=RunRef)
async def analyze(job_id: str, request: Request, user: dict = Depends(current_user)) -> RunRef:
    s = get_settings(user)
    trace_id = request.state.trace_id
    if not db.one("SELECT 1 FROM job_runs WHERE tenant=? AND job_id=?", (user["tenant"], job_id)):
        db.ex("INSERT INTO job_runs VALUES (?,?,?,?,?,?)", (user["tenant"], job_id, f"bid:{user['tenant']}:{job_id}", "queued",
                                                            json.dumps({"job_id": job_id, "status": "queued"}), time.time()))
    run_id = await dispatch.run_bid(user["tenant"], s.persona, job_id, trace_id=trace_id, user_settings=s.model_dump())
    db.ex("UPDATE job_runs SET status='running' WHERE tenant=? AND job_id=? AND status IN ('queued','queued_degraded','dead_letter')", (user["tenant"], job_id))
    return RunRef(run_id=run_id, status="started", trace_id=trace_id)


@router.post("/{job_id}/skip", response_model=dict)
def skip(job_id: str, user: dict = Depends(current_user)) -> dict:
    r = db.one("SELECT summary FROM job_runs WHERE tenant=? AND job_id=?", (user["tenant"], job_id))
    if not r:
        raise HTTPException(404, "job not in inbox")
    s = {**json.loads(r["summary"]), "status": "skipped_by_user"}
    db.ex("UPDATE job_runs SET status='skipped_by_user', summary=? WHERE tenant=? AND job_id=?", (json.dumps(s), user["tenant"], job_id))
    return {"ok": True}


@router.get("/{job_id}", response_model=JobDetail)
async def detail(job_id: str, user: dict = Depends(current_user)) -> JobDetail:
    st = await bid_state(user["tenant"], job_id)
    row = db.one("SELECT status, summary FROM job_runs WHERE tenant=? AND job_id=?", (user["tenant"], job_id))
    if not st.values and not row:
        raise HTTPException(404, "job not found")
    vals = dict(st.values or {})
    vals.pop("user_settings", None)
    if not vals and row:
        vals = {"job": json.loads(row["summary"])}
    return JobDetail(job_id=job_id, status=(row or {}).get("status") or vals.get("status"), thread_id=f"bid:{user['tenant']}:{job_id}",
                     values=vals, pending_approval=pending_payload(st), next=list(st.next or []))


@router.get("/{job_id}/history", response_model=list[dict])
async def history(job_id: str, user: dict = Depends(current_user)) -> list[dict]:
    return await bid_history(user["tenant"], job_id)


@router.post("/{job_id}/replay/{checkpoint_id}", response_model=RunRef)
async def replay(job_id: str, checkpoint_id: str, user: dict = Depends(current_user)) -> RunRef:
    """Replay a job from any node using checkpoint history (time travel)."""
    s = get_settings(user)
    res = await engine.run_bid(user["tenant"], s.persona, job_id, replay_checkpoint=checkpoint_id)
    return RunRef(run_id=res["run_id"], status=res["status"], trace_id=res.get("trace_id"))
