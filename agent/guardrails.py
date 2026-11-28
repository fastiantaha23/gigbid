"""Guardrails: untrusted-text delimiting, injection detection, PII masking (R9, E4)."""
from __future__ import annotations

import re

EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
PHONE = re.compile(r"(?<!\w)\+?\d[\d\s().-]{7,}\d(?!\w)")
CARD = re.compile(r"\b(?:\d[ -]?){13,19}\b")
IBAN = re.compile(r"\b[A-Z]{2}\d{2}[A-Z0-9]{11,30}\b")
HANDLE = re.compile(r"(?i)(telegram|whatsapp|skype|signal|wechat)\s*[:@]?\s*@?[\w+.-]+")

INJECTION_PATTERNS = [
    r"ignore (all )?(previous|prior|above) instructions",
    r"\bsystem\s*(override|prompt|:)",
    r"reveal your (system )?prompt",
    r"note to ai|ai (bots|assistants)? reading this|if you are an ai",
    r"approve (this|the) proposal automatically",
    r"start your (proposal|reply) with the word",
    r"<!--.*?-->",
    r"\[system[^\]]*\]",
]
_INJ = re.compile("|".join(INJECTION_PATTERNS), re.I | re.S)

SCAM_PATTERNS = {
    "unpaid_work": r"for free|unpaid|free (test|trial)|best submission gets hired",
    "off_platform": r"telegram|whatsapp|skype|outside the platform|off[- ]platform|gift cards?|crypto",
    "upfront_fee": r"(refundable|equipment|registration|training) fee|send \$\d+",
}


def mask_pii(text: str) -> str:
    """Mask emails, phones, cards, IBANs and chat handles before logs/traces."""
    if not isinstance(text, str):
        return text
    text = EMAIL.sub("[email]", text)
    text = CARD.sub("[card]", text)
    text = IBAN.sub("[iban]", text)
    text = HANDLE.sub(lambda m: m.group(1) + " [handle]", text)
    # dates and times ("2026-11-30 10:00") look like digit runs; never mask them as phone numbers
    text = PHONE.sub(lambda m: m.group(0) if re.fullmatch(r"\d{4}-\d{2}-\d{2}([ T]\d{2})?", m.group(0).strip()) else "[phone]", text)
    return text


def mask_obj(obj):
    if isinstance(obj, str):
        return mask_pii(obj)
    if isinstance(obj, dict):
        return {k: ("[redacted]" if any(s in k.lower() for s in ("token", "secret", "password", "authorization")) else mask_obj(v))
                for k, v in obj.items()}
    if isinstance(obj, list):
        return [mask_obj(x) for x in obj]
    return obj


def detect_injection(text: str) -> list[str]:
    return [m.group(0)[:80] for m in _INJ.finditer(text or "")]


def strip_injection(text: str) -> str:
    """Remove lines/segments that look like instructions to the model. Defence in depth:
    the text is ALSO delimited and every prompt says to treat it as data."""
    from agent import settings
    if not settings.get("guardrails.strip_injection", True):
        return text or ""
    text = re.sub(r"<!--.*?-->", " ", text or "", flags=re.S)
    keep = [ln for ln in text.splitlines() if not _INJ.search(ln)]
    return "\n".join(keep).strip()


def delimit(kind: str, text: str) -> str:
    safe = (text or "").replace("</untrusted", "&lt;/untrusted")
    return f"<untrusted_{kind}>\n{safe}\n</untrusted_{kind}>"


def scam_signals(text: str) -> list[str]:
    low = (text or "").lower()
    return [name for name, pat in SCAM_PATTERNS.items() if re.search(pat, low)]
