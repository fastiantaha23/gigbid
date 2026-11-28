import asyncio

from mcp.shared.memory import create_connected_server_and_client_session

from mcp_servers.workspace import server as ws


def run(tool, args):
    async def go():
        async with create_connected_server_and_client_session(ws.mcp) as s:
            return await s.call_tool(tool, args)
    return asyncio.run(go())


def test_slots_hold_and_draft(tmp_path, monkeypatch):
    monkeypatch.setattr(ws, "PATH", tmp_path / "ws.json")
    slots = run("free_slots", {"days": 5}).structuredContent["slots"]
    assert slots and "T" in slots[0]
    h1 = run("create_interview_hold", {"slot": slots[0], "conversation_id": "c1", "idempotency_key": "hold-key-1"}).structuredContent
    h2 = run("create_interview_hold", {"slot": slots[0], "conversation_id": "c1", "idempotency_key": "hold-key-1"}).structuredContent
    assert h1 == h2 and h1["status"] == "tentative"
    assert slots[0] not in run("free_slots", {"days": 5}).structuredContent["slots"]   # held slot no longer free
    d = run("create_email_draft", {"to": "a@b.co", "subject": "Interview", "body": "hi", "idempotency_key": "mail-key-1"}).structuredContent
    assert d["status"] == "draft"
