"""Job Analyst: untrusted job post -> JobSpec (no MCP access)."""
from __future__ import annotations

import re

from agent import guardrails, llm
from agent.handoffs import JobSpec
from agent.nodes.common import node
from rag.variants.base import requirements

HIDDEN = [(r"handover|document", "clear documentation and handover"), (r"existing|legacy|current stack", "works with the existing stack"),
          (r"ongoing|long[- ]term", "availability for ongoing work"), (r"fast|asap|urgent|quick", "fast turnaround"),
          (r"not sure|think we want|smart", "help scoping the problem before building")]


def offline(v: dict) -> JobSpec:
    job = v["job"]
    desc = job.get("description", "")
    clean = guardrails.strip_injection(desc)
    deliv = []
    m = re.search(r"Deliverables?:\s*([^.]+)", clean)
    if m:
        deliv = [d.strip() for d in m.group(1).split(",") if d.strip()]
    else:
        deliv = [s.strip() for s in re.split(r"(?<=[.!?])\s+", clean) if re.search(r"need|build|want", s, re.I)][:3]
    hidden = [label for pat, label in HIDDEN if re.search(pat, clean, re.I)]
    ind = re.search(r"We are an? ([a-z ]+?) business|Our ([a-z ]+?) team", clean)
    return JobSpec(job_id=job["job_id"], title=job["title"], deliverables=deliv, required_skills=job.get("required_skills", []),
                   requirements=requirements(job), budget_min=job.get("budget", {}).get("min"), budget_max=job.get("budget", {}).get("max"),
                   timeline_days=job.get("duration_days"), screening_questions=job.get("screening_questions", []),
                   hidden_needs=hidden, category=job.get("category"),
                   client_industry=(ind.group(1) or ind.group(2)).strip() if ind else None,
                   injection_detected=bool(guardrails.detect_injection(desc)))


@node("job_analyst")
async def job_analyst(state: dict) -> dict:
    job = state["job"]
    meta = {k: job.get(k) for k in ("job_id", "title", "required_skills", "budget", "duration_days", "category")}
    spec = llm.structured("analyst", "analyst", {"job_meta": meta, "job_post": guardrails.delimit("job_post", job.get("description", "")),
                                                 "job": job}, JobSpec, offline)
    return {"job_spec": spec.model_dump(), "analyses_done": ["job_analyst"]}
