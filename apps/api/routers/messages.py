from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException

from agent import db
from apps.api.auth.security import current_user
from apps.api.routers.common import conv_state, get_settings, pending_payload
from worker import engine

router = APIRouter(prefix="/messages", tags=["messages"])


@router.get("", response_model=list[dict])
async def threads(user: dict = Depends(current_user)) -> list[dict]:
    out = []
    for r in db.q("SELECT * FROM conversations WHERE tenant=? ORDER BY updated DESC", (user["tenant"],)):
        d = json.loads(r["data"])
        st = await conv_state(r["thread_id"])
        out.append({"conversation_id": r["conversation_id"], "status": r["status"], "messages": d["conversation"]["messages"],
                    "job_id": d["conversation"].get("job_id"), "intent": d.get("intent"), "suggested": (pending_payload(st) or {}).get("reply"),
                    "sent": st.values.get("sent") if st.values else None})
    return out


@router.post("/sync", response_model=dict)
async def sync(user: dict = Depends(current_user)) -> dict:
    s = get_settings(user)
    try:
        return await engine.sync_marketplace(user["tenant"], s.persona)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(503, f"marketplace unavailable: {str(e)[:120]}") from e
