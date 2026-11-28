"""Typed graph state with reducers where parallel branches write (C2).

Three things are kept apart:
  * State (this module): what this job/conversation needs right now.
  * Execution trace (agent/tracing.py `spans` + MCP audit log): every tool call and result.
  * Long-term memory (agent/memory/store.py): only promoted knowledge, written by rules.
"""
from __future__ import annotations

import operator
from typing import Annotated, Any, TypedDict


def merge_dicts(a: dict | None, b: dict | None) -> dict:
    return {**(a or {}), **(b or {})}


class BidState(TypedDict, total=False):
    tenant: str
    persona: str
    user_settings: dict[str, Any]
    trace_id: str
    job: dict[str, Any]
    client: dict[str, Any]
    # parallel branch outputs (each branch writes its own key; analyses merged by reducer)
    job_spec: dict[str, Any]
    risk_report: dict[str, Any]
    fit_report: dict[str, Any]
    analyses_done: Annotated[list[str], operator.add]
    evidence: Annotated[list[dict[str, Any]], operator.add]
    evidence_full: list[dict[str, Any]]
    decision: dict[str, Any]
    price_quote: dict[str, Any]
    draft: dict[str, Any]
    drafts: Annotated[list[dict[str, Any]], operator.add]
    claims_before: list[dict[str, Any]]
    critiques: Annotated[list[dict[str, Any]], operator.add]
    revisions: int
    compliance: dict[str, Any]
    dry_run: dict[str, Any]
    approval: dict[str, Any]
    submission: dict[str, Any]
    outcome: dict[str, Any]
    steps: Annotated[int, operator.add]
    tokens: Annotated[int, operator.add]
    status: str  # running | skipped | watch | awaiting_approval | submitted | rejected | needs_attention | dead_letter
    errors: Annotated[list[str], operator.add]
    metrics: Annotated[dict[str, Any], merge_dicts]


class ConversationState(TypedDict, total=False):
    tenant: str
    persona: str
    trace_id: str
    conversation: dict[str, Any]
    last_client_message: str
    intent: dict[str, Any]
    slots: list[str]
    reply: dict[str, Any]
    approval: dict[str, Any]
    sent: dict[str, Any]
    steps: Annotated[int, operator.add]
    tokens: Annotated[int, operator.add]
    metrics: Annotated[dict[str, Any], merge_dicts]
    status: str
    errors: Annotated[list[str], operator.add]
