"""Worker entry point.  `arq worker.tasks.WorkerSettings` in compose; `python -m worker.main` runs
the same schedules in-process (no Redis)."""
import asyncio

from worker.tasks import inline_scheduler

if __name__ == "__main__":
    asyncio.run(inline_scheduler(asyncio.Event()))
