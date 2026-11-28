"""Scout: run saved searches, deduplicate (job id + content hash), queue new jobs.

Called by the worker on each saved search's schedule (not a graph node: it *feeds* bid-graph
threads, one per new job). Read-only marketplace access via MCP.
"""
from __future__ import annotations

import hashlib
import re

from agent import db
from agent.mcp_client import call_tool


def content_hash(job: dict) -> str:
    norm = re.sub(r"\W+", " ", (job.get("title", "") + " " + " ".join(sorted(job.get("required_skills", [])))).lower()).strip()
    return hashlib.sha1(norm.encode()).hexdigest()[:16]


async def scout(tenant: str, searches: list[str], limit: int = 20) -> dict:
    seen_ids = {r["job_id"] for r in db.q("SELECT job_id FROM job_runs WHERE tenant=?", (tenant,))}
    seen_hash = {r["summary"] for r in db.q("SELECT summary FROM job_runs WHERE tenant=? AND status='queued_hash'", (tenant,))}
    new, dups = [], 0
    for s in searches:
        res = await call_tool("scout", "search_jobs", {"user_id": tenant, "query": s, "limit": limit})
        for j in res["items"]:
            h = content_hash(j)
            if j["job_id"] in seen_ids or h in seen_hash:
                dups += 1
                continue
            seen_ids.add(j["job_id"])
            seen_hash.add(h)
            new.append(j)
    return {"new": new, "duplicates": dups}
