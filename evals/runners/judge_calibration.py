"""Judge calibration (B4): the rubric judge must agree with a human before its scores are used.

1. `python -m evals.runners.judge_calibration --sheet` writes 30 anonymised proposals to
   evals/datasets/judge_calibration_labels.csv with an empty `human_score` column (1-5).
2. A human (the student) fills `human_score` - this cannot be automated honestly.
3. `python -m evals.runners.judge_calibration` scores the same 30 with the judge and reports
   Cohen's kappa (quadratic-weighted and on pass/fail >= 4). Until labels exist the result file
   says so and judge scores are marked UNCALIBRATED.

Judge: with an LLM profile, agent/prompts/judge.md on the `judge` model; offline, a
deterministic rubric (specific opening, cited evidence, screening answers, length, no generic
phrases) - same 1-5 scale.
"""
from __future__ import annotations

import argparse
import csv
import json
import random
import re

from evals.runners.common import ROOT, RESULTS, mean, write

SHEET = ROOT / "evals" / "datasets" / "judge_calibration_labels.csv"


def rubric_judge(job: dict, proposal: str) -> int:
    s = 1.0
    first = re.split(r"(?<=[.!?])\s", proposal.strip(), maxsplit=1)[0].lower()
    if not re.search(r"dear|passionate|perfect fit|hardworking", first):
        s += 1
    if len(re.findall(r"\[[\w-]+\]", proposal)) >= 2:
        s += 1
    skills = job.get("required_skills", [])
    if skills and sum(x.lower() in proposal.lower() for x in skills) / len(skills) >= 0.5:
        s += 1
    if len(proposal.split()) <= 220 and "?" in proposal:
        s += 1
    return int(min(5, s))


def kappa(a: list[int], b: list[int], weighted: bool) -> float:
    cats = list(range(1, 6))
    n = len(a)
    obs = [[0] * 5 for _ in cats]
    for x, y in zip(a, b):
        obs[x - 1][y - 1] += 1
    ra = [sum(obs[i]) for i in range(5)]
    rb = [sum(obs[i][j] for i in range(5)) for j in range(5)]
    w = lambda i, j: ((i - j) ** 2) / 16 if weighted else float(i != j)  # noqa: E731
    num = sum(w(i, j) * obs[i][j] for i in range(5) for j in range(5))
    den = sum(w(i, j) * ra[i] * rb[j] / n for i in range(5) for j in range(5))
    return round(1 - num / den, 4) if den else 1.0


def binary_kappa(a: list[int], b: list[int]) -> float:
    a2 = [x >= 4 for x in a]
    b2 = [x >= 4 for x in b]
    n = len(a2)
    po = sum(x == y for x, y in zip(a2, b2)) / n
    pa, pb = sum(a2) / n, sum(b2) / n
    pe = pa * pb + (1 - pa) * (1 - pb)
    return round((po - pe) / (1 - pe), 4) if pe < 1 else 1.0


def make_sheet() -> None:
    drafts = json.loads((RESULTS / "pipeline_dev_drafts.json").read_text(encoding="utf-8"))["drafts"]
    rng = random.Random(30)
    pick = rng.sample(drafts, min(30, len(drafts)))
    SHEET.parent.mkdir(parents=True, exist_ok=True)
    with SHEET.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["item", "job_id", "proposal", "human_score"])
        for i, d in enumerate(pick):
            w.writerow([i + 1, d["job_id"], d["draft"], ""])
    print(f"wrote {SHEET} - fill human_score (1-5) for all rows")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sheet", action="store_true")
    a = ap.parse_args()
    if a.sheet or not SHEET.exists():
        make_sheet()
    dev = {d["job"]["job_id"]: d["job"] for d in json.loads((ROOT / "evals" / "datasets" / "dev_set.json").read_text(encoding="utf-8"))}
    rows = list(csv.DictReader(SHEET.open(encoding="utf-8")))
    judge = [rubric_judge(dev[r["job_id"]], r["proposal"]) for r in rows]
    human = [int(r["human_score"]) for r in rows if r["human_score"].strip()]
    out = {"items": len(rows), "judge": "offline rubric judge", "judge_mean": mean(judge), "human_labels": len(human)}
    if len(human) == len(rows) and rows:
        out.update({"cohen_kappa_quadratic": kappa(human, judge, True), "cohen_kappa_pass_fail": binary_kappa(human, judge),
                    "disagreements": [{"item": r["item"], "human": int(r["human_score"]), "judge": j} for r, j in zip(rows, judge)
                                      if abs(int(r["human_score"]) - j) >= 2], "status": "calibrated"})
    else:
        out["status"] = f"UNCALIBRATED: {len(human)}/{len(rows)} human labels. Fill evals/datasets/judge_calibration_labels.csv and re-run."
    write("judge_calibration", out)
    print(out["status"], out.get("cohen_kappa_quadratic"))


if __name__ == "__main__":
    main()
