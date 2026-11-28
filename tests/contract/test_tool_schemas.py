"""Schema snapshot test: fails CI when an MCP tool signature changes unintentionally.
Regenerate intentionally with: UPDATE_SNAPSHOTS=1 pytest tests/contract"""
import asyncio
import json
import os
from pathlib import Path

import pytest

from agent.mcp_client import list_tools

SNAP = Path(__file__).parent / "snapshots"


@pytest.mark.parametrize("server", ["portfolio", "marketplace", "workspace"])
def test_tool_schema_snapshot(server):
    tools = asyncio.run(list_tools(server))
    current = {t["name"]: {"input": t["inputSchema"], "output": t.get("outputSchema"), "annotations": t.get("annotations")} for t in tools}
    path = SNAP / f"{server}.json"
    if os.getenv("UPDATE_SNAPSHOTS") or not path.exists():
        SNAP.mkdir(exist_ok=True)
        path.write_text(json.dumps(current, indent=1, sort_keys=True), encoding="utf-8")
    expected = json.loads(path.read_text(encoding="utf-8"))
    assert current == expected, f"{server} tool schemas changed; if intended run UPDATE_SNAPSHOTS=1"
