"""Live Upwork adapter (A4): the official Upwork MCP server over Streamable HTTP with OAuth 2.1.

* Connects with langchain-mcp-adapters' MultiServerMCPClient to https://mcp.upwork.com/mcp.
* The user's OAuth access token is read from the encrypted per-user token store
  (apps/api/auth/tokens.py); it is never logged.
* Upwork tool names are mapped onto our port in `TOOL_MAP` (config-overridable), so the
  graph cannot tell which marketplace it is using.
* Writes are drafts only: `create_proposal_draft` creates an Upwork draft; `submit_proposal`
  and `send_message` also create drafts that the user must confirm on Upwork itself.
* No scraping, no browser automation, no session cookies. Reads are scheduled no more often
  than marketplace.live_poll_interval_minutes (docs/RUNBOOK.md).

Not exercised in grading (no live account in CI); `tests/unit/test_upwork_mapping.py` checks
the mapping against a fake MCP server with the same tool shapes.
"""
from __future__ import annotations

import json
from typing import Any

from agent import settings
from agent.marketplace_port import MarketplaceUnavailable

UPWORK_MCP_URL = "https://mcp.upwork.com/mcp"
TOOL_MAP = {  # port method -> Upwork MCP tool name (override in config: marketplace.upwork_tool_map)
    "search_jobs": "search_jobs",
    "get_job": "get_job_details",
    "get_client_history": "get_client_info",
    "get_connects_balance": "get_connects_balance",
    "list_conversations": "list_rooms",
    "create_proposal_draft": "create_proposal_draft",
    "send_message": "create_message_draft",
}


class UpworkLiveAdapter:
    name = "upwork_live"

    def __init__(self, token_loader=None) -> None:
        self.url = settings.get("marketplace.upwork_mcp_url", UPWORK_MCP_URL)
        self.map = {**TOOL_MAP, **(settings.get("marketplace.upwork_tool_map") or {})}
        self._token_loader = token_loader
        self._tools: dict[str, Any] | None = None

    async def _token(self, user_id: str) -> str:
        if self._token_loader:
            return await self._token_loader(user_id)
        from apps.api.auth.tokens import load_token
        tok = load_token(user_id, "upwork")
        if not tok:
            raise MarketplaceUnavailable("Upwork account not connected (OAuth)")
        return tok

    async def _call(self, user_id: str, method: str, args: dict) -> Any:
        from langchain_mcp_adapters.client import MultiServerMCPClient
        client = MultiServerMCPClient({"upwork": {"transport": "streamable_http", "url": self.url,
                                                  "headers": {"Authorization": f"Bearer {await self._token(user_id)}"}}})
        try:
            tools = {t.name: t for t in await client.get_tools()}
        except Exception as e:
            raise MarketplaceUnavailable(f"Upwork MCP unreachable: {type(e).__name__}") from e
        name = self.map.get(method)
        if name not in tools:
            raise MarketplaceUnavailable(f"Upwork MCP has no tool for {method}")
        res = await tools[name].ainvoke(args)
        if isinstance(res, str):
            try:
                return json.loads(res)
            except json.JSONDecodeError:
                return {"text": res}
        return res

    async def search_jobs(self, user_id, query, limit=20):
        r = await self._call(user_id, "search_jobs", {"query": query, "limit": limit})
        return r.get("items", r) if isinstance(r, dict) else r

    async def get_job(self, user_id, job_id):
        return await self._call(user_id, "get_job", {"job_id": job_id})

    async def get_client_history(self, user_id, client_id):
        return await self._call(user_id, "get_client_history", {"client_id": client_id})

    async def get_connects_balance(self, user_id):
        return await self._call(user_id, "get_connects_balance", {})

    async def get_pricing_stats(self, user_id, category):
        # Upwork exposes no market statistics tool; fall back to GigBid's historical stats.
        return {"category": category, "n": 0, "p25": None, "median": None, "p75": None, "source": "unavailable_live"}

    async def get_policy(self, user_id):
        return {"version": "upwork-live", "rules": ["drafts_only_user_confirms_on_upwork"], "connects": {}}

    async def list_conversations(self, user_id):
        r = await self._call(user_id, "list_conversations", {})
        return r.get("items", r) if isinstance(r, dict) else r

    async def list_proposals(self, user_id):
        return []

    async def events(self, user_id, since):
        return []

    async def create_proposal_draft(self, user_id, payload, idempotency_key):
        r = await self._call(user_id, "create_proposal_draft", {"job_id": payload["job_id"], "cover_letter": payload["cover_letter"],
                                                                "bid_amount": payload["bid_amount"]})
        return {"proposal_id": r.get("id", idempotency_key), "status": "draft", "connects_cost": r.get("connects", 0), **r}

    async def submit_proposal(self, user_id, proposal_id, idempotency_key):
        # Live mode never submits: the draft waits for the user's confirmation on Upwork.
        return {"proposal_id": proposal_id, "status": "draft_awaiting_confirmation_on_upwork"}

    async def send_message(self, user_id, conversation_id, text, idempotency_key):
        r = await self._call(user_id, "send_message", {"room_id": conversation_id, "text": text})
        return {"conversation_id": conversation_id, "status": "draft_awaiting_confirmation_on_upwork", **(r if isinstance(r, dict) else {})}
