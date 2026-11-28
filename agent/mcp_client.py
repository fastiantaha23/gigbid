"""MCP client layer (A6): every agent capability is an MCP tool call through here.

* Per-agent allowlists (config mcp.allowlists) - an agent can only call tools it was given.
* Transport: `memory` (real MCP protocol over in-process streams; default for local runs,
  tests and the single-container deploy) or `http` (Streamable HTTP to the separate MCP
  server containers in docker compose).
* Timeouts, bounded retries with exponential backoff, and a degraded mode: when the
  marketplace server/adapter is unreachable, `HEALTH` flips to degraded, the UI shows a
  banner, the work is re-queued by the worker and recovers when calls succeed again.
* `build_multiserver_client()` gives the langchain-mcp-adapters MultiServerMCPClient used by
  the single-agent / supervisor baselines and live mode.
"""
from __future__ import annotations

import asyncio
import json
import os
import time
from contextlib import asynccontextmanager
from typing import Any

from agent import settings
from agent.tracing import current_trace, span

SERVER_OF_TOOL = {
    "search_evidence": "portfolio", "get_case_study": "portfolio", "list_skills": "portfolio",
    "search_jobs": "marketplace", "get_job": "marketplace", "get_client_history": "marketplace",
    "get_connects_balance": "marketplace", "get_pricing_stats": "marketplace", "get_policy": "marketplace",
    "list_conversations": "marketplace", "create_proposal_draft": "marketplace", "submit_proposal": "marketplace",
    "send_message": "marketplace", "get_events": "marketplace",
    "free_slots": "workspace", "create_interview_hold": "workspace", "create_email_draft": "workspace",
}


class ToolNotAllowed(PermissionError):
    pass


class MarketplaceDegraded(RuntimeError):
    pass


class Health:
    def __init__(self) -> None:
        self.marketplace_ok = True
        self.last_error: str | None = None
        self.since: float | None = None

    def fail(self, err: str) -> None:
        if self.marketplace_ok:
            self.since = time.time()
        self.marketplace_ok = False
        self.last_error = err

    def ok(self) -> None:
        self.marketplace_ok = True
        self.last_error = None
        self.since = None

    def as_dict(self) -> dict:
        return {"marketplace": "ok" if self.marketplace_ok else "unavailable", "error": self.last_error, "since": self.since}


HEALTH = Health()


def _server_obj(name: str):
    if name == "portfolio":
        from mcp_servers.portfolio.server import mcp
    elif name == "marketplace":
        from mcp_servers.marketplace.server import mcp
    else:
        from mcp_servers.workspace.server import mcp
    return mcp


@asynccontextmanager
async def _session(server: str):
    transport = os.getenv("MCP_TRANSPORT", settings.get("mcp.transport", "memory"))
    if transport == "memory":
        from mcp.shared.memory import create_connected_server_and_client_session
        async with create_connected_server_and_client_session(_server_obj(server)) as s:
            yield s
    else:
        from mcp import ClientSession
        from mcp.client.streamable_http import streamablehttp_client
        url = os.getenv(f"{server.upper()}_MCP_URL", settings.get(f"mcp.urls.{server}"))
        headers = {"Authorization": f"Bearer {os.getenv('MARKETPLACE_MCP_TOKEN', 'dev-marketplace-token')}"} if server == "marketplace" else {}
        async with streamablehttp_client(url, headers=headers) as (r, w, _):
            async with ClientSession(r, w) as s:
                await s.initialize()
                yield s


def _leaf(e: BaseException) -> BaseException:
    while isinstance(e, BaseExceptionGroup) and e.exceptions:
        e = e.exceptions[0]
    return e


def _parse(res) -> Any:
    if getattr(res, "structuredContent", None):
        sc = res.structuredContent
        return sc.get("result", sc) if isinstance(sc, dict) and set(sc) == {"result"} else sc
    texts = [c.text for c in res.content if getattr(c, "type", "") == "text"]
    if not texts:
        return None
    try:
        return json.loads(texts[0])
    except json.JSONDecodeError:
        return texts[0]


async def call_tool(agent: str, tool: str, args: dict[str, Any], timeout: float = 60.0, retries: int = 2) -> Any:
    allowed = settings.get(f"mcp.allowlists.{agent}", [])
    if tool not in allowed:
        raise ToolNotAllowed(f"agent '{agent}' may not call '{tool}'")
    server = SERVER_OF_TOOL[tool]
    if server == "marketplace" and current_trace.get():
        args = {**args, "trace_id": current_trace.get()}
    last = None
    for attempt in range(retries + 1):
        with span(f"mcp:{server}.{tool}", kind="tool", agent=agent, args=args, attempt=attempt):
            try:
                async with _session(server) as s:
                    res = await asyncio.wait_for(s.call_tool(tool, args), timeout=timeout)
                if res.isError:
                    msg = " ".join(getattr(c, "text", "") for c in res.content)
                    if "MARKETPLACE_UNAVAILABLE" in msg:
                        raise MarketplaceDegraded(msg)
                    raise ValueError(msg[:400])
                if server == "marketplace":
                    HEALTH.ok()
                return _parse(res)
            except BaseException as e:  # noqa: BLE001 - transports raise ExceptionGroups
                leaf = _leaf(e)
                if isinstance(leaf, (ValueError, ToolNotAllowed)):
                    raise leaf from None
                if not isinstance(leaf, (MarketplaceDegraded, TimeoutError, asyncio.TimeoutError, ConnectionError, OSError))                         and "ConnectError" not in repr(leaf) and "MARKETPLACE_UNAVAILABLE" not in str(leaf):
                    raise
                last = leaf
                if server == "marketplace":
                    HEALTH.fail(f"{type(leaf).__name__}: {str(leaf)[:200]}")
                await asyncio.sleep(0.3 * 2 ** attempt)
    if server == "marketplace":
        raise MarketplaceDegraded(str(last))
    raise RuntimeError(f"{tool} failed: {last}")


async def list_tools(server: str) -> list[dict]:
    async with _session(server) as s:
        res = await s.list_tools()
    return [t.model_dump(exclude_none=True) for t in res.tools]


def build_multiserver_client():
    """MultiServerMCPClient over Streamable HTTP for our three servers (+ Upwork in live mode)."""
    from langchain_mcp_adapters.client import MultiServerMCPClient
    conns = {name: {"transport": "streamable_http", "url": url} for name, url in settings.get("mcp.urls", {}).items()}
    conns["marketplace"]["headers"] = {"Authorization": f"Bearer {os.getenv('MARKETPLACE_MCP_TOKEN', 'dev-marketplace-token')}"}
    return MultiServerMCPClient(conns)
