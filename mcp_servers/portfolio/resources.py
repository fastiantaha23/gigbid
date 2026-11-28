from __future__ import annotations

from rag.corpus import get_corpus

PERSONAS = ("ai_ml", "fullstack", "data_analyst")


def _find(item_id: str) -> dict:
    p = next((x for x in PERSONAS if item_id.startswith(x)), None)
    if not p or item_id not in get_corpus(p).items:
        raise ValueError(f"NOT_FOUND: {item_id}")
    return get_corpus(p).items[item_id]


def case(item_id: str) -> str:
    it = _find(item_id)
    return f"# {it['title']}\n\n*type:* {it['type']} · *source:* {it['source']} · *date:* {it.get('date')}\n\n{it['text']}"


def proposal(item_id: str) -> str:
    it = _find(item_id)
    if it["type"] != "past_proposal":
        raise ValueError("NOT_A_PROPOSAL")
    return f"# {it['title']}\n\n*outcome:* **{it['outcome']}** · *category:* {it.get('category')}\n\n{it['text']}"
