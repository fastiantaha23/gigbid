"""Shared eval helpers. Evals use their own DB file and a reset GigSim so they never touch app data."""
from __future__ import annotations

import json
import os
import statistics
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RESULTS = ROOT / "evals" / "results"
DEV = ROOT / "evals" / "datasets" / "dev_set.json"


def use_eval_db(name: str) -> None:
    os.environ["GIGBID_DB"] = str(ROOT / "data" / "processed" / f"eval_{name}.db")
    for suffix in ("", "_checkpoints", "_memory"):
        p = ROOT / "data" / "processed" / f"eval_{name}{suffix}.db"
        for q in (p, Path(str(p) + "-wal"), Path(str(p) + "-shm")):
            if q.exists():
                q.unlink()


def dev_set(limit_per_persona: int | None = None, smoke: bool = False) -> list[dict]:
    data = json.loads(DEV.read_text(encoding="utf-8"))
    if smoke:  # fixed 30-job smoke subset for CI: 10 per persona, stratified by kind
        out = []
        for p in ("ai_ml", "fullstack", "data_analyst"):
            xs = [d for d in data if d["gold"]["persona"] == p]
            out += xs[:10]
        return out
    if limit_per_persona:
        out = []
        for p in ("ai_ml", "fullstack", "data_analyst"):
            out += [d for d in data if d["gold"]["persona"] == p][:limit_per_persona]
        return out
    return data


def pct(xs: list[float], p: float) -> float | None:
    if not xs:
        return None
    xs = sorted(xs)
    return round(xs[min(len(xs) - 1, int(round(p * (len(xs) - 1))))], 4)


def mean(xs) -> float | None:
    xs = [x for x in xs if x is not None]
    return round(statistics.fmean(xs), 4) if xs else None


def f1(tp: int, fp: int, fn: int) -> dict:
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    return {"precision": round(p, 4), "recall": round(r, 4), "f1": round(2 * p * r / (p + r), 4) if p + r else 0.0, "tp": tp, "fp": fp, "fn": fn}


def write(name: str, payload: dict) -> Path:
    RESULTS.mkdir(parents=True, exist_ok=True)
    payload = {"generated_at": time.strftime("%Y-%m-%dT%H:%M:%S"), **payload}
    path = RESULTS / f"{name}.json"
    path.write_text(json.dumps(payload, indent=1, default=str), encoding="utf-8")
    return path


def reset_gigsim() -> None:
    import httpx
    from agent import settings
    httpx.post(settings.get("marketplace.gigsim_base_url").rstrip("/") + "/admin/reset", timeout=10)
