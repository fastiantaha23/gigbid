"""Node wrapper: tracing span, per-node retries + timeout, step/token budgets (C4, C7)."""
from __future__ import annotations

import asyncio
import functools
import time
from typing import Any, Awaitable, Callable

from langgraph.errors import GraphBubbleUp

from agent import settings
from agent.mcp_client import MarketplaceDegraded
from agent.tracing import current_trace, span, trace

TERMINAL = {"needs_attention", "dead_letter", "skipped", "rejected", "submitted", "watch"}


def node(name: str, retries: int = 1, timeout: float = 120.0):
    def deco(fn: Callable[[dict], Awaitable[dict]]):
        @functools.wraps(fn)
        async def wrapper(state: dict) -> dict[str, Any]:
            if state.get("status") in ("needs_attention", "dead_letter"):
                return {}
            max_steps = int(settings.get("budgets.max_graph_steps", 40))
            max_tokens = int(settings.get("budgets.max_tokens_per_job", 24000))
            if state.get("steps", 0) + 1 > max_steps or state.get("tokens", 0) > max_tokens:
                return {"status": "needs_attention", "errors": [f"budget exceeded before {name} "
                                                                f"(steps={state.get('steps', 0)}, tokens={state.get('tokens', 0)})"]}
            t0 = time.time()
            with trace(current_trace.get() or state.get("trace_id")), span(name, kind="node", tenant=state.get("tenant")) as usage:
                last: Exception | None = None
                for attempt in range(retries + 1):
                    try:
                        out = await asyncio.wait_for(fn(state), timeout=timeout)
                        break
                    except (MarketplaceDegraded, GraphBubbleUp):
                        raise  # graph stops; checkpoint kept; worker re-queues and resumes
                    except Exception as e:  # noqa: BLE001
                        last = e
                        await asyncio.sleep(0.2 * (attempt + 1))
                else:
                    return {"status": "dead_letter", "errors": [f"{name}: {type(last).__name__}: {str(last)[:300]}"], "steps": 1}
            out = dict(out or {})
            out["steps"] = 1
            out["tokens"] = usage["in"] + usage["out"]
            m = dict(out.get("metrics") or {})
            m[f"latency.{name}"] = round(time.time() - t0, 4)
            m[f"tokens.{name}"] = usage["in"] + usage["out"]
            m[f"usd.{name}"] = usage["usd"]
            out["metrics"] = m
            return out
        wrapper.node_name = name  # type: ignore[attr-defined]
        return wrapper
    return deco


def persona_profile(persona: str) -> dict:
    from rag.corpus import get_corpus
    return get_corpus(persona).profile
