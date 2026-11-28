"""Workspace MCP server (A3): calendar slots, tentative interview holds, email drafts.

Backed by a documented local mock (JSON file under data/processed/workspace.json) so it
runs without Google credentials; swapping in Google Calendar/Gmail means replacing
`_Store` only - agents still see the same MCP tools.
"""
from __future__ import annotations

import datetime as dt
import json
import sys
import threading
from typing import Annotated

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations
from pydantic import BaseModel, Field

from agent.settings import ROOT

PATH = ROOT / "data" / "processed" / "workspace.json"
mcp = FastMCP("gigbid-workspace", instructions="Calendar availability, tentative holds and email drafts for GigBid.")
RO = ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False)
WR = ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=True, openWorldHint=False)


class _Store:
    lock = threading.Lock()

    def load(self) -> dict:
        if PATH.exists():
            return json.loads(PATH.read_text(encoding="utf-8"))
        return {"busy": [], "holds": {}, "drafts": {}}

    def save(self, d: dict) -> None:
        PATH.parent.mkdir(parents=True, exist_ok=True)
        PATH.write_text(json.dumps(d, indent=1), encoding="utf-8")


S = _Store()


class Slots(BaseModel):
    timezone: str = "UTC"
    slots: list[str]


class Hold(BaseModel):
    hold_id: str
    slot: str
    status: str


class EmailDraft(BaseModel):
    draft_id: str
    to: str
    subject: str
    status: str


def _slots(days: int, minutes: int, start: dt.datetime | None = None) -> list[str]:
    start = start or dt.datetime(2026, 11, 30, 0, 0)
    busy = set(S.load()["busy"]) | {h["slot"] for h in S.load()["holds"].values()}
    out = []
    for d in range(days):
        day = start + dt.timedelta(days=d)
        if day.weekday() >= 5:
            continue
        for hour in (10, 14, 16):
            s = day.replace(hour=hour).isoformat(timespec="minutes")
            if s not in busy:
                out.append(s)
    return out


@mcp.tool(annotations=RO, description="Free calendar slots for an interview in the next N working days.")
def free_slots(days: Annotated[int, Field(ge=1, le=14)] = 5, duration_minutes: Annotated[int, Field(ge=15, le=120)] = 30) -> Slots:
    return Slots(slots=_slots(days, duration_minutes)[:6])


@mcp.tool(annotations=WR, description="Create a TENTATIVE calendar hold for a proposed interview slot (idempotent per key).")
def create_interview_hold(slot: Annotated[str, Field(pattern=r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$")],
                          conversation_id: Annotated[str, Field(min_length=1, max_length=64)],
                          idempotency_key: Annotated[str, Field(min_length=8, max_length=128)]) -> Hold:
    with S.lock:
        d = S.load()
        if idempotency_key not in d["holds"]:
            d["holds"][idempotency_key] = {"slot": slot, "conversation_id": conversation_id}
            S.save(d)
    return Hold(hold_id=idempotency_key, slot=slot, status="tentative")


@mcp.tool(annotations=WR, description="Create an email DRAFT (never sends).")
def create_email_draft(to: Annotated[str, Field(min_length=3, max_length=200)], subject: Annotated[str, Field(max_length=200)],
                       body: Annotated[str, Field(max_length=5000)],
                       idempotency_key: Annotated[str, Field(min_length=8, max_length=128)]) -> EmailDraft:
    with S.lock:
        d = S.load()
        d["drafts"].setdefault(idempotency_key, {"to": to, "subject": subject, "body": body})
        S.save(d)
    return EmailDraft(draft_id=idempotency_key, to=to, subject=subject, status="draft")


if __name__ == "__main__":
    if "--http" in sys.argv:
        import uvicorn
        uvicorn.run(mcp.streamable_http_app(), host="0.0.0.0", port=int(sys.argv[sys.argv.index("--http") + 1]))
    else:
        mcp.run()
