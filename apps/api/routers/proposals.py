from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from agent import db
from agent.nodes.writer import regenerate_paragraph
from apps.api.auth.security import current_user
from apps.api.routers.common import bid_state, pending_payload
from apps.api.schemas.models import RegenerateIn
from rag.corpus import get_corpus
from rag.verify import verify_claims

router = APIRouter(prefix="/proposals", tags=["proposals"])


@router.post("/{job_id}/regenerate", response_model=dict)
async def regenerate(job_id: str, body: RegenerateIn, user: dict = Depends(current_user)) -> dict:
    """Regenerate one paragraph; the result goes back through approval as an *edit*, so it is
    diffed, compliance-checked and re-approved like any other change."""
    st = await bid_state(user["tenant"], job_id)
    if not pending_payload(st):
        raise HTTPException(409, "no draft awaiting approval")
    text = await regenerate_paragraph(dict(st.values), body.paragraph)
    vocab = get_corpus(st.values["persona"]).skills
    claims = verify_claims(text.replace("\n\n", " "), st.values.get("evidence_full", []), vocab)
    return {"text": text, "claims": claims}


@router.post("/{job_id}/check", response_model=dict)
async def check(job_id: str, body: dict, user: dict = Depends(current_user)) -> dict:
    """Live claim check while the user edits (shows evidence per claim before approval)."""
    st = await bid_state(user["tenant"], job_id)
    if not st.values:
        raise HTTPException(404, "job not found")
    import re
    text = re.sub(r"\s*\[[\w-]+\]", "", str(body.get("text", "")).replace("\n\n", " "))
    claims = verify_claims(text, st.values.get("evidence_full", []), get_corpus(st.values["persona"]).skills + ["years"])
    return {"claims": claims}


@router.get("/pipeline", response_model=dict)
def pipeline(user: dict = Depends(current_user)) -> dict:
    stages = ["drafted", "submitted", "viewed", "replied", "interview", "hired", "lost"]
    rows = db.q("SELECT * FROM pipeline WHERE tenant=? ORDER BY updated DESC", (user["tenant"],))
    drafted = db.q("SELECT job_id, summary FROM job_runs WHERE tenant=? AND status='awaiting_approval'", (user["tenant"],))
    import json
    board = {s: [] for s in stages}
    for d in drafted:
        s = json.loads(d["summary"])
        board["drafted"].append({"job_id": d["job_id"], "title": s.get("title"), "price": s.get("price"), "category": s.get("category")})
    for r in rows:
        board[r["stage"]].append({"job_id": r["job_id"], "proposal_id": r["proposal_id"], "title": r["title"], "price": r["price"],
                                  "connects": r["connects"], "category": r["category"]})
    return {"stages": stages, "board": board}
