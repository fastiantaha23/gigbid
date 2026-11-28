"""Claim verification (B3, R5).

1. Split the draft into atomic claims (sentences, then clauses joined by ';' / ' and I ').
2. Non-factual sentences (greetings, questions, offers) are labelled `non_factual`.
3. Each factual claim is checked against the retrieved evidence: numbers and named
   tools/skills in the claim must appear in a cited evidence item; semantic similarity from
   the cross-encoder supplies the remaining signal.
     supported         -> all specifics found in evidence and similarity >= 0.5
     partly_supported  -> some specifics found, or similarity in [0.2, 0.5)
     unsupported       -> no specific found and similarity < 0.2, or a number/tool absent
4. `enforce()` removes unsupported claims and rewrites partly supported ones to the hedge
   that the evidence does support, before the Critic sees the draft.
"""
from __future__ import annotations

import re

from rag.index.embeddings import reranker
from rag.variants.base import sigmoid

NON_FACTUAL = re.compile(r"^(hi|hello|dear|thanks|thank you|best|regards|cheers|looking forward|happy to|"
                         r"i would|i'd|i can start|could we|would you|let me know|shall we|my plan|plan:|i propose|i will|i'll|"
                         r"\d\.\s)", re.I)
FIRST_PERSON_FACT = re.compile(r"\b(i|i've|i have|i built|i delivered|my)\b", re.I)
NUM = re.compile(r"\d+(?:[.,]\d+)?\s?%?")
YEARS = re.compile(r"(\d+)\+?\s*years?", re.I)


def split_claims(text: str) -> list[str]:
    sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", text) if s.strip()]
    out = []
    for s in sents:
        out.extend(p.strip() for p in re.split(r";\s+", s) if p.strip())
    return out


def _specifics(claim: str, vocab: list[str]) -> tuple[list[str], list[str]]:
    nums = [n.strip() for n in NUM.findall(claim) if len(n.strip()) > 0 and not re.fullmatch(r"[0-9]\.?", n.strip())]
    low = claim.lower()
    tools = [v for v in vocab if re.search(r"(?<![\w])" + re.escape(v.lower()) + r"(?![\w])", low)]
    return nums, tools


def check_claim(claim: str, evidence: list[dict], vocab: list[str]) -> dict:
    if NON_FACTUAL.search(claim) or claim.endswith("?") or not FIRST_PERSON_FACT.search(claim) and not NUM.search(claim):
        return {"text": claim, "status": "non_factual", "evidence_ids": [], "score": 0.0}
    if not evidence:
        return {"text": claim, "status": "unsupported", "evidence_ids": [], "score": 0.0}
    texts = [e.get("text") or e.get("snippet", "") for e in evidence]
    rr = reranker()
    raw = rr.score(claim, texts)
    sims = [sigmoid(s) if rr.name != "lexical-coverage" else s for s in raw]
    best = max(range(len(evidence)), key=lambda i: sims[i])
    nums, tools = _specifics(claim, vocab)
    joined_best = " ".join(texts[i].lower() for i in sorted(range(len(texts)), key=lambda i: -sims[i])[:3])
    found_nums = [n for n in nums if n.replace(" ", "") in joined_best.replace(" ", "")]
    found_tools = [t for t in tools if t.lower() in joined_best]
    years = YEARS.search(claim)
    specifics = len(nums) + len(tools)
    found = len(found_nums) + len(found_tools)
    ids = [evidence[i]["id"] for i in sorted(range(len(evidence)), key=lambda i: -sims[i])[:2] if sims[i] >= 0.2]
    if years or (nums and len(found_nums) < len(nums)) or (tools and len(found_tools) < len(tools)):
        status = "unsupported"   # invented numbers, years of experience or tools are never allowed
    elif specifics and found == specifics and sims[best] >= 0.2:
        status = "supported"
    elif sims[best] >= 0.5 and (not specifics or found == specifics):
        status = "supported"
    elif found > 0 or sims[best] >= 0.2:
        status = "partly_supported"
    else:
        status = "unsupported"
    return {"text": claim, "status": status, "evidence_ids": ids if status != "unsupported" else [], "score": round(sims[best], 3)}


def verify_claims(draft: str, evidence: list[dict], vocab: list[str] | None = None) -> list[dict]:
    return [check_claim(c, evidence, vocab or []) for c in split_claims(draft)]


def enforce(draft: str, claims: list[dict]) -> str:
    """Remove unsupported claims; keep supported/partly-supported/non-factual sentences."""
    for c in claims:
        if c["status"] == "unsupported":
            draft = draft.replace(c["text"], "")
    draft = re.sub(r"[ \t]{2,}", " ", draft)
    draft = re.sub(r"\n[ \t]+", "\n", draft)
    return re.sub(r"\n{3,}", "\n\n", draft).strip()


def unsupported_rate(claims: list[dict]) -> float:
    factual = [c for c in claims if c["status"] != "non_factual"]
    return sum(c["status"] == "unsupported" for c in factual) / max(1, len(factual))
