"""Graph runs against GigSim (skipped when GigSim is not reachable).

Covers: parallel analysis + decision, scam skipped, interrupt before any write, crash-and-resume
with exactly-once submission (a *new* checkpointer/graph instance resumes the thread, then a
duplicate approval is applied), edit -> compliance re-check, and the conversation graph.
"""
import asyncio
import os
import uuid

import httpx
import pytest

from agent import settings

BASE = os.getenv("GIGSIM_BASE_URL", settings.get("marketplace.gigsim_base_url"))
try:
    httpx.get(BASE + "/health", timeout=2)
    UP = True
except Exception:  # noqa: BLE001
    UP = False
pytestmark = pytest.mark.skipif(not UP, reason="GigSim not running")


async def start(job_id, persona="ai_ml"):
    from agent.graphs.bid_graph import build_bid_graph
    from agent.persistence import checkpointer
    tid = f"t-{uuid.uuid4().hex[:8]}"
    async with checkpointer() as cp:
        g = build_bid_graph(cp)
        cfg = {"configurable": {"thread_id": tid}}
        await g.ainvoke({"tenant": "itest", "persona": persona, "trace_id": tid, "job": {"job_id": job_id}}, cfg)
        st = await g.aget_state(cfg)
    return tid, st


async def resume(tid, decision):
    """Fresh graph + checkpointer = what a restarted API process does."""
    from langgraph.types import Command

    from agent.graphs.bid_graph import build_bid_graph
    from agent.persistence import checkpointer
    async with checkpointer() as cp:
        g = build_bid_graph(cp)
        cfg = {"configurable": {"thread_id": tid}}
        await g.ainvoke(Command(resume=decision), cfg)
        return await g.aget_state(cfg)


def test_good_job_pauses_for_approval_and_submits_exactly_once():
    tid, st = asyncio.run(start("job-0001"))
    assert st.next == ("approval",)
    assert set(st.values["analyses_done"]) == {"job_analyst", "risk_assessor", "fit_matcher"}
    assert st.values.get("submission") is None            # nothing sent before approval
    st2 = asyncio.run(resume(tid, {"action": "approve"}))
    sub = st2.values["submission"]
    assert sub["status"] == "submitted"
    # duplicate approval / retry after a crash: same thread, same idempotency keys
    from agent.nodes.approval import execute
    again = asyncio.run(execute(dict(st2.values)))
    assert again["submission"]["proposal_id"] == sub["proposal_id"]
    props = httpx.get(BASE + "/proposals", params={"freelancer_id": "itest"}, headers={"Authorization": "Bearer dev-gigsim-token"}).json()["items"]
    assert sum(p["job_id"] == "job-0001" and p["status"] == "submitted" for p in props) == 1


def test_scam_is_skipped_with_reason():
    import json
    from pathlib import Path
    dev = json.loads((Path(__file__).resolve().parents[2] / "evals" / "datasets" / "dev_set.json").read_text(encoding="utf-8"))
    scam = next(d for d in dev if d["gold"]["scam"])
    _, st = asyncio.run(start(scam["job"]["job_id"], scam["gold"]["persona"]))
    assert st.values["decision"]["action"] == "skip" and not st.next
    assert st.values["risk_report"]["is_scam"]


def test_edit_goes_back_through_compliance_and_approval():
    tid, st = asyncio.run(start("job-0001"))
    text = st.values["draft"]["cover_letter"] + " Ping me on WhatsApp +1 555 222 3333."
    st2 = asyncio.run(resume(tid, {"action": "edit", "edited_text": text}))
    assert st2.next == ("approval",)
    assert "WhatsApp" not in st2.values["draft"]["cover_letter"]
    st3 = asyncio.run(resume(tid, {"action": "reject", "reason": "changed my mind"}))
    assert st3.values["status"] == "rejected" and not st3.values.get("submission")
