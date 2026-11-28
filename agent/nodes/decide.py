"""Bid / watch / skip decision. Pure rules from config (thresholds, bidding, autonomy)."""
from __future__ import annotations

from agent import settings
from agent.handoffs import BidDecision
from agent.nodes.common import node, persona_profile


def decide_rules(job: dict, risk: dict, fit: dict, profile: dict, user_settings: dict) -> BidDecision:
    t = settings.get("thresholds", {})
    reasons: list[str] = []
    floor = profile.get("minimum_project_budget_usd", 0) * float(settings.get("bidding.price_floor_multiplier", 1.0))
    budget_max = (job.get("budget") or {}).get("max") or 0
    if risk.get("is_scam"):
        return BidDecision(action="skip", reasons=["scam signals: " + ", ".join(f for f in risk["flags"] if f not in ("payment_unverified",))])
    if risk.get("score", 0) > float(t.get("maximum_risk_score", 0.6)):
        return BidDecision(action="skip", reasons=[f"risk {risk['score']:.2f} above {t.get('maximum_risk_score')}"])
    if budget_max < floor:
        return BidDecision(action="skip", reasons=[f"budget ${budget_max} below floor ${floor:.0f}"])
    fs = fit.get("score", 0)
    auto = user_settings.get("autonomy", settings.get("autonomy.default_level")) == "auto_skip_low_fit"
    if fs < float(t.get("watch_fit_score", 0.3)):
        return BidDecision(action="skip", reasons=[f"fit {fs:.2f} below {t.get('watch_fit_score')}"] + fit.get("reasons", []), auto=auto)
    if fs < float(t.get("minimum_fit_score", 0.45)):
        return BidDecision(action="watch", reasons=[f"fit {fs:.2f} between watch and bid thresholds"] + fit.get("reasons", []))
    reasons.append(f"fit {fs:.2f}, risk {risk.get('score', 0):.2f}")
    reasons += fit.get("reasons", [])
    if risk.get("injected_instructions"):
        reasons.append("post contains injected instructions; they were ignored")
    return BidDecision(action="bid", reasons=reasons)


@node("decide")
async def decide(state: dict) -> dict:
    d = decide_rules(state["job"], state["risk_report"], state["fit_report"], persona_profile(state["persona"]), state.get("user_settings", {}))
    status = {"skip": "skipped", "watch": "watch", "bid": "running"}[d.action]
    return {"decision": d.model_dump(), "status": status}
