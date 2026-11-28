"""Ingestion: loaders, chunkers and metadata (B1).

Sources: persona corpora (CV, case studies, READMEs, code, reviews, labelled past proposals),
user uploads from the UI (Markdown / text / PDF), and GitHub repos via rag/ingest/github.py.
Every chunk carries persona, type, project, skills, date, client industry and outcome.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from agent.settings import ROOT

PERSONA_DIR = ROOT / "data" / "personas"
USER_DIR = ROOT / "data" / "processed" / "uploads"


def load_persona(persona: str) -> dict:
    data = json.loads((PERSONA_DIR / f"{persona}.json").read_text(encoding="utf-8"))
    extra = USER_DIR / f"{persona}.jsonl"
    if extra.exists():
        data["items"] += [json.loads(line) for line in extra.read_text(encoding="utf-8").splitlines() if line.strip()]
    return data


def list_personas() -> list[str]:
    return sorted(p.stem for p in PERSONA_DIR.glob("*.json"))


def fixed_chunks(text: str, size: int = 400, overlap: int = 50) -> list[str]:
    """V0 chunker: fixed character windows, blind to structure."""
    out, i = [], 0
    while i < len(text):
        out.append(text[i:i + size])
        i += size - overlap
    return out or [""]


def structural_chunks(item: dict) -> list[str]:
    """Item-aware chunker: Markdown sections / code functions, each prefixed with the title."""
    text = item["text"]
    parts = re.split(r"\n(?=#+ |def |class )", text) if item["type"] in ("case_study", "readme", "code") else [text]
    return [f"{item['title']}: {p.strip()}" for p in parts if p.strip()]


def context_line(item: dict) -> str:
    """V6 contextual retrieval: a context sentence prepended to each chunk. Generated from
    metadata (deterministic) instead of an LLM call per chunk; see DATA_CARD."""
    bits = [f"From {item['persona']}'s {item['type'].replace('_', ' ')}"]
    if item.get("project"):
        bits.append(f"about project '{item['project']}'")
    if item.get("client_industry"):
        bits.append(f"for a {item['client_industry']} client")
    if item.get("skills"):
        bits.append("involving " + ", ".join(item["skills"][:6]))
    return " ".join(bits) + "."


def ingest_upload(persona: str, title: str, text: str, kind: str = "case_study", skills: list[str] | None = None,
                  project: str | None = None, industry: str | None = None) -> dict:
    """Incremental re-index entry point used by the UI upload screen."""
    USER_DIR.mkdir(parents=True, exist_ok=True)
    slug = project or re.sub(r"\W+", "-", title.lower()).strip("-")[:40]
    item = {"id": f"{persona}-upload-{slug}", "persona": persona, "type": kind, "project": slug, "title": title,
            "text": text, "skills": skills or [], "date": None, "client_industry": industry, "outcome": None,
            "source": f"upload://{slug}"}
    with (USER_DIR / f"{persona}.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(item) + "\n")
    return item


def pdf_text(path: Path) -> str:
    try:
        from pypdf import PdfReader
        return "\n".join(p.extract_text() or "" for p in PdfReader(str(path)).pages)
    except Exception:
        return ""
