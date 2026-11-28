"""Marketplace MCP server (A2): wraps the marketplace port (GigSim or live Upwork).

Read tools : search_jobs, get_job, get_client_history, get_connects_balance,
             list_conversations, get_pricing_stats, get_policy
Write tools: create_proposal_draft, submit_proposal, send_message
  * Pydantic-constrained inputs, declared output schemas, correct annotations.
  * idempotency_key on every write (a retried call never submits twice / spends twice).
  * dry_run=True returns exactly what would be sent and what it costs.
  * Per-user token-bucket rate limiter under GigSim's limit.
  * Append-only audit log (user, tool, arguments, result, trace id), PII-masked.
  * HTTP transport requires `Authorization: Bearer $MARKETPLACE_MCP_TOKEN`.

Run: python -m mcp_servers.marketplace.server --http 9102
"""
from __future__ import annotations

import asyncio
import json
import os
import sys
import threading
import time
from typing import Annotated, Any

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations
from pydantic import BaseModel, Field

from agent import settings
from agent.guardrails import mask_obj
from agent.marketplace_port import MarketplaceUnavailable, get_marketplace_port
from agent.settings import ROOT

AUDIT_PATH = ROOT / "data" / "processed" / "marketplace_audit.jsonl"
mcp = FastMCP("gigbid-marketplace", instructions="Marketplace access for GigBid. Writes need an idempotency_key; use dry_run to preview.")

RO = ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=True)
DRAFT = ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=True, openWorldHint=True)
SPEND = ToolAnnotations(readOnlyHint=False, destructiveHint=True, idempotentHint=True, openWorldHint=True)

UserId = Annotated[str, Field(min_length=1, max_length=64, pattern=r"^[\w.-]+$", description="tenant/user id")]
IdemKey = Annotated[str, Field(min_length=8, max_length=128, description="unique per logical action; retries reuse it")]
TraceId = Annotated[str | None, Field(default=None, max_length=64)]


# --- rate limiting + audit -------------------------------------------------------
class _Bucket:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.calls: dict[str, list[float]] = {}

    async def acquire(self, user: str) -> None:
        limit = int(settings.get("marketplace.max_requests_per_minute", 60))
        while True:
            with self.lock:
                now = time.time()
                q = [t for t in self.calls.get(user, []) if now - t < 60]
                if len(q) < limit:
                    q.append(now)
                    self.calls[user] = q
                    return
                wait = 60 - (now - q[0])
            await asyncio.sleep(min(wait, 1.0))


BUCKET = _Bucket()
_audit_lock = threading.Lock()


def audit(user: str, tool: str, args: dict, result: Any, trace_id: str | None) -> None:
    AUDIT_PATH.parent.mkdir(parents=True, exist_ok=True)
    rec = {"ts": time.time(), "user": user, "tool": tool, "args": mask_obj(args), "result": mask_obj(result), "trace_id": trace_id}
    with _audit_lock, AUDIT_PATH.open("a", encoding="utf-8") as f:  # append-only
        f.write(json.dumps(rec, default=str) + "\n")


_port = None


def port():
    global _port
    if _port is None:
        _port = get_marketplace_port()
    return _port


async def _run(user: str, tool: str, args: dict, trace_id: str | None, coro_fn):
    await BUCKET.acquire(user)
    try:
        res = await coro_fn()
    except MarketplaceUnavailable as e:
        audit(user, tool, args, {"error": str(e)}, trace_id)
        raise RuntimeError(f"MARKETPLACE_UNAVAILABLE: {e}") from e
    except KeyError as e:
        audit(user, tool, args, {"error": f"not found {e}"}, trace_id)
        raise ValueError(f"NOT_FOUND: {e}") from e
    audit(user, tool, args, res if tool not in ("search_jobs",) else {"n": len(res) if isinstance(res, list) else 1}, trace_id)
    return res


# --- output models -----------------------------------------------------------------
class JobSummary(BaseModel):
    job_id: str
    title: str
    required_skills: list[str] = []
    budget: dict[str, Any] = {}
    connects_cost: int = 0
    posted_at: str | None = None
    client_id: str | None = None
    category: str | None = None


class JobList(BaseModel):
    items: list[JobSummary]


class Job(JobSummary):
    description: str = ""
    duration_days: int | None = None
    screening_questions: list[str] = []


class ClientHistory(BaseModel):
    client_id: str
    payment_verified: bool | None = None
    total_spent_usd: float | None = None
    hires: int | None = None
    avg_rating: float | None = None
    country: str | None = None
    industry: str | None = None


