"""Claim verification node (B3): split -> check against evidence -> remove unsupported,
BEFORE the Critic sees the draft. Records before/after unsupported rates."""
from __future__ import annotations

from agent.nodes.common import node
from rag.corpus import get_corpus
from rag.verify import enforce, unsupported_rate, verify_claims


@node("verifier")
async def verifier(state: dict) -> dict:
    d = dict(state["draft"])
    ev = state.get("evidence_full") or []
    vocab = get_corpus(state["persona"]).skills + state["job"].get("required_skills", []) + ["years"]
    text_for_check = d["cover_letter"].replace("\n\n", " ")
    import re
    stripped = re.sub(r"\s*\[[\w-]+\]", "", text_for_check)  # citations are metadata, not claims
    before = verify_claims(stripped, ev, vocab)
    # map claims back onto the cited text so removal works on the real letter
    cleaned = d["cover_letter"]
    for c in before:
        if c["status"] == "unsupported":
            m = re.search(re.escape(c["text"].rstrip(".")) + r"[^.\n]*\.?(\s*\[[\w-]+\])?", cleaned)
            if m:
                cleaned = cleaned.replace(m.group(0), "")
    cleaned = enforce(cleaned, [])
    after = verify_claims(re.sub(r"\s*\[[\w-]+\]", "", cleaned.replace("\n\n", " ")), ev, vocab)
    d["cover_letter"] = cleaned
    d["claims"] = after
    return {"draft": d, "claims_before": before,
            "metrics": {"unsupported_before": unsupported_rate(before), "unsupported_after": unsupported_rate(after),
                        "unsupported_count_before": sum(c["status"] == "unsupported" for c in before),
                        "unsupported_count_after": sum(c["status"] == "unsupported" for c in after)}}
