from rag.verify import enforce, split_claims, unsupported_rate, verify_claims

EV = [{"id": "ai_ml-case-x", "text": "# Churn\nApproach: I delivered it with Python, scikit-learn, XGBoost.\nResult: Cut false negatives by 18%."}]
VOCAB = ["Python", "scikit-learn", "XGBoost", "Kubernetes", "years"]


def test_split_claims():
    assert len(split_claims("I built X. I used Y; I shipped Z. Could we talk?")) == 4


def test_supported_and_unsupported():
    res = verify_claims("I cut false negatives by 18% with XGBoost. I have 9 years of experience. I deployed it on Kubernetes. "
                        "Could we have a call?", EV, VOCAB)
    st = [r["status"] for r in res]
    assert st[0] in ("supported", "partly_supported")
    assert st[1] == "unsupported"          # invented years of experience
    assert st[2] == "unsupported"          # tool not in evidence
    assert st[3] == "non_factual"


def test_changed_number_is_unsupported():
    assert verify_claims("I cut false negatives by 45%.", EV, VOCAB)[0]["status"] == "unsupported"


def test_enforce_removes_unsupported_only():
    text = "I cut false negatives by 18% with XGBoost. I have 9 years of experience."
    claims = verify_claims(text, EV, VOCAB)
    out = enforce(text, claims)
    assert "9 years" not in out and "18%" in out
    assert unsupported_rate(claims) > 0
