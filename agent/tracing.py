"""End-to-end tracing (E3). One trace id flows UI -> API -> graph -> MCP -> audit log.

Spans are stored locally (SQLite `spans` table, viewable at /runs/{id}) and, when
LANGFUSE_PUBLIC_KEY/SECRET_KEY are set, mirrored to self-hosted Langfuse. All attributes
pass through PII masking first.
"""
from __future__ import annotations

import contextvars
import time
import uuid
from contextlib import contextmanager
from typing import Any

from agent import db
from agent.guardrails import mask_obj

current_trace: contextvars.ContextVar[str | None] = contextvars.ContextVar("trace_id", default=None)
current_span: contextvars.ContextVar[str | None] = contextvars.ContextVar("span_id", default=None)
_usage: contextvars.ContextVar[dict | None] = contextvars.ContextVar("usage", default=None)


def new_trace_id() -> str:
    return uuid.uuid4().hex


@contextmanager
def trace(trace_id: str | None = None):
    tok = current_trace.set(trace_id or current_trace.get() or new_trace_id())
    try:
        yield current_trace.get()
    finally:
        current_trace.reset(tok)


@contextmanager
def span(name: str, kind: str = "node", **attrs: Any):
    sid = uuid.uuid4().hex[:16]
    parent = current_span.get()
    tok = current_span.set(sid)
    usage = {"in": 0, "out": 0, "usd": 0.0, "model": None}
    utok = _usage.set(usage)
    t0 = time.time()
    err = None
    try:
        yield usage
    except Exception as e:  # recorded, then re-raised
        err = repr(e)[:300]
        raise
    finally:
        _usage.reset(utok)
        current_span.reset(tok)
        outer = _usage.get()
        if outer is not None:
            outer["in"] += usage["in"]
            outer["out"] += usage["out"]
            outer["usd"] += usage["usd"]
        if err:
            attrs["error"] = err
        try:
            db.ex("INSERT INTO spans VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                  (current_trace.get() or "untraced", sid, parent, name, kind, t0, time.time(), usage["in"], usage["out"],
                   usage["usd"], usage["model"], db.jdump(mask_obj(attrs))))
        except Exception:
            pass


def record_llm_usage(model: str, tokens_in: int, tokens_out: int, usd: float) -> None:
    u = _usage.get()
    if u is not None:
        u["in"] += tokens_in
        u["out"] += tokens_out
        u["usd"] += usd
        u["model"] = model


def trace_summary(trace_id: str) -> dict:
    spans = db.q("SELECT * FROM spans WHERE trace_id=? ORDER BY start", (trace_id,))
    if not spans:
        return {"trace_id": trace_id, "spans": []}
    t0 = min(s["start"] for s in spans)
    t1 = max(s["end"] for s in spans)
    nodes = [s for s in spans if s["kind"] == "node"]
    return {"trace_id": trace_id, "duration_s": round(t1 - t0, 3), "spans": spans,
            "tokens": sum(s["tokens_in"] + s["tokens_out"] for s in nodes),
            "usd": round(sum(s["usd"] for s in nodes), 6)}
