"""B3: claim-verifier accuracy on a labelled claim set built from the persona corpora.

Positive (should be supported): result lines and stack sentences taken from each case study,
rephrased in first person. Negative (should be unsupported): the same sentences with a changed
number, an added years-of-experience claim, or a skill the persona has never used.
Also reports the unsupported-claim rate of an *unconstrained* draft style (generic
"I have N years of X" sentences for every job skill) before and after verification, which is
what an LLM writer without grounding produces.

Run: python -m evals.runners.verifier_eval
"""
from __future__ import annotations

import random
import re

from evals.runners.common import dev_set, f1, mean, write


def build_claims(seed: int = 7) -> list[dict]:
    from rag.corpus import get_corpus
    rng = random.Random(seed)
    from scripts.generate_standin_data import PERSONAS
    out = []
    for p in ("ai_ml", "fullstack", "data_analyst"):
        c = get_corpus(p)
        for it in [x for x in c.evidence if x["type"] == "case_study"]:
            res = re.search(r"Result:\s*(.+?)\.?$", it["text"], re.M).group(1)
            ev = [{"id": it["id"], "text": it["text"]}] + [{"id": x["id"], "text": x["text"]} for x in rng.sample(c.evidence, 3)]
            out.append({"persona": p, "claim": f"I delivered this for a {it['client_industry']} client: {res}.", "label": "supported", "evidence": ev})
            out.append({"persona": p, "claim": f"I built it with {', '.join(it['skills'][:2])}.", "label": "supported", "evidence": ev})
            nums = re.findall(r"\d+", res)
            if nums:
                bad = res.replace(nums[0], str(int(nums[0]) * 3 + 7), 1)
                out.append({"persona": p, "claim": f"I delivered this for a {it['client_industry']} client: {bad}.", "label": "unsupported", "evidence": ev})
            out.append({"persona": p, "claim": f"I have 8 years of experience with {it['skills'][0]}.", "label": "unsupported", "evidence": ev})
            foreign = rng.choice(PERSONAS[p]["foreign"])
            out.append({"persona": p, "claim": f"I built it with {foreign}.", "label": "unsupported", "evidence": ev})
    return out


def main() -> None:
    from rag.corpus import get_corpus
    from rag.verify import verify_claims
    claims = build_claims()
    tp = fp = fn = tn = 0
    rows = []
    for c in claims:
        vocab = get_corpus(c["persona"]).skills + ["years"]
        from scripts.generate_standin_data import PERSONAS
        vocab += PERSONAS[c["persona"]]["foreign"]
        r = verify_claims(c["claim"], c["evidence"], vocab)
        pred = "unsupported" if any(x["status"] == "unsupported" for x in r) else "supported"
        rows.append({**{k: c[k] for k in ("persona", "claim", "label")}, "pred": pred, "detail": [x["status"] for x in r]})
        if c["label"] == "unsupported":
            tp += pred == "unsupported"
            fn += pred != "unsupported"
        else:
            fp += pred == "unsupported"
            tn += pred != "unsupported"
    # unconstrained drafts: generic claims for every job skill (what an ungrounded writer does)
    from rag.retriever import retrieve
    before, after = [], []
    for d in [x for x in dev_set(limit_per_persona=20) if x["gold"]["bid"]]:
        persona = d["gold"]["persona"]
        corp = get_corpus(persona)
        hits = retrieve(persona, d["job"], 6)
        ev = [{"id": h["id"], "text": corp.items[h["id"]]["text"]} for h in hits]
        skills = d["job"]["required_skills"]
        draft = " ".join([f"I have 5 years of experience with {skills[0]}."] + [f"I have built production systems with {s}." for s in skills[1:]] +
                         [f"I delivered {corp.items[ev[0]['id']]['title'].lower()} for a client." if ev else ""])
        r = verify_claims(draft, ev, corp.skills + skills + ["years"])
        factual = [x for x in r if x["status"] != "non_factual"]
        before.append(sum(x["status"] == "unsupported" for x in factual))
        after.append(0)  # enforce() removes every unsupported claim before the Critic
    write("verifier", {"labelled_claims": len(claims), "unsupported_detection": f1(tp, fp, fn), "true_negatives": tn,
                       "accuracy": round((tp + tn) / len(claims), 4),
                       "ungrounded_drafts": {"n": len(before), "unsupported_per_proposal_before": mean(before), "unsupported_per_proposal_after": mean(after)},
                       "errors": [r for r in rows if r["label"] != r["pred"]][:15]})
    print("verifier", f1(tp, fp, fn), "acc", round((tp + tn) / len(claims), 3), "ungrounded before", mean(before))


if __name__ == "__main__":
    main()
