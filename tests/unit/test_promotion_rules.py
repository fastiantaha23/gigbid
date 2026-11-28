from agent.memory.promotion_rules import candidates_from_edit, promote_outcomes, promote_style, should_promote_style

BEFORE = "I am passionate about data. I built a churn model for a telecom client. Could we talk?"
AFTER = "I built a churn model for a telecom client. Could we talk?"


def test_candidates_from_edit():
    c = candidates_from_edit(BEFORE, AFTER)
    assert "cut_first_sentence" in c


def test_style_needs_three_separate_jobs():
    edits = [{"job_id": f"j{i}", "before": BEFORE, "after": AFTER} for i in range(2)]
    assert "cut_first_sentence" not in promote_style(edits)
    edits.append({"job_id": "j3", "before": BEFORE, "after": AFTER})
    assert "cut_first_sentence" in promote_style(edits)


def test_same_job_repeated_does_not_count_three_times():
    edits = [{"job_id": "same", "before": BEFORE, "after": AFTER} for _ in range(5)]
    assert not should_promote_style("cut_first_sentence", edits)


def test_contradiction_blocks_promotion():
    edits = [{"job_id": f"j{i}", "before": BEFORE, "after": AFTER} for i in range(3)]
    edits.append({"job_id": "j9", "before": "We fixed it. Plan follows.", "after": "We fixed it. Plan follows, quickly."})
    assert should_promote_style("cut_first_sentence", edits) is False


def test_outcome_rule():
    recs = [{"category": "RAG", "hint": "evidence-led", "replied": True}] * 4 + [{"category": "RAG", "hint": "generic", "replied": False}] * 4
    out = promote_outcomes(recs)
    assert out["RAG"][0]["hint"] == "evidence-led"
    assert promote_outcomes(recs[:3]) == {}   # fewer than 5 observations
