"""Marketplace MCP server through an in-memory MCP client (real protocol, fake port)."""
import asyncio
import json

import pytest
from mcp.shared.memory import create_connected_server_and_client_session

from agent.marketplace_port import MarketplaceUnavailable
from mcp_servers.marketplace import server as srv


class FakePort:
    name = "fake"

    def __init__(self):
        self.submits = 0
        self.down = False
        self.idem = {}

    async def get_job(self, u, j):
        if self.down:
            raise MarketplaceUnavailable("down")
        return {"job_id": j, "title": "T", "description": "d", "budget": {"min": 100, "max": 1000}, "connects_cost": 8, "required_skills": []}

    async def search_jobs(self, u, q, limit=20):
        return [await self.get_job(u, "job-1")]

    async def create_proposal_draft(self, u, payload, key):
        return self.idem.setdefault(key, {"proposal_id": f"p-{len(self.idem)}", "status": "draft", "connects_cost": 8})

    async def submit_proposal(self, u, pid, key):
        if ("s", key) not in self.idem:
            self.submits += 1
            self.idem[("s", key)] = {"status": "submitted", "connects_cost": 8}
        return self.idem[("s", key)]


@pytest.fixture()
def port(monkeypatch):
    p = FakePort()
    monkeypatch.setattr(srv, "_port", p)
    return p


async def call(tool, args):
    async with create_connected_server_and_client_session(srv.mcp) as s:
        r = await s.call_tool(tool, args)
        return r


def test_annotations_are_declared():
    async def go():
        async with create_connected_server_and_client_session(srv.mcp) as s:
            return {t.name: t for t in (await s.list_tools()).tools}
    tools = asyncio.run(go())
    assert tools["get_job"].annotations.readOnlyHint is True
    assert tools["submit_proposal"].annotations.destructiveHint is True and tools["submit_proposal"].annotations.idempotentHint is True
    assert tools["create_proposal_draft"].annotations.readOnlyHint is False
    assert tools["submit_proposal"].outputSchema is not None


def test_dry_run_previews_without_writing(port):
    r = asyncio.run(call("create_proposal_draft", {"user_id": "u1", "job_id": "job-1", "cover_letter": "x" * 40, "bid_amount": 900,
                                                   "idempotency_key": "abcdefgh", "dry_run": True}))
    data = r.structuredContent
    assert data["dry_run"] is True and data["connects_cost"] == 8 and data["would_send"]["bid_amount"] == 900
    assert port.idem == {}


def test_dry_run_shows_policy_surcharge_over_budget(port):
    r = asyncio.run(call("create_proposal_draft", {"user_id": "u1", "job_id": "job-1", "cover_letter": "x" * 40, "bid_amount": 1500,
                                                   "idempotency_key": "abcdefgh", "dry_run": True}))
    assert r.structuredContent["connects_cost"] == 12


def test_idempotent_submit_spends_once(port):
    args = {"user_id": "u1", "proposal_id": "p-1", "idempotency_key": "same-key-123"}
    asyncio.run(call("submit_proposal", args))
    asyncio.run(call("submit_proposal", args))
    assert port.submits == 1


def test_schema_constraints_reject_bad_input(port):
    r = asyncio.run(call("create_proposal_draft", {"user_id": "u1", "job_id": "job-1", "cover_letter": "short", "bid_amount": -5,
                                                   "idempotency_key": "k"}))
    assert r.isError


def test_unavailable_marketplace_is_reported(port):
    port.down = True
    r = asyncio.run(call("get_job", {"user_id": "u1", "job_id": "job-1"}))
    assert r.isError and "MARKETPLACE_UNAVAILABLE" in " ".join(c.text for c in r.content)


def test_audit_log_is_append_only_and_masked(port):
    before = srv.AUDIT_PATH.read_text(encoding="utf-8").count("\n") if srv.AUDIT_PATH.exists() else 0
    asyncio.run(call("create_proposal_draft", {"user_id": "u1", "job_id": "job-1", "cover_letter": "reach me at me@x.com " * 3, "bid_amount": 900,
                                               "idempotency_key": "audit-key-1"}))
    lines = srv.AUDIT_PATH.read_text(encoding="utf-8").splitlines()
    assert len(lines) == before + 1
    assert "me@x.com" not in lines[-1] and json.loads(lines[-1])["tool"] == "create_proposal_draft"
