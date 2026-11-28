"""Long-term memory on a LangGraph store (SqliteStore locally; PostgresStore in compose).

Namespaces (per tenant):
  ("style", tenant)            promoted style rules           <- promotion_rules.promote_style
  ("style_obs", tenant)        raw edit observations (diffs)  (input to the rule, not memory used by agents)
  ("outcome", tenant)          promoted outcome hints per category
  ("outcome_obs", tenant)      outcome observations
Agents READ only the promoted namespaces. Users can view and delete promoted items in Settings.
"""
from __future__ import annotations

import sqlite3
import threading
import time
import uuid
from functools import lru_cache

from langgraph.store.sqlite import SqliteStore

from agent.db import DB_PATH
from agent.memory import promotion_rules as rules

_lock = threading.Lock()


@lru_cache(maxsize=1)
def store() -> SqliteStore:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH).replace(".db", "_memory.db"), check_same_thread=False, isolation_level=None, timeout=30)
    s = SqliteStore(conn)
    s.setup()
    return s


def _key(rule: str) -> str:
    return rule.replace(":", "_").replace(" ", "_")[:120]


def style_rules(tenant: str) -> list[str]:
    return [i.value["rule"] for i in store().search(("style", tenant), limit=100)]


def outcome_hints(tenant: str, category: str | None) -> list[dict]:
    items = store().search(("outcome", tenant), limit=200)
    return [i.value for i in items if category is None or i.value.get("category") == category]


def record_edit(tenant: str, job_id: str, before: str, after: str) -> list[str]:
    """Store the observation, re-run the promotion rule, return newly promoted rules."""
    with _lock:
        store().put(("style_obs", tenant), f"{time.time():.6f}-{uuid.uuid4().hex[:6]}", {"job_id": job_id, "before": before, "after": after})
        edits = sorted((i for i in store().search(("style_obs", tenant), limit=500)), key=lambda i: i.key)
        promoted = rules.promote_style([i.value for i in edits])
        existing = set(style_rules(tenant))
        deleted = {i.key for i in store().search(("style_deleted", tenant), limit=500)}
        new = [r for r in promoted if r not in existing and _key(r) not in deleted]
        for r in new:
            store().put(("style", tenant), _key(r), {"rule": r, "promoted_at": time.time(),
                                                                                     "rule_id": "style>=3 edits, no contradiction in last 5"})
        return new


def record_outcome(tenant: str, category: str, hint: str, replied: bool) -> None:
    with _lock:
        store().put(("outcome_obs", tenant), uuid.uuid4().hex, {"category": category, "hint": hint, "replied": replied})
        obs = [i.value for i in store().search(("outcome_obs", tenant), limit=2000)]
        promoted = rules.promote_outcomes(obs)
        for i in store().search(("outcome", tenant), limit=500):
            store().delete(("outcome", tenant), i.key)
        for cat, hs in promoted.items():
            for h in hs:
                store().put(("outcome", tenant), f"{cat}|{h['hint']}"[:200], {"category": cat, **h})


def list_memory(tenant: str) -> dict:
    return {"style": [{"key": i.key, **i.value} for i in store().search(("style", tenant), limit=200)],
            "outcome": [{"key": i.key, **i.value} for i in store().search(("outcome", tenant), limit=200)],
            "observations": {"edits": len(store().search(("style_obs", tenant), limit=1000)),
                             "outcomes": len(store().search(("outcome_obs", tenant), limit=5000))}}


def delete_memory(tenant: str, kind: str, key: str) -> None:
    store().delete((kind, tenant), key)
    if kind == "style":  # a user deletion is sticky: the rule is not re-promoted
        store().put(("style_deleted", tenant), key, {"deleted_at": time.time()})
