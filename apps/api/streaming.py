"""SSE bridge to LangGraph streams. The worker writes every `stream_mode="updates"` chunk to
`run_events`; this endpoint replays them and tails new ones, so it works whether the graph runs
in this process (inline) or in the Arq worker container."""
from __future__ import annotations

import asyncio
import json

from fastapi import APIRouter, Depends, HTTPException, Request
from sse_starlette.sse import EventSourceResponse

from agent import db
from apps.api.auth.security import current_user

router = APIRouter(tags=["runs"])


@router.get("/runs/{run_id}/stream")
async def stream_run(run_id: str, request: Request, user: dict = Depends(current_user)):
    run = db.one("SELECT * FROM runs WHERE run_id=? AND tenant=?", (run_id, user["tenant"]))
    if not run:
        raise HTTPException(404, "run not found")

    async def gen():
        seq = -1
        idle = 0
        while True:
            if await request.is_disconnected():
                break
            rows = db.q("SELECT seq, ts, node, payload FROM run_events WHERE run_id=? AND seq>? ORDER BY seq", (run_id, seq))
            for r in rows:
                seq = r["seq"]
                yield {"event": "node", "id": str(seq), "data": json.dumps({"seq": seq, "ts": r["ts"], "node": r["node"], **json.loads(r["payload"])})}
                if r["node"] == "end":
                    yield {"event": "end", "data": "{}"}
                    return
            idle = 0 if rows else idle + 1
            if idle > 2400:  # ~10 min without events
                return
            await asyncio.sleep(0.25)

    return EventSourceResponse(gen())
