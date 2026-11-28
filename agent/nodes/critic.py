"""Critic: grounding, personalisation, length, screening answers. Sends back at most twice."""
from __future__ import annotations

import re

from agent import llm, settings
from agent.handoffs import Critique
from agent.nodes.common import node


def offline(v: dict) -> Critique:
    d, spec = v["draft_obj"], v["spec"]
    text = d["cover_letter"]
    words = len(re.sub(r"\[[\w-]+\]", "", text).split())
    max_words = int(settings.get("thresholds.max_proposal_words", 220))
    claims = d.get("claims", [])
    factual = [c for c in claims if c["status"] != "non_factual"]
    cited = sum(1 for c in factual if c.get("evidence_ids"))
    grounding = cited / max(1, len(factual))
    first = re.split(r"(?<=[.!?])\s", text.strip(), maxsplit=1)[0].lower()
    skills = spec.get("required_skills", [])
    mentioned = [s for s in skills if s.lower() in text.lower()]
    personal = (0.5 if not re.search(r"dear|passionate|perfect fit|hardworking|i have read", first) else 0.0) + \
        0.5 * (len(mentioned) / max(1, len(skills)))
    length = 1.0 if words <= max_words else max(0.0, 1 - (words - max_words) / max_words)
    screening = 1.0 if len(d.get("screening_answers", [])) >= len(spec.get("screening_questions", [])) else 0.0
    reasons = []
    if grounding < 0.8:
        reasons.append(f"grounding: only {cited}/{len(factual)} factual claims cite evidence")
    if personal < 0.6:
        missing = [s for s in skills if s not in mentioned]
        reasons.append("personalisation: required skills not addressed: " + ", ".join(missing[:5]))
    if length < 1.0:
        reasons.append(f"too long: {words} words > {max_words}")
    if screening < 1.0:
        reasons.append("screening questions unanswered")
    return Critique(passed=not reasons, reasons=reasons,
                    scores={"grounding": round(grounding, 3), "personalisation": round(personal, 3), "length": round(length, 3), "screening": screening})


@node("critic")
async def critic(state: dict) -> dict:
    c = llm.structured("critic", "critic", {"max_words": settings.get("thresholds.max_proposal_words", 220), "draft": state["draft"]["cover_letter"],
                                            "claims": state["draft"].get("claims", []), "job_spec": state["job_spec"],
                                            "draft_obj": state["draft"], "spec": state["job_spec"]}, Critique, offline)
    rev = state.get("revisions", 0)
    out = {"critiques": [{**c.model_dump(), "revision": rev}]}
    if not c.passed and rev < int(settings.get("budgets.max_revisions", 2)):
        out["revisions"] = rev + 1
    return out


def route_after_critic(state: dict) -> str:
    last = state["critiques"][-1]
    if state.get("status") in ("needs_attention", "dead_letter"):
        return "end"
    if not last["passed"] and last["revision"] < int(settings.get("budgets.max_revisions", 2)):
        return "writer"
    return "compliance"
