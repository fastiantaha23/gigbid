"""Fit Matcher: every requirement -> portfolio evidence (Portfolio MCP), fit score with reasons."""
from __future__ import annotations

import asyncio

from agent import llm
from agent.handoffs import EvidenceItem, FitReport, RequirementMatch
from agent.mcp_client import call_tool
from agent.nodes.common import node
from rag.variants.base import requirements


def offline(v: dict) -> FitReport:
    job, hits = v["job"], v["hits"]
    skills = set(s.lower() for s in job.get("required_skills", []))
    matrix, matched, ev_ids = [], [], []
    for req, items in hits.items():
        ev = [EvidenceItem(**{k: i.get(k) for k in EvidenceItem.model_fields if k in i}) for i in items]
        matrix.append(RequirementMatch(requirement=req, evidence=ev, supported=bool(ev)))
        if ev and req.lower() in skills:
            matched.append(req)
        ev_ids += [e.id for e in ev if e.id not in ev_ids]
    missing = [s for s in job.get("required_skills", []) if s not in matched]
    n_sk = max(1, len(skills))
    n_other = max(1, len(matrix) - len(skills))
    sk_part = len(matched) / n_sk
    other = [m for m in matrix if m.requirement.lower() not in skills]
    other_part = (sum(m.supported for m in other) / n_other) if other else sk_part
    score = round(0.7 * sk_part + 0.3 * other_part, 3)
    reasons = [f"{len(matched)}/{len(skills)} required skills evidenced"]
    if missing:
        reasons.append("no evidence for: " + ", ".join(missing))
    if other:
        reasons.append(f"{sum(m.supported for m in other)}/{len(other)} deliverable requirements evidenced")
    return FitReport(score=score, matched_skills=matched, missing_skills=missing, evidence_ids=ev_ids[:12], matrix=matrix, reasons=reasons)


@node("fit_matcher")
async def fit_matcher(state: dict) -> dict:
    job, persona = state["job"], state["persona"]
    reqs = requirements(job)

    async def one(r: str):
        res = await call_tool("fit_matcher", "search_evidence", {"requirement": r, "k": 3, "persona": persona})
        return r, res["items"]

    hits = dict(await asyncio.gather(*(one(r) for r in reqs)))
    rep = llm.structured("fit_matcher", "fit_matcher", {"requirements": reqs, "evidence": {r: [i["id"] + ": " + i["snippet"][:120] for i in v]
                                                                                           for r, v in hits.items()},
                                                        "job": job, "hits": hits}, FitReport, offline)
    evidence = []
    seen = set()
    for items in hits.values():
        for i in items:
            if i["id"] not in seen:
                seen.add(i["id"])
                evidence.append(i)
    return {"fit_report": rep.model_dump(), "evidence": evidence, "analyses_done": ["fit_matcher"]}
