"""GigSim stand-in: a small marketplace simulator with the behaviours the assignment describes.

The v0.1 starter kit did not ship the instructor's GigSim, so this stand-in exists so the
whole system runs end to end. It is intentionally *not* imported by agents: the only
consumer is mcp_servers/marketplace/adapters/gigsim.py, over HTTP, exactly as the real
GigSim would be consumed. Point GIGSIM_BASE_URL at the official simulator to swap it out.

Behaviours: jobs, clients with histories, Connects, proposals (draft -> submitted), messages,
per-token rate limits (429), occasional 5xx, idempotency keys, a versioned policy endpoint
(for the 2 Nov change request) and simulated clients with hidden preferences that decide
whether to reply, interview or hire.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import threading
import time
import uuid
from collections import defaultdict, deque
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

SEED_DIR = Path(__file__).parent / "seed"
RATE_LIMIT_PER_MIN = int(os.getenv("GIGSIM_RATE_LIMIT_PER_MIN", "120"))
ERROR_RATE = float(os.getenv("GIGSIM_ERROR_RATE", "0.02"))
TOKEN = os.getenv("GIGSIM_API_TOKEN", "dev-gigsim-token")

app = FastAPI(title="GigSim stand-in", version="0.2.0")
_lock = threading.Lock()


class _DB:
    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self.jobs: dict[str, dict] = {}
        for j in json.loads((SEED_DIR / "jobs.json").read_text(encoding="utf-8")):
            self.jobs.setdefault(j["job_id"], j)  # exact re-posts collapse to the same id
        self.clients = {c["client_id"]: c for c in json.loads((SEED_DIR / "clients.json").read_text(encoding="utf-8"))}
        self.history = json.loads((SEED_DIR / "job_history.json").read_text(encoding="utf-8"))
        self.connects: dict[str, int] = defaultdict(lambda: int(os.getenv("GIGSIM_START_CONNECTS", "120")))
        self.proposals: dict[str, dict] = {}
        self.idem: dict[str, dict] = {}
        self.conversations: dict[str, dict] = {}
        self.events: list[dict] = []
        # Policy as of the 2 Nov 2026 "platform policy update" (the change request): bids above
        # the client's budget cost 4 extra Connects. GIGSIM_POLICY=2026-10-27 restores the old one.
        if os.getenv("GIGSIM_POLICY", "2026-11-02") == "2026-10-27":
            self.policy = {"version": "2026-10-27", "rules": ["no_off_platform_contact", "no_fabricated_experience", "no_guarantees",
                                                              "fair_automation"], "connects": {"boost_available": False, "surcharge_over_budget_usd": None}}
        else:
            self.policy = {"version": "2026-11-02", "rules": ["no_off_platform_contact", "no_fabricated_experience", "no_guarantees",
                                                              "fair_automation", "over_budget_bids_cost_extra_connects"],
                           "connects": {"boost_available": False, "surcharge_over_budget_usd": True, "surcharge_connects": 4}}
        self.calls: dict[str, deque] = defaultdict(deque)
        self.n_calls = 0


DB = _DB()


def _auth(authorization: str | None) -> str:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "missing bearer token")
    tok = authorization.removeprefix("Bearer ").strip()
    if tok != TOKEN and not tok.startswith("user-"):
        raise HTTPException(403, "bad token")
    return tok


@app.middleware("http")
async def limits(request: Request, call_next):
    if request.url.path.startswith(("/admin", "/health", "/docs", "/openapi")):
        return await call_next(request)
    tok = request.headers.get("authorization", "anon")
    now = time.time()
    with _lock:
        q = DB.calls[tok]
        while q and now - q[0] > 60:
            q.popleft()
        if len(q) >= RATE_LIMIT_PER_MIN:
            return JSONResponse({"detail": "rate limited"}, status_code=429, headers={"Retry-After": "5"})
        q.append(now)
        DB.n_calls += 1
        n = DB.n_calls
    # deterministic "occasional" server errors on read paths only
    if request.method == "GET" and ERROR_RATE > 0 and (int(hashlib.md5(f"{n}".encode()).hexdigest(), 16) % 1000) < ERROR_RATE * 1000:
        return JSONResponse({"detail": "upstream hiccup"}, status_code=503)
    return await call_next(request)


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "jobs": len(DB.jobs), "policy_version": DB.policy["version"]}


@app.post("/admin/reset")
def reset() -> dict:
    with _lock:
        DB.reset()
    return {"ok": True}


@app.post("/admin/policy")
def set_policy(body: dict) -> dict:
    """Used to simulate the 2 Nov 'platform policy update' change request."""
    with _lock:
        DB.policy = body
    return DB.policy


@app.get("/policy")
def policy(authorization: str | None = Header(None)) -> dict:
    _auth(authorization)
    return DB.policy


@app.get("/jobs")
def search_jobs(q: str = "", persona: str | None = None, limit: int = 20, offset: int = 0,
                authorization: str | None = Header(None)) -> dict:
    _auth(authorization)
    terms = [t for t in re.findall(r"\w+", q.lower()) if len(t) > 2]
    out = []
    for j in DB.jobs.values():
        if persona and j.get("persona_hint") != persona:
            continue
        hay = (j["title"] + " " + j["description"] + " " + " ".join(j["required_skills"])).lower()
        if terms and not any(t in hay for t in terms):
            continue
        out.append({k: j[k] for k in ("job_id", "title", "required_skills", "budget", "connects_cost", "posted_at", "client_id", "category")})
    out.sort(key=lambda x: x["posted_at"], reverse=True)
    return {"total": len(out), "items": out[offset: offset + min(limit, 50)]}


@app.get("/jobs/{job_id}")
def get_job(job_id: str, authorization: str | None = Header(None)) -> dict:
    _auth(authorization)
    if job_id not in DB.jobs:
        raise HTTPException(404, "job not found")
    j = dict(DB.jobs[job_id])
    j.pop("persona_hint", None)
    return j


@app.get("/clients/{client_id}/history")
def client_history(client_id: str, authorization: str | None = Header(None)) -> dict:
    _auth(authorization)
    c = DB.clients.get(client_id)
    if not c:
        raise HTTPException(404, "client not found")
    return {k: v for k, v in c.items() if k != "hidden_preferences"}


@app.get("/stats/pricing")
def pricing_stats(category: str, authorization: str | None = Header(None)) -> dict:
    _auth(authorization)
    prices = sorted(h["awarded_price"] for h in DB.history if h["category"] == category)
    if not prices:
        prices = sorted(h["awarded_price"] for h in DB.history)
    pct = lambda p: prices[min(len(prices) - 1, int(p * len(prices)))]  # noqa: E731
    return {"category": category, "n": len(prices), "p25": pct(0.25), "median": pct(0.5), "p75": pct(0.75)}


@app.get("/freelancers/{fid}/connects")
def connects(fid: str, authorization: str | None = Header(None)) -> dict:
    _auth(authorization)
    return {"freelancer_id": fid, "balance": DB.connects[fid]}


class ProposalIn(BaseModel):
    freelancer_id: str
    job_id: str
    cover_letter: str = Field(min_length=20, max_length=5000)
    bid_amount: float = Field(gt=0)
    screening_answers: list[str] = []
    boost: bool = False


def _connects_cost(job: dict, p: ProposalIn) -> int:
    cost = int(job["connects_cost"])
    pol = DB.policy.get("connects", {})
    if pol.get("surcharge_over_budget_usd") and p.bid_amount > job["budget"]["max"]:
        cost += int(pol.get("surcharge_connects", 4))
    if p.boost and pol.get("boost_available"):
        cost += int(pol.get("boost_connects", 6))
    return cost


@app.post("/proposals")
def create_draft(p: ProposalIn, authorization: str | None = Header(None),
                 idempotency_key: str | None = Header(None)) -> dict:
    _auth(authorization)
    if idempotency_key and idempotency_key in DB.idem:
        return DB.idem[idempotency_key]
    job = DB.jobs.get(p.job_id)
    if not job:
        raise HTTPException(404, "job not found")
    pid = "prop-" + uuid.uuid4().hex[:10]
    rec = {"proposal_id": pid, "status": "draft", **p.model_dump(), "connects_cost": _connects_cost(job, p),
           "created_at": time.time()}
    with _lock:
        DB.proposals[pid] = rec
        if idempotency_key:
            DB.idem[idempotency_key] = rec
    return rec


def _client_decision(job: dict, prop: dict) -> dict:
    """Simulated client with hidden preferences (deterministic per proposal text)."""
    client = DB.clients[job["client_id"]]
    pref = client["hidden_preferences"]
    text = prop["cover_letter"]
    low = text.lower()
    first = re.split(r"(?<=[.!?])\s", text.strip(), maxsplit=1)[0].lower()
    skills = job["required_skills"]
    coverage = sum(1 for s in skills if s.lower() in low) / max(1, len(skills))
    score = -1.2 + 2.2 * coverage
    if pref["dislikes_generic_openings"] and re.search(r"dear sir|perfect fit|passionate|hardworking|i have read your job", first):
        score -= 1.3
    if pref["wants_evidence"] and re.search(r"\d+\s?%|\d+ (stores|tickets|customers|hours|ms|s)\b|f1", low):
        score += 0.8
    if prop["bid_amount"] > job["budget"]["max"] * pref["budget_ceiling_factor"]:
        score -= 1.5
    if len(text.split()) > pref["max_words"]:
        score -= 0.7
    if re.search(r"guarantee|whatsapp|telegram|@\w+\.\w+", low):
        score -= 1.0
    p_reply = 1 / (1 + math.exp(-score))
    h = int(hashlib.sha256((prop["job_id"] + text).encode()).hexdigest(), 16)
    u1, u2 = (h % 1000) / 1000, ((h // 1000) % 1000) / 1000
    replied = u1 < p_reply
    hired = replied and u2 < p_reply * 0.55
    return {"replied": replied, "interview": replied and u2 < p_reply * 0.8, "hired": hired, "p_reply": round(p_reply, 3)}


@app.post("/proposals/{proposal_id}/submit")
def submit(proposal_id: str, authorization: str | None = Header(None),
           idempotency_key: str | None = Header(None)) -> dict:
    _auth(authorization)
    key = f"submit:{idempotency_key or proposal_id}"
    with _lock:
        if key in DB.idem:
            return DB.idem[key]
        prop = DB.proposals.get(proposal_id)
        if not prop:
            raise HTTPException(404, "proposal not found")
        if prop["status"] != "draft":
            return prop
        fid = prop["freelancer_id"]
        if DB.connects[fid] < prop["connects_cost"]:
            raise HTTPException(402, "not enough connects")
        DB.connects[fid] -= prop["connects_cost"]
        job = DB.jobs[prop["job_id"]]
        decision = _client_decision(job, prop)
        prop.update(status="submitted", submitted_at=time.time(), outcome=decision)
        DB.events.append({"type": "proposal_submitted", "proposal_id": proposal_id, "ts": time.time()})
        DB.events.append({"type": "proposal_viewed", "proposal_id": proposal_id, "ts": time.time()})
        if decision["replied"]:
            cid = "conv-" + proposal_id.removeprefix("prop-")
            ask = "Could you share availability for a 20-minute call this week?" if decision["interview"] else \
                "Thanks for the proposal. Can you clarify the timeline and what is included in the price?"
            DB.conversations[cid] = {"conversation_id": cid, "proposal_id": proposal_id, "job_id": job["job_id"],
                                     "client_id": job["client_id"], "freelancer_id": fid,
                                     "messages": [{"from": "client", "text": ask, "ts": time.time()}]}
            DB.events.append({"type": "client_replied", "proposal_id": proposal_id, "conversation_id": cid, "ts": time.time()})
            if decision["interview"]:
                DB.events.append({"type": "interview", "proposal_id": proposal_id, "ts": time.time()})
            if decision["hired"]:
                DB.events.append({"type": "hired", "proposal_id": proposal_id, "ts": time.time()})
        DB.idem[key] = prop
        return prop


@app.get("/proposals")
def list_proposals(freelancer_id: str, authorization: str | None = Header(None)) -> dict:
    _auth(authorization)
    return {"items": [p for p in DB.proposals.values() if p["freelancer_id"] == freelancer_id]}


@app.get("/events")
def events(since: float = 0, authorization: str | None = Header(None)) -> dict:
    _auth(authorization)
    return {"items": [e for e in DB.events if e["ts"] > since]}


@app.get("/conversations")
def list_conversations(freelancer_id: str, authorization: str | None = Header(None)) -> dict:
    _auth(authorization)
    return {"items": [c for c in DB.conversations.values() if c["freelancer_id"] == freelancer_id]}


class MessageIn(BaseModel):
    text: str = Field(min_length=1, max_length=4000)


@app.post("/conversations/{cid}/messages")
def send_message(cid: str, m: MessageIn, authorization: str | None = Header(None),
                 idempotency_key: str | None = Header(None)) -> dict[str, Any]:
    _auth(authorization)
    key = f"msg:{idempotency_key}" if idempotency_key else None
    with _lock:
        if key and key in DB.idem:
            return DB.idem[key]
        conv = DB.conversations.get(cid)
        if not conv:
            raise HTTPException(404, "conversation not found")
        msg = {"from": "freelancer", "text": m.text, "ts": time.time()}
        conv["messages"].append(msg)
        res = {"conversation_id": cid, "sent": msg}
        if key:
            DB.idem[key] = res
        return res


@app.post("/admin/client_message/{cid}")
def inject_client_message(cid: str, m: MessageIn) -> dict:
    """Test hook: simulate a new client message (e.g. one carrying an injection)."""
    conv = DB.conversations.get(cid)
    if not conv:
        raise HTTPException(404, "conversation not found")
    conv["messages"].append({"from": "client", "text": m.text, "ts": time.time()})
    return conv
