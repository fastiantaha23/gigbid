from __future__ import annotations

import json
from collections import Counter, defaultdict

from fastapi import APIRouter, Depends

from agent import db, settings
from apps.api.auth.security import current_user

router = APIRouter(prefix="/analytics", tags=["analytics"])


def _pct(xs: list[float], p: float) -> float | None:
    if not xs:
        return None
    xs = sorted(xs)
    return round(xs[min(len(xs) - 1, int(p * len(xs)))], 3)


@router.get("", response_model=dict)
def analytics(user: dict = Depends(current_user)) -> dict:
    t = user["tenant"]
    pipe = db.q("SELECT * FROM pipeline WHERE tenant=?", (t,))
    by_cat: dict[str, dict] = defaultdict(lambda: {"submitted": 0, "replied": 0, "hired": 0, "connects": 0})
    for p in pipe:
        c = by_cat[p["category"] or "other"]
        c["submitted"] += 1
        c["connects"] += p["connects"] or 0
        c["replied"] += p["stage"] in ("replied", "interview", "hired")
        c["hired"] += p["stage"] == "hired"
    cats = [{"category": k, **v, "reply_rate": round(v["replied"] / v["submitted"], 3) if v["submitted"] else 0,
             "hire_rate": round(v["hired"] / v["submitted"], 3) if v["submitted"] else 0} for k, v in by_cat.items()]
    runs = db.q("SELECT * FROM runs WHERE tenant=? AND ended IS NOT NULL", (t,))
    analyse = [r["ended"] - r["started"] for r in runs if r["kind"] == "analyze"]
    proposals = [r for r in runs if r["kind"] == "analyze" and r["status"] == "awaiting_approval"]
    rej = Counter(r["reason"] for r in db.q("SELECT reason FROM rejections WHERE tenant=?", (t,)))
    skips = Counter()
    for r in db.q("SELECT summary FROM job_runs WHERE tenant=? AND status IN ('skipped','watch')", (t,)):
        s = json.loads(r["summary"])
        for reason in (s.get("reasons") or [])[:1]:
            skips[reason.split(":")[0].split(" ")[0]] += 1
    return {
        "by_category": sorted(cats, key=lambda c: -c["submitted"]),
        "totals": {"submitted": len(pipe), "replied": sum(c["replied"] for c in by_cat.values()), "hired": sum(c["hired"] for c in by_cat.values()),
                   "connects_spent": sum(c["connects"] for c in by_cat.values())},
        "latency": {"job_analysed_p50_s": _pct(analyse, 0.5), "job_analysed_p95_s": _pct(analyse, 0.95),
                    "proposal_p95_s": _pct([r["ended"] - r["started"] for r in proposals], 0.95)},
        "cost": {"usd_total": round(sum(r["usd"] or 0 for r in runs), 6), "tokens_total": sum(r["tokens"] or 0 for r in runs),
                 "tokens_per_job": round(sum(r["tokens"] or 0 for r in runs) / max(1, len(runs)), 1)},
        "budgets": settings.get("budgets.declared_p95_latency_s"), "budgets_usd": settings.get("budgets.declared_usd"),
        "top_rejection_reasons": rej.most_common(5), "top_skip_reasons": skips.most_common(5),
    }
