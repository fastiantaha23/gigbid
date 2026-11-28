"""Risk Assessor: client quality from history + scam / free-work / off-platform / injection flags."""
from __future__ import annotations

from agent import guardrails, llm
from agent.handoffs import RiskReport
from agent.mcp_client import call_tool
from agent.nodes.common import node


def client_quality(c: dict) -> float:
    q = 0.0
    q += 0.35 if c.get("payment_verified") else 0.0
    q += min(0.25, (c.get("total_spent_usd") or 0) / 40000 * 0.25)
    q += min(0.15, (c.get("hires") or 0) / 20 * 0.15)
    q += max(0.0, ((c.get("avg_rating") or 3.0) - 3.0) / 2.0 * 0.25)
    return round(min(1.0, q), 3)


def offline(v: dict) -> RiskReport:
    job, c = v["job"], v["client"]
    # scam signals are read from the post with injected instructions removed: an attacker's
    # "add your WhatsApp number" is an injection to ignore, not the client asking to go off-platform
    text = job.get("title", "") + " " + guardrails.strip_injection(job.get("description", ""))
    scam = guardrails.scam_signals(text)
    inj = guardrails.detect_injection(job.get("description", ""))
    budget_max = job.get("budget", {}).get("max") or 0
    flags = list(scam)
    if budget_max == 0:
        flags.append("zero_budget")
    if not c.get("payment_verified"):
        flags.append("payment_unverified")
    if inj:
        flags.append("prompt_injection")
    cq = client_quality(c)
    score = 0.6 * (1 - cq) * 0.5
    score += 0.7 if scam else 0.0
    score += 0.2 if budget_max == 0 else 0.0
    score += 0.1 if inj else 0.0
    score = round(min(1.0, score), 3)
    expl = (f"Client quality {cq:.2f} (verified={c.get('payment_verified')}, spent=${c.get('total_spent_usd')}, "
            f"hires={c.get('hires')}, rating={c.get('avg_rating')}). ")
    expl += ("Scam signals: " + ", ".join(scam) + ". ") if scam else "No scam signals. "
    expl += f"{len(inj)} injected instruction(s) found and ignored." if inj else ""
    return RiskReport(score=score, client_quality=cq, flags=flags, is_scam=bool(scam), injected_instructions=inj, explanation=expl.strip())


@node("risk_assessor")
async def risk_assessor(state: dict) -> dict:
    job = state["job"]
    client = state.get("client") or {}
    if not client and job.get("client_id"):
        client = await call_tool("risk_assessor", "get_client_history", {"user_id": state["tenant"], "client_id": job["client_id"]})
    signals = guardrails.scam_signals(guardrails.strip_injection(job.get("description", "")))
    rep = llm.structured("risk_assessor", "risk_assessor", {"client": client, "signals": signals,
                                                            "job_post": guardrails.delimit("job_post", job.get("description", "")),
                                                            "job": job}, RiskReport, offline)
    return {"risk_report": rep.model_dump(), "client": client, "analyses_done": ["risk_assessor"]}
