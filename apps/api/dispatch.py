"""Hand long runs to the worker: Arq/Redis when WORKER_MODE=arq, else an in-process task."""
from __future__ import annotations

import asyncio
import os
import uuid

from worker import engine

_tasks: set[asyncio.Task] = set()
_sem: asyncio.Semaphore | None = None   # same bound as the worker: at most 2 graph runs at once


def _limited(coro):
    async def run():
        global _sem
        if _sem is None:
            _sem = asyncio.Semaphore(int(os.getenv("MAX_CONCURRENT_RUNS", "2")))
        async with _sem:
            return await coro
    return run()


def _bg(coro) -> None:
    t = asyncio.create_task(coro)
    _tasks.add(t)
    t.add_done_callback(_tasks.discard)


async def _arq():
    from arq import create_pool
    from arq.connections import RedisSettings
    return await create_pool(RedisSettings.from_dsn(os.getenv("REDIS_URL", "redis://localhost:6379/0")))


async def run_bid(tenant: str, persona: str, job_id: str, *, resume: dict | None = None, trace_id: str | None = None,
                  user_settings: dict | None = None) -> str:
    run_id = uuid.uuid4().hex[:12]
    if os.getenv("WORKER_MODE", "inline") == "arq":
        pool = await _arq()
        await pool.enqueue_job("arq_run_bid", tenant, persona, job_id, resume, trace_id, run_id, user_settings)
    else:
        _bg(_limited(engine.run_bid(tenant, persona, job_id, resume=resume, trace_id=trace_id, run_id=run_id, user_settings=user_settings)))
    return run_id


async def run_conversation(tenant: str, persona: str, conversation: dict, *, resume: dict | None = None, trace_id: str | None = None) -> str:
    run_id = uuid.uuid4().hex[:12]
    if os.getenv("WORKER_MODE", "inline") == "arq":
        pool = await _arq()
        await pool.enqueue_job("arq_run_conversation", tenant, persona, conversation, resume, trace_id, run_id)
    else:
        _bg(_limited(engine.run_conversation(tenant, persona, conversation, resume=resume, trace_id=trace_id, run_id=run_id)))
    return run_id
