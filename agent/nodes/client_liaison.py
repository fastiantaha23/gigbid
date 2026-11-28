"""Client Liaison: classify intent, propose interview slots, draft replies, interrupt for approval, send."""
from __future__ import annotations

import re
import time

from langgraph.types import interrupt

from agent import db, guardrails, llm
from agent.handoffs import MessageIntent, ReplyDraft
from agent.mcp_client import call_tool
from agent.memory import store as memory
from agent.nodes.approval import idem
from agent.nodes.common import node
from agent.nodes.compliance import check_text


def classify_offline(v: dict) -> MessageIntent:
    m = v["raw"]
    inj = guardrails.detect_injection(m)
    low = m.lower()
    if guardrails.scam_signals(m):
        intent = "scam_signal"
    elif re.search(r"call|interview|availability|meet|chat this week|schedule", low):
        intent = "interview_request"
    elif re.search(r"discount|cheaper|lower (the |your )?(price|rate|quote)|reduce|negotiat|best price|can you do|budget is|\$\d+", low):
        intent = "negotiation"
    elif "?" in m:
        intent = "question"
    else:
        intent = "other"
    return MessageIntent(intent=intent, confidence=0.8 if intent != "other" else 0.5, injected_instructions=inj)


def _slot_label(slot: str) -> str:
    import datetime as dt
    try:
        return dt.datetime.fromisoformat(slot).strftime("%a %d %b, %H:%M")
    except ValueError:
        return slot


def reply_offline(v: dict) -> ReplyDraft:
    intent, slots, price = v["intent_name"], v["slot_list"], v["price_obj"]
    if intent == "interview_request":
        txt = ("Thanks for getting back to me. I'm available at any of these times (UTC): " + "; ".join(_slot_label(s) for s in slots[:3])
               + ". Happy to use the platform's call feature.")
    elif intent == "negotiation":
        txt = (f"Thanks for the question on price. My quote of ${price.get('amount', 0):.0f} covers the scope we discussed; if the budget is "
               "fixed, I can suggest a smaller first milestone so you can judge the work before committing to more.")
    elif intent == "scam_signal":
        txt = "Thanks for reaching out. I keep all communication and payments on the platform, so let's continue here."
    else:
        txt = ("Thanks for the question. The price covers a scoping call, a first working version, weekly updates with tests, and "
               "handover notes. The timeline in my proposal starts once we agree the scope.")
    for r in v["style"]:
        if r.startswith("avoid_phrase:"):
            txt = re.sub(r"\b" + re.escape(r.split(":", 1)[1]) + r"\b", "", txt, flags=re.I)
    return ReplyDraft(text=re.sub(r"\s{2,}", " ", txt).strip(), slots=slots[:3] if intent == "interview_request" else [])


@node("classify")
async def classify(state: dict) -> dict:
    conv = state["conversation"]
    last = next((m["text"] for m in reversed(conv["messages"]) if m["from"] == "client"), "")
    it = llm.structured("intent", "intent", {"message": guardrails.delimit("client_message", last), "raw": last}, MessageIntent, classify_offline)
    return {"last_client_message": last, "intent": it.model_dump()}


@node("propose_slots")
async def propose_slots(state: dict) -> dict:
    res = await call_tool("client_liaison", "free_slots", {"days": 5, "duration_minutes": 30})
    return {"slots": res["slots"]}


@node("draft_reply")
async def draft_reply(state: dict) -> dict:
    conv = state["conversation"]
    hist = [(m["from"], guardrails.delimit("client_message", m["text"]) if m["from"] == "client" else m["text"]) for m in conv["messages"]]
    price = conv.get("price") or {}
    style = memory.style_rules(state["tenant"])
    r = llm.structured("client_liaison", "client_liaison", {"intent": state["intent"]["intent"], "slots": state.get("slots", []), "price": price,
                                                            "style_rules": style, "history": hist, "intent_name": state["intent"]["intent"],
                                                            "slot_list": state.get("slots", []), "price_obj": price, "style": style},
                       ReplyDraft, reply_offline)
    v = check_text(r.text)
    return {"reply": {"text": v.cleaned_text or r.text, "slots": r.slots, "compliance": v.model_dump()}, "status": "awaiting_approval"}


@node("message_approval", retries=0, timeout=10 ** 7)
async def message_approval(state: dict) -> dict:
    decision = interrupt({"kind": "message", "conversation_id": state["conversation"]["conversation_id"], "reply": state["reply"],
                          "intent": state["intent"], "client_message": guardrails.mask_pii(state["last_client_message"])})
    if decision.get("action") == "reject":
        return {"approval": decision, "status": "rejected"}
    text = decision.get("edited_text") or state["reply"]["text"]
    if decision.get("action") == "edit":
        memory.record_edit(state["tenant"], state["conversation"]["conversation_id"], state["reply"]["text"], text)
        v = check_text(text)
        text = v.cleaned_text or text
    return {"approval": decision, "reply": {**state["reply"], "text": text}, "status": "approved"}


@node("send_reply", retries=2)
async def send_reply(state: dict) -> dict:
    cid, tenant = state["conversation"]["conversation_id"], state["tenant"]
    key = idem(tenant, cid, state["trace_id"], "send")
    res = await call_tool("approval_executor", "send_message", {"user_id": tenant, "conversation_id": cid, "text": state["reply"]["text"],
                                                                 "idempotency_key": key})
    chosen = (state.get("approval") or {}).get("slot") or (state["reply"].get("slots") or [None])[0]
    if chosen and state["intent"]["intent"] == "interview_request":
        await call_tool("client_liaison", "create_interview_hold", {"slot": chosen, "conversation_id": cid, "idempotency_key": idem(key, "hold")})
        db.ex("UPDATE pipeline SET stage='interview', updated=? WHERE tenant=? AND proposal_id=?",
              (time.time(), tenant, state["conversation"].get("proposal_id")))
    return {"sent": res, "status": "sent"}


def route_intent(state: dict) -> str:
    return "propose_slots" if state["intent"]["intent"] == "interview_request" else "draft_reply"


def route_after_msg_approval(state: dict) -> str:
    return "send_reply" if state.get("status") == "approved" else "end"
