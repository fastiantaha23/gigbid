"""Background work: Arq on Redis (docker compose) or an in-process scheduler (local/single box).

Schedules
  * scout every user's saved searches: every 30 min against GigSim; in live Upwork mode every
    `marketplace.live_poll_interval_minutes` (240 min, see docs/RUNBOOK.md)
  * analyse queued jobs (bounded concurrency 2, idempotent per job thread)
  * sync marketplace events + client messages every 2 min (GigSim) / 30 min (live)
  * retry degraded tasks with backoff; after 5 attempts -> dead letter
"""
from __future__ import annotations

import asyncio
import json
import os
import time

from agent import db, settings
from agent.mcp_client import HEALTH
from worker import engine

ANALYZE_CONCURRENCY = 2


def user_rows() -> list[dict]:
    rows = db.q("SELECT u.id, u.persona, s.data FROM users u LEFT JOIN user_settings s ON s.user_id=u.id")
    out = []
    for r in rows:
        st = json.loads(r["data"] or "{}")
        out.append({"tenant": r["id"], "persona": r["persona"] or "ai_ml", "settings": st})
    return out


async def scout_all() -> int:
    n = 0
    for u in user_rows():
        searches = u["settings"].get("saved_searches") or []
        if searches and u["settings"].get("scouting_enabled", True):
            n += len(await engine.scout_tenant(u["tenant"], searches, limit=int(u["settings"].get("scout_limit", 6))))
    return n


async def analyze_queued(limit: int = 6) -> int:
    rows = db.q("SELECT tenant, job_id FROM job_runs WHERE status IN ('queued','queued_degraded') ORDER BY updated LIMIT ?", (limit,))
    users = {u["tenant"]: u for u in user_rows()}
    sem = asyncio.Semaphore(ANALYZE_CONCURRENCY)

    async def one(r):
        async with sem:
            u = users.get(r["tenant"], {"persona": "ai_ml", "settings": {}})
            key = f"analyze:{r['tenant']}:{r['job_id']}"
            t = db.one("SELECT attempts FROM tasks WHERE task_key=?", (key,))
            attempts = (t["attempts"] if t else 0) + 1
            if attempts > 5:
                db.ex("UPDATE job_runs SET status='dead_letter' WHERE tenant=? AND job_id=?", (r["tenant"], r["job_id"]))
                return
            db.ex("INSERT OR REPLACE INTO tasks VALUES (?,?,?,?,?,?,?,?)", (key, "analyze_job", json.dumps(r), "running", attempts, time.time(), time.time(), None))
            res = await engine.run_bid(r["tenant"], u["persona"], r["job_id"], user_settings=u["settings"])
            db.ex("UPDATE tasks SET status=?, updated=? WHERE task_key=?", (res["status"], time.time(), key))

    await asyncio.gather(*(one(r) for r in rows))
    return len(rows)


async def sync_all() -> None:
    for u in user_rows():
        if db.q("SELECT 1 FROM pipeline WHERE tenant=? LIMIT 1", (u["tenant"],)):
            await engine.sync_marketplace(u["tenant"], u["persona"])


async def inline_scheduler(stop: asyncio.Event) -> None:
    """Single-process scheduler used when WORKER_MODE=inline (local dev, the free-tier deploy)."""
    live = settings.get("marketplace.mode") == "upwork_live"
    scout_every = 60 * (int(settings.get("marketplace.live_poll_interval_minutes", 240)) if live else int(os.getenv("SCOUT_EVERY_MIN", "30")))
    sync_every = 60 * (30 if live else 2)
    last_scout = last_sync = 0.0
    while not stop.is_set():
        now = time.time()
        try:
            if now - last_scout >= scout_every:
                last_scout = now
                await scout_all()
            await analyze_queued()
            if now - last_sync >= sync_every:
                last_sync = now
                await sync_all()
        except Exception as e:  # noqa: BLE001 - degraded mode: keep the loop alive, UI shows banner
            HEALTH.fail(f"{type(e).__name__}: {str(e)[:160]}")
        try:
            await asyncio.wait_for(stop.wait(), timeout=10 if HEALTH.marketplace_ok else 20)
        except asyncio.TimeoutError:
            pass


# ---- Arq (docker compose) ---------------------------------------------------------------
async def arq_scout(ctx):
    return await scout_all()


async def arq_analyze(ctx):
    return await analyze_queued()


async def arq_sync(ctx):
    await sync_all()


async def arq_run_bid(ctx, tenant: str, persona: str, job_id: str, resume: dict | None = None, trace_id: str | None = None,
                      run_id: str | None = None, user_settings: dict | None = None):
    return await engine.run_bid(tenant, persona, job_id, resume=resume, trace_id=trace_id, run_id=run_id, user_settings=user_settings)


async def arq_run_conversation(ctx, tenant: str, persona: str, conversation: dict, resume: dict | None = None, trace_id: str | None = None,
                               run_id: str | None = None):
    return await engine.run_conversation(tenant, persona, conversation, resume=resume, trace_id=trace_id, run_id=run_id)


def _arq_settings():
    try:
        from arq import cron
        from arq.connections import RedisSettings
    except ImportError:
        return None

    class WorkerSettings:
        functions = [arq_run_bid, arq_run_conversation]
        cron_jobs = [cron(arq_scout, minute={0, 30}), cron(arq_analyze, second={0, 20, 40}), cron(arq_sync, minute=set(range(0, 60, 2)))]
        redis_settings = RedisSettings.from_dsn(os.getenv("REDIS_URL", "redis://localhost:6379/0"))
        max_jobs = 4

    return WorkerSettings


WorkerSettings = _arq_settings()
