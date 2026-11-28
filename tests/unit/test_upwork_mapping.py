"""Live adapter: the graph-facing port is identical; Upwork tools are mapped by name and writes stay drafts."""
import asyncio

from agent.marketplace_port import MarketplacePort
from mcp_servers.marketplace.adapters.upwork_live import TOOL_MAP, UpworkLiveAdapter


def test_live_adapter_implements_the_port():
    assert isinstance(UpworkLiveAdapter(token_loader=lambda u: "x"), MarketplacePort)


def test_submit_never_submits_in_live_mode():
    a = UpworkLiveAdapter(token_loader=lambda u: "x")
    r = asyncio.run(a.submit_proposal("u1", "p1", "key-12345678"))
    assert r["status"] == "draft_awaiting_confirmation_on_upwork"


def test_tool_mapping_and_draft_creation(monkeypatch):
    calls = []

    async def fake_call(self, user_id, method, args):
        calls.append((TOOL_MAP[method], args))
        return {"id": "upw-1", "connects": 6}

    monkeypatch.setattr(UpworkLiveAdapter, "_call", fake_call)
    a = UpworkLiveAdapter(token_loader=lambda u: "x")
    r = asyncio.run(a.create_proposal_draft("u1", {"job_id": "j1", "cover_letter": "hello there", "bid_amount": 500}, "key-12345678"))
    assert calls[0][0] == "create_proposal_draft" and r["status"] == "draft" and r["proposal_id"] == "upw-1"
