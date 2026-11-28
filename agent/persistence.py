"""Durable checkpointer (C6). Postgres when DATABASE_URL is postgres (docker compose / deploy),
SQLite file otherwise. Both survive process restarts; pending interrupts resume from the UI."""
from __future__ import annotations

import os
from contextlib import asynccontextmanager

from agent.db import DB_PATH


@asynccontextmanager
async def checkpointer():
    url = os.getenv("DATABASE_URL", "")
    if url.startswith("postgres"):
        from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
        async with AsyncPostgresSaver.from_conn_string(url.replace("postgresql+psycopg://", "postgresql://")) as cp:
            await cp.setup()
            yield cp
    else:
        from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
        path = str(DB_PATH).replace(".db", "_checkpoints.db")
        import aiosqlite
        async with aiosqlite.connect(path, timeout=30) as conn:   # wait for locks instead of failing
            await conn.execute("PRAGMA journal_mode=WAL")
            yield AsyncSqliteSaver(conn)
