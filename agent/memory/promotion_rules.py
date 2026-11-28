"""Explicit promotion rules for long-term memory (R7, C2).

Raw tool output never reaches memory. Two kinds of candidate observations exist:

STYLE (from user edits to drafts). An edit is diffed into candidate rules:
  * "cut_first_sentence"  - the user deleted the opening sentence
  * "avoid_phrase:<p>"    - the user deleted a phrase/word (e.g. "passionate")
  * "prefer_shorter"      - the user cut >= 20% of the words
  * "add_phrase:<p>"      - the user consistently adds a sign-off / phrase
A candidate is PROMOTED to style memory only when it was observed in >= 3 separate edits
(different jobs) and was contradicted in none of the last 5 edits. Promotion is idempotent.

OUTCOME (from marketplace outcomes). A per-category tally of (evidence project, opening type,
outcome). An outcome hint is PROMOTED when a category has >= 5 submitted proposals and the
hint's reply rate beats the category mean by >= 15 points. Hints are demoted when they stop
satisfying the rule.
"""
from __future__ import annotations

import difflib
import re
from collections import Counter

STYLE_MIN_SUPPORT = 3
STYLE_WINDOW = 5
OUTCOME_MIN_N = 5
OUTCOME_MIN_LIFT = 0.15
STOP = set("the a an and or to of in on for with i you we my your is are was be it this that".split())


def first_sentence(t: str) -> str:
    return re.split(r"(?<=[.!?])\s+", t.strip(), maxsplit=1)[0] if t.strip() else ""


def candidates_from_edit(before: str, after: str) -> set[str]:
    out: set[str] = set()
    if before.strip() and first_sentence(before) and first_sentence(before) not in after:
        out.add("cut_first_sentence")
    bw, aw = before.split(), after.split()
    if bw and len(aw) <= 0.8 * len(bw):
        out.add("prefer_shorter")
    sm = difflib.SequenceMatcher(a=[w.lower().strip(".,!") for w in bw], b=[w.lower().strip(".,!") for w in aw])
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag in ("delete", "replace") and i2 - i1 <= 3:
            phrase = " ".join(sm.a[i1:i2]).strip()
            if phrase and phrase not in STOP and len(phrase) > 3:
                out.add(f"avoid_phrase:{phrase}")
        if tag in ("insert", "replace") and j2 - j1 <= 6 and j2 - j1 >= 2:
            phrase = " ".join(sm.b[j1:j2]).strip()
            if phrase:
                out.add(f"add_phrase:{phrase}")
    return out


def contradicted(rule: str, before: str, after: str) -> bool:
    if rule == "cut_first_sentence":
        return bool(first_sentence(before)) and first_sentence(before) in after and before.strip() != after.strip()
    if rule.startswith("avoid_phrase:"):
        p = rule.split(":", 1)[1]
        return p not in before.lower() and p in after.lower()   # user ADDED the phrase
    return False


def should_promote_style(rule: str, edits: list[dict]) -> bool:
    """edits: newest last, each {"job_id","before","after"}."""
    support = {e["job_id"] for e in edits if rule in candidates_from_edit(e["before"], e["after"])}
    recent = edits[-STYLE_WINDOW:]
    return len(support) >= STYLE_MIN_SUPPORT and not any(contradicted(rule, e["before"], e["after"]) for e in recent)


def promote_style(edits: list[dict]) -> list[str]:
    counts = Counter(r for e in edits for r in candidates_from_edit(e["before"], e["after"]))
    return sorted(r for r in counts if counts[r] >= STYLE_MIN_SUPPORT and should_promote_style(r, edits))


def promote_outcomes(records: list[dict]) -> dict[str, list[dict]]:
    """records: {"category","hint","replied": bool}. Returns category -> promoted hints."""
    by_cat: dict[str, list[dict]] = {}
    for r in records:
        by_cat.setdefault(r["category"], []).append(r)
    out: dict[str, list[dict]] = {}
    for cat, rs in by_cat.items():
        if len(rs) < OUTCOME_MIN_N:
            continue
        mean = sum(r["replied"] for r in rs) / len(rs)
        hints: dict[str, list[bool]] = {}
        for r in rs:
            hints.setdefault(r["hint"], []).append(r["replied"])
        for h, v in hints.items():
            rate = sum(v) / len(v)
            if len(v) >= 2 and rate - mean >= OUTCOME_MIN_LIFT:
                out.setdefault(cat, []).append({"hint": h, "reply_rate": round(rate, 3), "n": len(v), "category_mean": round(mean, 3)})
    return out


# kept for the starter-kit test and backwards compatibility
def should_promote_style_edit(edit_count: int, consistent_pattern: bool) -> bool:
    return edit_count >= STYLE_MIN_SUPPORT and consistent_pattern
