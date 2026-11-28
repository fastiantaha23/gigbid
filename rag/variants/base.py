"""Shared helpers for retrieval variants. Every variant exposes
`retrieve(corpus, job, k) -> list[{"id", "score"}]` (item level, best first)."""
from __future__ import annotations

import math
import re

from agent.guardrails import strip_injection


def job_query(job: dict) -> str:
    return f"{job.get('title', '')}. {strip_injection(job.get('description', ''))}"


def requirements(job: dict) -> list[str]:
    """Atomic requirements: listed skills + requirement-bearing sentences (injection stripped)."""
    reqs = list(job.get("required_skills", []))
    desc = strip_injection(job.get("description", ""))
    for s in re.split(r"(?<=[.!?])\s+|\n", desc):
        s = s.strip()
        if len(s) > 12 and re.search(r"need|must|want|deliverable|build|phase|looking for|problem|require", s, re.I):
            reqs.append(s)
    seen, out = set(), []
    for r in reqs:
        if r.lower() not in seen:
            seen.add(r.lower())
            out.append(r)
    return out[:10]


def rrf(lists: list[list[str]], k: int = 60) -> dict[str, float]:
    out: dict[str, float] = {}
    for lst in lists:
        for rank, iid in enumerate(lst):
            out[iid] = out.get(iid, 0.0) + 1.0 / (k + rank + 1)
    return out


def top(scores: dict[str, float], k: int) -> list[dict]:
    return [{"id": i, "score": round(s, 5)} for i, s in sorted(scores.items(), key=lambda x: -x[1])[:k]]


def ranked(scores: dict[str, float]) -> list[str]:
    return [i for i, _ in sorted(scores.items(), key=lambda x: -x[1])]


def sigmoid(x: float) -> float:
    return 1 / (1 + math.exp(-x))
