"""Pricing Strategist: bid from market statistics, client budget/spend and the user's floor;
decides whether the Connects cost is worth it. All rules come from config (bidding.*),
including the 2 Nov policy update (over-budget surcharge)."""
from __future__ import annotations

from agent import llm, settings
from agent.handoffs import PriceQuote
from agent.mcp_client import call_tool
from agent.nodes.common import node, persona_profile

USD_PER_CONNECT = 0.15


def active_updates(policy: dict) -> list[dict]:
    ups = [u for u in settings.get("bidding.policy_updates", []) if u.get("enabled")]
    # GigSim also advertises the rule; trust whichever is stricter
    if (policy.get("connects") or {}).get("surcharge_over_budget_usd") and not ups:
        ups = [{"id": "gigsim-policy", "surcharge_connects_if_over_budget": policy["connects"].get("surcharge_connects", 4)}]
    return ups


def offline(v: dict) -> PriceQuote:
    job, stats, prof, fit, policy = v["job"], v["stats"], v["profile"], v["fit_score"], v["policy"]
    floor = prof["minimum_project_budget_usd"] * float(settings.get("bidding.price_floor_multiplier", 1.0))
    bmin, bmax = job["budget"].get("min") or 0, job["budget"].get("max") or 0
    median = stats.get("median") or prof["hourly_rate_usd"] * 30
    hours = (job.get("duration_days") or 14) * 2.5
    rate_based = prof["hourly_rate_usd"] * hours
    target = 0.5 * median + 0.5 * rate_based
    target *= 0.9 + 0.2 * fit  # stronger fit -> closer to the top of the band
    rationale = [f"market median ${median:.0f} (n={stats.get('n')})", f"rate-based ${rate_based:.0f} ({hours:.0f} h x ${prof['hourly_rate_usd']})"]
    amount = target
    if settings.get("bidding.respect_budget_ceiling", True) and bmax:
        if amount > bmax:
            rationale.append(f"capped at client budget ${bmax}")
        amount = min(amount, bmax)
    if bmin and amount < bmin:
        amount = bmin
        rationale.append(f"raised to client minimum ${bmin}")
    if amount < floor:
        amount = floor
        rationale.append(f"raised to your floor ${floor:.0f}")
    connects = int(job.get("connects_cost", 0))
    for u in active_updates(policy):
        if bmax and amount > bmax and u.get("surcharge_connects_if_over_budget"):
            connects += int(u["surcharge_connects_if_over_budget"])
            rationale.append(f"policy {u['id']}: +{u['surcharge_connects_if_over_budget']} Connects (bid over budget)")
    amount = round(amount, -1) or round(amount)
    if settings.get("bidding.respect_budget_ceiling", True) and bmax and amount > bmax:
        amount = float(bmax)  # rounding must never push the bid over the client's ceiling
    amount = max(amount, floor)
    p_win = 0.04 + 0.22 * fit
    ev = p_win * amount
    worth = ev / max(1, connects) >= float(settings.get("bidding.min_expected_value_per_connect_usd", 1.5))
    rationale.append(f"expected value ${ev:.0f} = p(win) {p_win:.2f} x ${amount:.0f}; {connects} Connects (~${connects * USD_PER_CONNECT:.2f})")
    return PriceQuote(amount=amount, connects_cost=connects, connects_worth_it=worth,
                      expected_value_usd=round(ev, 2), rationale=rationale)


@node("pricing")
async def pricing(state: dict) -> dict:
    job, tenant = state["job"], state["tenant"]
    stats = await call_tool("pricing", "get_pricing_stats", {"user_id": tenant, "category": job.get("category") or job["title"]})
    policy = await call_tool("pricing", "get_policy", {"user_id": tenant})
    prof = persona_profile(state["persona"])
    q = llm.structured("pricing", "pricing", {"stats": stats, "budget": job.get("budget"), "client": state.get("client"),
                                              "floor": prof["minimum_project_budget_usd"], "rate": prof["hourly_rate_usd"],
                                              "fit": state["fit_report"]["score"], "connects": job.get("connects_cost"),
                                              "policy_updates": active_updates(policy), "rules": settings.get("bidding"),
                                              "job": job, "profile": prof, "fit_score": state["fit_report"]["score"], "policy": policy},
                       PriceQuote, offline)
    out: dict = {"price_quote": q.model_dump()}
    if not q.connects_worth_it:
        out["decision"] = {**state["decision"], "action": "watch", "reasons": state["decision"]["reasons"] + ["Connects cost not worth the expected value"]}
        out["status"] = "watch"
    return out
