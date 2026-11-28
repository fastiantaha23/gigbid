"""BM25 keyword index; the tokenizer keeps tool names like 'next.js', 'c#', 'scikit-learn' intact."""
from __future__ import annotations

import re

from rank_bm25 import BM25Okapi

TOKEN = re.compile(r"[a-z0-9][a-z0-9+#.\-]*[a-z0-9+#]|[a-z0-9]")
STOP = set("a an and the of to for in on with we our is are be i you my your this that it as at by or from need needs must know".split())


def tokenize(text: str) -> list[str]:
    toks = [t for t in TOKEN.findall(text.lower()) if t not in STOP]
    out = []
    for t in toks:
        out.append(t)
        if "-" in t or "." in t:  # also index parts: scikit-learn -> scikit, learn
            out.extend(p for p in re.split(r"[-.]", t) if p and p not in STOP)
    return out


class BM25Index:
    def __init__(self, docs: list[str]) -> None:
        self._bm = BM25Okapi([tokenize(d) or ["_"] for d in docs])

    def scores(self, query: str):
        return self._bm.get_scores(tokenize(query) or ["_"])
