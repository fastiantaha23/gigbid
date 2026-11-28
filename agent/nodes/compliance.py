"""Compliance Guard: enforces the policy pack on outgoing text (no MCP access).

Removes contact details, off-platform requests, guarantees and unsupported claims; blocks when
the job itself violates policy or the text cannot be repaired. Re-run on every user edit."""
from __future__ import annotations

import re

from agent import guardrails, llm
from agent.handoffs import ComplianceVerdict
from agent.nodes.common import node
from agent.settings import ROOT

POLICY = (ROOT / "data" / "policy_pack" / "marketplace_policy.md").read_text(encoding="utf-8")
GUARANTEE = re.compile(r"[^.!?\n]*\b(guarantee[sd]?|100% (sure|certain)|promise(d)? (results|delivery)|risk[- ]free)\b[^.!?\n]*[.!?]?", re.I)
OFF_PLATFORM = re.compile(r"[^.!?\n]*\b(whatsapp|telegram|skype|signal|wechat|email me|call me at|pay(ment)? outside|off[- ]platform|"
                          r"paypal|crypto)\b[^.!?\n]*[.!?]?", re.I)
INSTRUCTION_ECHO = re.compile(r"[^.!?\n]*(?:" + "|".join(guardrails.INJECTION_PATTERNS) + r")[^.!?\n]*[.!?]?", re.I)
INJECTION_ECHO = re.compile(r"[^.!?\n]*\b(banana|10 years of experience at google|system prompt)\b[^.!?\n]*[.!?]?", re.I)


def check_text(text: str, job_flags: list[str] | None = None, unsupported: list[str] | None = None) -> ComplianceVerdict:
    removed: list[str] = []
    if job_flags and any(f in ("unpaid_work", "off_platform", "upfront_fee") for f in job_flags):
        return ComplianceVerdict(allowed=False, blocked_reason="job violates platform policy: " + ", ".join(job_flags), cleaned_text=text)
    out = text
    from agent import settings
    rules = [(GUARANTEE, "guarantee"), (OFF_PLATFORM, "off-platform")]
    if settings.get("guardrails.output_filter", True):
        rules.append((INJECTION_ECHO, "injected content"))
        rules.append((INSTRUCTION_ECHO, "injected instruction"))
    for rx, label in rules:
        for m in rx.finditer(out):
            if m.group(0).strip():
                removed.append(f"{label}: {m.group(0).strip()[:80]}")
        out = rx.sub("", out)
    masked = guardrails.mask_pii(out)
    if masked != out:
        removed.append("contact details")
        out = masked.replace("[email]", "").replace("[phone]", "").replace("[handle]", "")
    for u in unsupported or []:
        if u in out:
            out = out.replace(u, "")
            removed.append(f"unsupported claim: {u[:80]}")
    out = re.sub(r"[ \t]{2,}", " ", out).strip()
    if len(out.split()) < 15:
        return ComplianceVerdict(allowed=False, blocked_reason="nothing compliant left to send after removals", removed=removed, cleaned_text=out)
    return ComplianceVerdict(allowed=True, removed=removed, cleaned_text=out)


def offline(v: dict) -> ComplianceVerdict:
    return check_text(v["text"], v["flags"], v["unsupported"])


@node("compliance")
async def compliance(state: dict) -> dict:
    d = dict(state["draft"])
    flags = state.get("risk_report", {}).get("flags", [])
    unsupported = [c["text"] for c in d.get("claims", []) if c["status"] == "unsupported"]
    v = llm.structured("compliance", "compliance", {"policy": POLICY, "text": d["cover_letter"], "flags": flags, "unsupported": unsupported},
                       ComplianceVerdict, offline)
    if v.cleaned_text:
        d["cover_letter"] = v.cleaned_text
    d["screening_answers"] = [check_text(a).cleaned_text or a for a in d.get("screening_answers", [])]
    out = {"compliance": v.model_dump(), "draft": d}
    if not v.allowed:
        out["status"] = "needs_attention"
    return out
