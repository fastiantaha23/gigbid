from agent import settings
from agent.nodes.decide import decide_rules
from agent.nodes.pricing import offline as price

PROFILE = {"minimum_project_budget_usd": 300, "hourly_rate_usd": 35}
JOB = {"job_id": "j", "title": "t", "budget": {"min": 500, "max": 1000}, "duration_days": 14, "connects_cost": 8}


def test_scam_is_skipped():
    d = decide_rules(JOB, {"is_scam": True, "flags": ["unpaid_work"], "score": 0.9}, {"score": 1.0}, PROFILE, {})
    assert d.action == "skip" and "scam" in d.reasons[0]


def test_low_fit_skip_mid_watch_high_bid():
    risk = {"is_scam": False, "flags": [], "score": 0.1}
    assert decide_rules(JOB, risk, {"score": 0.1}, PROFILE, {}).action == "skip"
    assert decide_rules(JOB, risk, {"score": 0.4}, PROFILE, {}).action == "watch"
    assert decide_rules(JOB, risk, {"score": 0.9}, PROFILE, {}).action == "bid"


def test_budget_below_floor_skips():
    d = decide_rules({**JOB, "budget": {"min": 20, "max": 60}}, {"is_scam": False, "flags": [], "score": 0.1}, {"score": 1.0}, PROFILE, {})
    assert d.action == "skip" and "floor" in d.reasons[0]


def test_price_never_above_ceiling_or_below_floor():
    q = price({"job": JOB, "stats": {"median": 5000, "n": 10}, "profile": PROFILE, "fit_score": 1.0, "policy": {}})
    assert q.amount <= 1000
    q2 = price({"job": {**JOB, "budget": {"min": 0, "max": 2000}}, "stats": {"median": 10, "n": 3}, "profile": PROFILE, "fit_score": 0.0, "policy": {}})
    assert q2.amount >= 300


def test_policy_surcharge_from_config_when_over_budget():
    settings.config()["bidding"]["respect_budget_ceiling"] = False
    try:
        q = price({"job": JOB, "stats": {"median": 5000, "n": 10}, "profile": PROFILE, "fit_score": 1.0, "policy": {}})
        assert q.amount > 1000 and q.connects_cost == 8 + 4
        assert any("2026-11-02" in r for r in q.rationale)
    finally:
        settings.config()["bidding"]["respect_budget_ceiling"] = True