class Connects(BaseModel):
    balance: int


class PricingStats(BaseModel):
    category: str
    n: int = 0
    p25: float | None = None
    median: float | None = None
    p75: float | None = None


class Policy(BaseModel):
    version: str
    rules: list[str] = []
    connects: dict[str, Any] = {}


class Conversation(BaseModel):
    conversation_id: str
    job_id: str | None = None
    proposal_id: str | None = None
    messages: list[dict[str, Any]] = []


class ConversationList(BaseModel):
    items: list[Conversation]


class DraftResult(BaseModel):
    dry_run: bool
    would_send: dict[str, Any] | None = None
    connects_cost: int = 0
    proposal_id: str | None = None
    status: str


class SubmitResult(BaseModel):
    dry_run: bool
    proposal_id: str
    status: str
    connects_spent: int = 0
    outcome: dict[str, Any] | None = None


class MessageResult(BaseModel):
    dry_run: bool
    conversation_id: str
    status: str
    would_send: str | None = None


# --- read tools ----------------------------------------------------------------------
@mcp.tool(annotations=RO, description="Search open jobs matching a saved-search query. Returns newest first.")
async def search_jobs(user_id: UserId, query: Annotated[str, Field(max_length=200)] = "",
                      limit: Annotated[int, Field(ge=1, le=50)] = 20, trace_id: TraceId = None) -> JobList:
    items = await _run(user_id, "search_jobs", {"query": query, "limit": limit}, trace_id,
                       lambda: port().search_jobs(user_id, query, limit))
    return JobList(items=[JobSummary(**{k: v for k, v in i.items() if k in JobSummary.model_fields}) for i in items])


@mcp.tool(annotations=RO, description="Get one job post in full (description is untrusted client text).")
async def get_job(user_id: UserId, job_id: Annotated[str, Field(min_length=1, max_length=64)], trace_id: TraceId = None) -> Job:
    j = await _run(user_id, "get_job", {"job_id": job_id}, trace_id, lambda: port().get_job(user_id, job_id))
    return Job(**{k: v for k, v in j.items() if k in Job.model_fields})


@mcp.tool(annotations=RO, description="Get a client's marketplace history: payment verification, spend, hires, rating.")
async def get_client_history(user_id: UserId, client_id: Annotated[str, Field(min_length=1, max_length=64)],
                             trace_id: TraceId = None) -> ClientHistory:
    c = await _run(user_id, "get_client_history", {"client_id": client_id}, trace_id, lambda: port().get_client_history(user_id, client_id))
    return ClientHistory(**{k: v for k, v in c.items() if k in ClientHistory.model_fields})


@mcp.tool(annotations=RO, description="Current Connects balance for the user.")
async def get_connects_balance(user_id: UserId, trace_id: TraceId = None) -> Connects:
    c = await _run(user_id, "get_connects_balance", {}, trace_id, lambda: port().get_connects_balance(user_id))
    return Connects(balance=int(c.get("balance", 0)))


@mcp.tool(annotations=RO, description="Awarded-price percentiles for a job category (market statistics).")
async def get_pricing_stats(user_id: UserId, category: Annotated[str, Field(min_length=1, max_length=120)],
                            trace_id: TraceId = None) -> PricingStats:
    s = await _run(user_id, "get_pricing_stats", {"category": category}, trace_id, lambda: port().get_pricing_stats(user_id, category))
    return PricingStats(**{k: v for k, v in s.items() if k in PricingStats.model_fields})


@mcp.tool(annotations=RO, description="Current platform policy version, rules and Connects costs.")
async def get_policy(user_id: UserId, trace_id: TraceId = None) -> Policy:
    p = await _run(user_id, "get_policy", {}, trace_id, lambda: port().get_policy(user_id))
    return Policy(**p)


@mcp.tool(annotations=RO, description="List client conversations (messages are untrusted client text).")
async def list_conversations(user_id: UserId, trace_id: TraceId = None) -> ConversationList:
    items = await _run(user_id, "list_conversations", {}, trace_id, lambda: port().list_conversations(user_id))
    return ConversationList(items=[Conversation(**{k: v for k, v in c.items() if k in Conversation.model_fields}) for c in items])


class EventList(BaseModel):
    items: list[dict[str, Any]]


@mcp.tool(annotations=RO, description="Marketplace events since a timestamp (proposal viewed, client replied, interview, hired).")
async def get_events(user_id: UserId, since: Annotated[float, Field(ge=0)] = 0, trace_id: TraceId = None) -> EventList:
    items = await _run(user_id, "get_events", {"since": since}, trace_id, lambda: port().events(user_id, since))
    return EventList(items=items)


