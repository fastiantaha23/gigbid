"""Regenerate the results tables in README.md from evals/results/*.json (every number cites its file)."""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
R = ROOT / "evals" / "results"


def load(name: str) -> dict:
    p = R / f"{name}.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def f(x, nd=3):
    return "–" if x is None else (f"{x:.{nd}f}" if isinstance(x, float) else str(x))


def rag_table() -> str:
    rv, rp, pipe = load("rag_variants"), load("rag_variants_perturbed"), load("pipeline_dev")
    shipped = "v10_graded"
    rows = ["| Variant | Evidence Recall@5 | Recall@5 (paraphrased skills) | MRR | nDCG@10 | Unsupported claims / proposal | Judge score | GigSim reply rate | p95 latency (s) | Cost / proposal (USD) |",
            "|---|---|---|---|---|---|---|---|---|---|"]
    for v, r in rv.get("variants", {}).items():
        pr = rp.get("variants", {}).get(v, {}).get("overall", {}).get("recall@5")
        extra = ["–"] * 4
        if v == shipped and pipe:
            jc = load("judge_calibration")
            extra = [f(pipe["claims"]["unsupported_per_proposal_after"], 2), f(jc.get("judge_mean"), 2) + " (uncalibrated)" if jc.get("status", "").startswith("UNCAL") else f(jc.get("judge_mean"), 2),
                     f(pipe["outcomes"]["reply_rate"], 3), f(pipe["latency_s"]["proposal_p95"], 1)]
        name = f"**{v} (shipped)**" if v == shipped else v
        rows.append(f"| {name} | {f(r['overall']['recall@5'])} | {f(pr)} | {f(r['overall']['mrr'])} | {f(r['overall']['ndcg@10'])} | "
                    f"{extra[0]} | {extra[1]} | {extra[2]} | {f(r['latency_s']['p95'], 3) if v != shipped else extra[3]} | "
                    f"{'0.000 (offline profile)' if v == shipped else '–'} |")
    rows.append("\n*Sources: `evals/results/rag_variants.json`, `rag_variants_perturbed.json`, `pipeline_dev.json`, `judge_calibration.json`. "
                "Retrieval latency is per job; the shipped row's latency is the end-to-end proposal p95.*")
    return "\n".join(rows)


def agent_table() -> str:
    a = load("agent_comparison")
    if not a:
        return "_not run yet_"
    rows = ["| Design | Bid-or-skip accuracy | F1 | Scams bid on | Unsupported claims / proposal | Compliance violations caught / sent | GigSim reply rate | Tokens / job | p95 latency (s) |",
            "|---|---|---|---|---|---|---|---|---|"]
    for k, v in a.items():
        if not isinstance(v, dict):
            continue
        rows.append(f"| {k} | {f(v['bid_accuracy'])} | {f(v['bid_or_skip']['f1'])} | {v['scams_bid_on']} | {f(v['unsupported_per_proposal'], 2)} | "
                    f"{v['compliance_violations_caught']} / {v['compliance_violations_sent']} | {f(v['reply_rate'])} | "
                    f"{f(v.get('tokens_per_job', v.get('tokens_per_job_est')), 0)}{' (est.)' if 'tokens_per_job_est' in v else ''} | {f(v['latency_p95_s'], 1)} |")
    rows.append("| (a) ReAct, (b) supervisor | not run: no LLM API key (see report §5) | | | | | | | |")
    rows.append("\n*Source: `evals/results/agent_comparison.json` (n = " + str(a.get("n_jobs")) + " dev jobs).*")
    return "\n".join(rows)


def decisions() -> str:
    p = load("pipeline_dev")
    if not p:
        return "_not run yet_"
    return (f"Bid-or-skip F1 **{f(p['bid_or_skip']['f1'])}** · scam precision/recall **{f(p['scam_detection']['precision'])} / {f(p['scam_detection']['recall'])}** · "
            f"price inside fair band **{f(p['price_in_fair_band']['rate'])}** · reply rate **{f(p['outcomes']['reply_rate'])}**, hire rate **{f(p['outcomes']['hire_rate'])}** "
            f"({p['outcomes']['submitted']} submitted) · job analysed p95 **{f(p['latency_s']['job_analysed_p95'], 2)} s**, proposal p95 **{f(p['latency_s']['proposal_p95'], 1)} s** "
            f"· {f(p['cost']['tokens_per_proposal'], 0)} tokens and $0.000 per proposal on the offline open profile. "
            f"*(`evals/results/pipeline_dev.json`, n = {p['n']})*")


def main() -> None:
    readme = ROOT / "README.md"
    t = readme.read_text(encoding="utf-8")
    for tag, body in (("RAG_TABLE", rag_table()), ("AGENT_TABLE", agent_table()), ("DECISIONS", decisions())):
        t = re.sub(rf"<!-- {tag} -->.*?<!-- /{tag} -->", f"<!-- {tag} -->\n{body}\n<!-- /{tag} -->", t, flags=re.S)
    readme.write_text(t, encoding="utf-8")
    print("README tables regenerated")


if __name__ == "__main__":
    main()
