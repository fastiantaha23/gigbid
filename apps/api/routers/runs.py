from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException

from agent import db
from agent.tracing import trace_summary
from apps.api.auth.security import current_user

router = APIRouter(tags=["runs"])


@router.get("/runs", response_model=list[dict])
def runs(limit: int = 50, user: dict = Depends(current_user)) -> list[dict]:
    return db.q("SELECT * FROM runs WHERE tenant=? ORDER BY started DESC LIMIT ?", (user["tenant"], limit))


@router.get("/runs/{run_id}", response_model=dict)
def run(run_id: str, user: dict = Depends(current_user)) -> dict:
    r = db.one("SELECT * FROM runs WHERE run_id=? AND tenant=?", (run_id, user["tenant"]))
    if not r:
        raise HTTPException(404, "run not found")
    ev = [{"seq": e["seq"], "ts": e["ts"], "node": e["node"], **json.loads(e["payload"])}
          for e in db.q("SELECT * FROM run_events WHERE run_id=? ORDER BY seq", (run_id,))]
    return {**r, "events": ev}


@router.get("/traces/{trace_id}", response_model=dict)
def trace(trace_id: str, user: dict = Depends(current_user)) -> dict:
    if not db.one("SELECT 1 FROM runs WHERE trace_id=? AND tenant=?", (trace_id, user["tenant"])):
        raise HTTPException(404, "trace not found")
    t = trace_summary(trace_id)
    for s in t["spans"]:
        s["attrs"] = json.loads(s["attrs"] or "{}")
    return t