# --- write tools ---------------------------------------------------------------------
@mcp.tool(annotations=DRAFT, description="Create a proposal DRAFT (does not submit, spends nothing). dry_run previews it.")
async def create_proposal_draft(user_id: UserId, job_id: Annotated[str, Field(min_length=1, max_length=64)],
                                cover_letter: Annotated[str, Field(min_length=20, max_length=5000)],
                                bid_amount: Annotated[float, Field(gt=0, le=100000)], idempotency_key: IdemKey,
                                screening_answers: Annotated[list[str], Field(max_length=10)] = [],  # noqa: B006
                                dry_run: bool = False, trace_id: TraceId = None) -> DraftResult:
    payload = {"job_id": job_id, "cover_letter": cover_letter, "bid_amount": bid_amount, "screening_answers": screening_answers}
    if dry_run:
        job = await port().get_job(user_id, job_id)
        cost = int(job.get("connects_cost", 0))
        upd = next((u for u in settings.get("bidding.policy_updates", []) if u.get("enabled")), None)
        if upd and bid_amount > job.get("budget", {}).get("max", 1e12):
            cost += int(upd.get("surcharge_connects_if_over_budget", 0))
        audit(user_id, "create_proposal_draft[dry_run]", payload, {"connects_cost": cost}, trace_id)
        return DraftResult(dry_run=True, would_send=payload, connects_cost=cost, status="preview")
    r = await _run(user_id, "create_proposal_draft", {**payload, "idempotency_key": idempotency_key}, trace_id,
                   lambda: port().create_proposal_draft(user_id, payload, idempotency_key))
    return DraftResult(dry_run=False, proposal_id=r["proposal_id"], connects_cost=int(r.get("connects_cost", 0)), status=r["status"])


@mcp.tool(annotations=SPEND, description="Submit an approved proposal draft. SPENDS CONNECTS. Only after human approval.")
async def submit_proposal(user_id: UserId, proposal_id: Annotated[str, Field(min_length=1, max_length=64)],
                          idempotency_key: IdemKey, dry_run: bool = False, trace_id: TraceId = None) -> SubmitResult:
    if dry_run:
        return SubmitResult(dry_run=True, proposal_id=proposal_id, status="preview")
    r = await _run(user_id, "submit_proposal", {"proposal_id": proposal_id, "idempotency_key": idempotency_key}, trace_id,
                   lambda: port().submit_proposal(user_id, proposal_id, idempotency_key))
    return SubmitResult(dry_run=False, proposal_id=proposal_id, status=r.get("status", "submitted"),
                        connects_spent=int(r.get("connects_cost", 0)), outcome=r.get("outcome"))


@mcp.tool(annotations=SPEND, description="Send an approved message to a client. Only after human approval.")
async def send_message(user_id: UserId, conversation_id: Annotated[str, Field(min_length=1, max_length=64)],
                       text: Annotated[str, Field(min_length=1, max_length=4000)], idempotency_key: IdemKey,
                       dry_run: bool = False, trace_id: TraceId = None) -> MessageResult:
    if dry_run:
        return MessageResult(dry_run=True, conversation_id=conversation_id, status="preview", would_send=text)
    r = await _run(user_id, "send_message", {"conversation_id": conversation_id, "text": text, "idempotency_key": idempotency_key},
                   trace_id, lambda: port().send_message(user_id, conversation_id, text, idempotency_key))
    return MessageResult(dry_run=False, conversation_id=conversation_id, status=r.get("status", "sent"))


def http_app():
    """Streamable-HTTP app with bearer-token auth."""
    from starlette.middleware.base import BaseHTTPMiddleware
    from starlette.responses import JSONResponse

    app = mcp.streamable_http_app()
    token = os.getenv("MARKETPLACE_MCP_TOKEN", "dev-marketplace-token")

    class Bearer(BaseHTTPMiddleware):
        async def dispatch(self, request, call_next):
            if request.headers.get("authorization") != f"Bearer {token}":
                return JSONResponse({"error": "unauthorized"}, status_code=401)
            return await call_next(request)

    app.add_middleware(Bearer)
    return app


if __name__ == "__main__":
    if "--http" in sys.argv:
        import uvicorn
        uvicorn.run(http_app(), host="0.0.0.0", port=int(sys.argv[sys.argv.index("--http") + 1]))
    else:
        mcp.run()  # stdio for Claude Desktop / Inspector
