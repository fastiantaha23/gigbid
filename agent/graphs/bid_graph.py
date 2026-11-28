"""Bid graph (one thread per job), hand-written StateGraph (R3, C1).

intake -> Send x3 [job_analyst | risk_assessor | fit_matcher] (parallel) -> decide
  decide --skip/watch--> END
  decide --bid--> pricing -> writer -> verifier -> critic --(fail, <=2)--> writer
                                                         --pass/limit--> compliance
  compliance --blocked--> END (needs_attention, reason in UI)
  compliance --ok--> preview (dry_run) -> approval [interrupt()]
  approval --approve--> execute -> END ; --edit--> preview ; --reject--> END
"""
from __future__ import annotations

from langgraph.graph import END, START, StateGraph
from langgraph.types import Send

from agent.mcp_client import call_tool
from agent.nodes.analyst import job_analyst
from agent.nodes.approval import approval, execute, preview, route_after_approval
from agent.nodes.common import node
from agent.nodes.compliance import compliance
from agent.nodes.critic import critic, route_after_critic
from agent.nodes.decide import decide
from agent.nodes.fit_matcher import fit_matcher
from agent.nodes.pricing import pricing
from agent.nodes.risk_assessor import risk_assessor
from agent.nodes.verifier import verifier
from agent.nodes.writer import writer
from agent.state import BidState


@node("intake")
async def intake(state: dict) -> dict:
    """Scout hands a job id in; fetch the full post through the Marketplace MCP (read)."""
    job = state.get("job") or {}
    if "description" not in job:
        job = await call_tool("scout", "get_job", {"user_id": state["tenant"], "job_id": job["job_id"]})
    return {"job": job, "status": "running", "revisions": 0}


def fan_out(state: dict) -> list[Send]:
    if state.get("status") in ("needs_attention", "dead_letter"):
        return [Send("halt", state)]
    return [Send("job_analyst", state), Send("risk_assessor", state), Send("fit_matcher", state)]


async def halt(state: dict) -> dict:
    return {}


def route_decision(state: dict) -> str:
    if state.get("status") in ("needs_attention", "dead_letter"):
        return "end"
    return "pricing" if (state.get("decision") or {}).get("action") == "bid" else "end"


def route_simple(next_node: str):
    def r(state: dict) -> str:
        return "end" if state.get("status") in ("needs_attention", "dead_letter", "watch", "skipped") else next_node
    return r


def build_bid_graph(checkpointer=None, store=None):
    g = StateGraph(BidState)
    g.add_node("intake", intake)
    g.add_node("halt", halt)
    g.add_node("job_analyst", job_analyst)
    g.add_node("risk_assessor", risk_assessor)
    g.add_node("fit_matcher", fit_matcher)
    g.add_node("decide", decide)
    g.add_node("pricing", pricing)
    g.add_node("writer", writer)
    g.add_node("verifier", verifier)
    g.add_node("critic", critic)
    g.add_node("compliance", compliance)
    g.add_node("preview", preview)
    g.add_node("approval", approval)
    g.add_node("execute", execute)

    g.add_edge(START, "intake")
    g.add_conditional_edges("intake", fan_out, ["job_analyst", "risk_assessor", "fit_matcher", "halt"])
    g.add_edge("halt", END)
    g.add_edge(["job_analyst", "risk_assessor", "fit_matcher"], "decide")
    g.add_conditional_edges("decide", route_decision, {"pricing": "pricing", "end": END})
    g.add_conditional_edges("pricing", route_simple("writer"), {"writer": "writer", "end": END})
    g.add_conditional_edges("writer", route_simple("verifier"), {"verifier": "verifier", "end": END})
    g.add_conditional_edges("verifier", route_simple("critic"), {"critic": "critic", "end": END})
    g.add_conditional_edges("critic", route_after_critic, {"writer": "writer", "compliance": "compliance", "end": END})
    g.add_conditional_edges("compliance", route_simple("preview"), {"preview": "preview", "end": END})
    g.add_conditional_edges("preview", route_simple("approval"), {"approval": "approval", "end": END})
    g.add_conditional_edges("approval", route_after_approval, {"execute": "execute", "preview": "preview", "end": END})
    g.add_edge("execute", END)
    return g.compile(checkpointer=checkpointer, store=store)
