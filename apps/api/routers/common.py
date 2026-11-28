from __future__ import annotations

import json

from agent import db
from agent.graphs.bid_graph import build_bid_graph
from agent.graphs.conversation_graph import build_conversation_graph
from agent.persistence import checkpointer
from apps.api.schemas.models import UserSettings


def get_settings(user: dict) -> UserSettings:
    r = db.one("SELECT data FROM user_settings WHERE user_id=?", (user["id"],))
    s = UserSettings(**json.loads(r["data"])) if r else UserSettings(persona=user.get("persona") or "ai_ml")
    return s


def save_settings(user: dict, s: UserSettings) -> None:
    db.ex("INSERT OR REPLACE INTO user_settings VALUES (?,?)", (user["id"], s.model_dump_json()))
    db.ex("UPDATE users SET persona=? WHERE id=?", (s.persona, user["id"]))


async def bid_state(tenant: str, job_id: str):
    async with checkpointer() as cp:
        g = build_bid_graph(cp)
        cfg = {"configurable": {"thread_id": f"bid:{tenant}:{job_id}"}}
        st = await g.aget_state(cfg)
        return st


async def bid_history(tenant: str, job_id: str, limit: int = 60) -> list[dict]:
    async with checkpointer() as cp:
        g = build_bid_graph(cp)
        cfg = {"configurable": {"thread_id": f"bid:{tenant}:{job_id}"}}
        out = []
        async for s in g.aget_state_history(cfg, limit=limit):
            out.append({"checkpoint_id": s.config["configurable"]["checkpoint_id"], "next": list(s.next), "step": s.metadata.get("step"),
                        "source": s.metadata.get("source"), "status": s.values.get("status"), "created_at": s.created_at})
        return out


async def conv_state(thread_id: str):
    async with checkpointer() as cp:
        g = build_conversation_graph(cp)
        return await g.aget_state({"configurable": {"thread_id": thread_id}})


def pending_payload(st) -> dict | None:
    for t in st.tasks or ():
        for i in t.interrupts or ():
            return i.value
    return None
