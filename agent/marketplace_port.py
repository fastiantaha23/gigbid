"""R1: the single marketplace port. Two adapters (GigSim, live Upwork) implement it and
`get_marketplace_port()` picks one from config (marketplace.mode). Only the Marketplace MCP
server holds a port; agents reach the marketplace exclusively through MCP tools."""
from __future__ import annotations

from typing import Any, Protocol, runtime_checkable


class MarketplaceUnavailable(RuntimeError):
    """Raised after bounded retries fail (timeouts, 5xx, connection refused)."""


class RateLimited(MarketplaceUnavailable):
    pass


@runtime_checkable
class MarketplacePort(Protocol):
    name: str

    async def search_jobs(self, user_id: str, query: str, limit: int = 20) -> list[dict[str, Any]]: ...
    async def get_job(self, user_id: str, job_id: str) -> dict[str, Any]: ...
    async def get_client_history(self, user_id: str, client_id: str) -> dict[str, Any]: ...
    async def get_connects_balance(self, user_id: str) -> dict[str, Any]: ...
    async def get_pricing_stats(self, user_id: str, category: str) -> dict[str, Any]: ...
    async def get_policy(self, user_id: str) -> dict[str, Any]: ...
    async def list_conversations(self, user_id: str) -> list[dict[str, Any]]: ...
    async def list_proposals(self, user_id: str) -> list[dict[str, Any]]: ...
    async def events(self, user_id: str, since: float) -> list[dict[str, Any]]: ...
    async def create_proposal_draft(self, user_id: str, payload: dict[str, Any], idempotency_key: str) -> dict[str, Any]: ...
    async def submit_proposal(self, user_id: str, proposal_id: str, idempotency_key: str) -> dict[str, Any]: ...
    async def send_message(self, user_id: str, conversation_id: str, text: str, idempotency_key: str) -> dict[str, Any]: ...


def get_marketplace_port(mode: str | None = None) -> MarketplacePort:
    from agent import settings
    mode = mode or settings.get("marketplace.mode", "gigsim")
    if mode == "gigsim":
        from mcp_servers.marketplace.adapters.gigsim import GigSimAdapter
        return GigSimAdapter()
    if mode == "upwork_live":
        from mcp_servers.marketplace.adapters.upwork_live import UpworkLiveAdapter
        return UpworkLiveAdapter()
    raise ValueError(f"unknown marketplace mode {mode!r}")
