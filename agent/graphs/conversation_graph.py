"""Conversation graph (one thread per client conversation).

classify -> [interview_request] propose_slots -> draft_reply
         -> [other]                            -> draft_reply
draft_reply -> message_approval [interrupt()] --approve/edit--> send_reply -> END
                                              --reject--> END
"""
from __future__ import annotations

from langgraph.graph import END, START, StateGraph

from agent.nodes.client_liaison import (classify, draft_reply, message_approval, propose_slots, route_after_msg_approval,
                                        route_intent, send_reply)
from agent.state import ConversationState


def build_conversation_graph(checkpointer=None, store=None):
    g = StateGraph(ConversationState)
    g.add_node("classify", classify)
    g.add_node("propose_slots", propose_slots)
    g.add_node("draft_reply", draft_reply)
    g.add_node("message_approval", message_approval)
    g.add_node("send_reply", send_reply)
    g.add_edge(START, "classify")
    g.add_conditional_edges("classify", route_intent, {"propose_slots": "propose_slots", "draft_reply": "draft_reply"})
    g.add_edge("propose_slots", "draft_reply")
    g.add_edge("draft_reply", "message_approval")
    g.add_conditional_edges("message_approval", route_after_msg_approval, {"send_reply": "send_reply", "end": END})
    g.add_edge("send_reply", END)
    return g.compile(checkpointer=checkpointer, store=store)
