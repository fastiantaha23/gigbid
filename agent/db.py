"""Tiny SQLite access layer for app data, traces and the task queue.

Local runs use one SQLite file (data/processed/gigbid.db). docker compose sets
DATABASE_URL to Postgres for the LangGraph checkpointer (see agent/persistence.py);
the app tables stay portable SQL.
"""
from __future__ import annotations

import json
import os
import sqlite3
import threading
from pathlib import Path
from typing import Any

from agent.settings import ROOT

DB_PATH = Path(os.getenv("GIGBID_DB", ROOT / "data" / "processed" / "gigbid.db"))
_local = threading.local()

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (id TEXT PRIMARY KEY, email TEXT UNIQUE, pw_hash TEXT, persona TEXT,
  tenant TEXT, created REAL);
CREATE TABLE IF NOT EXISTS user_settings (user_id TEXT PRIMARY KEY, data TEXT);
CREATE TABLE IF NOT EXISTS oauth_tokens (user_id TEXT, provider TEXT, ciphertext BLOB, PRIMARY KEY(user_id, provider));
CREATE TABLE IF NOT EXISTS job_runs (tenant TEXT, job_id TEXT, thread_id TEXT, status TEXT, summary TEXT,
  updated REAL, PRIMARY KEY(tenant, job_id));
CREATE TABLE IF NOT EXISTS runs (run_id TEXT PRIMARY KEY, tenant TEXT, thread_id TEXT, kind TEXT, status TEXT,
  trace_id TEXT, started REAL, ended REAL, tokens INTEGER, usd REAL);
CREATE TABLE IF NOT EXISTS run_events (run_id TEXT, seq INTEGER, ts REAL, node TEXT, payload TEXT);
CREATE TABLE IF NOT EXISTS spans (trace_id TEXT, span_id TEXT, parent TEXT, name TEXT, kind TEXT, start REAL, end REAL,
  tokens_in INTEGER, tokens_out INTEGER, usd REAL, model TEXT, attrs TEXT);
CREATE TABLE IF NOT EXISTS pipeline (tenant TEXT, job_id TEXT, proposal_id TEXT, stage TEXT, title TEXT, category TEXT,
  connects INTEGER, price REAL, updated REAL, PRIMARY KEY(tenant, job_id));
CREATE TABLE IF NOT EXISTS conversations (tenant TEXT, conversation_id TEXT, thread_id TEXT, status TEXT, data TEXT,
  updated REAL, PRIMARY KEY(tenant, conversation_id));
CREATE TABLE IF NOT EXISTS edits (tenant TEXT, job_id TEXT, before TEXT, after TEXT, diff TEXT, ts REAL);
CREATE TABLE IF NOT EXISTS rejections (tenant TEXT, job_id TEXT, reason TEXT, ts REAL);
CREATE TABLE IF NOT EXISTS tasks (task_key TEXT PRIMARY KEY, kind TEXT, payload TEXT, status TEXT, attempts INTEGER,
  created REAL, updated REAL, error TEXT);
CREATE TABLE IF NOT EXISTS executed_actions (action_key TEXT PRIMARY KEY, result TEXT, ts REAL);
"""


def conn() -> sqlite3.Connection:
    c = getattr(_local, "c", None)
    if c is None:
        DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        c = sqlite3.connect(DB_PATH, timeout=30, check_same_thread=False)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA journal_mode=WAL")
        c.executescript(SCHEMA)
        _local.c = c
    return c


def q(sql: str, args: tuple = ()) -> list[dict[str, Any]]:
    return [dict(r) for r in conn().execute(sql, args).fetchall()]


def one(sql: str, args: tuple = ()) -> dict[str, Any] | None:
    r = conn().execute(sql, args).fetchone()
    return dict(r) if r else None


def ex(sql: str, args: tuple = ()) -> None:
    c = conn()
    c.execute(sql, args)
    c.commit()


def jdump(x: Any) -> str:
    return json.dumps(x, default=str)
