"""Portfolio tool implementations (pure functions; server.py wraps them as MCP tools)."""
from __future__ import annotations

import os

from pydantic import BaseModel, Field

from rag.corpus import get_corpus
from rag.retriever import search_evidence as _search

DEFAULT_PERSONA = os.getenv("PORTFOLIO_PERSONA", "ai_ml")


class EvidenceFilters(BaseModel):
    type: list[str] | None = Field(default=None, description="cv | case_study | readme | code | review")
    since: str | None = Field(default=None, description="ISO date; only items on/after it")
    industry: str | None = None


class Evidence(BaseModel):
    id: str
    type: str
    title: str
    project: str | None = None
    snippet: str
    source: str
    date: str | None = None
    outcome: str | None = None
    score: float


class EvidenceList(BaseModel):
    persona: str
    items: list[Evidence]


class CaseStudy(BaseModel):
    id: str
    title: str
    text: str
    skills: list[str]
    client_industry: str | None = None
    date: str | None = None
    related_items: list[str] = []


class SkillList(BaseModel):
    persona: str
    skills: list[str]


def search(requirement: str, k: int, filters: EvidenceFilters | None, persona: str | None) -> EvidenceList:
    p = persona or DEFAULT_PERSONA
    items = _search(p, requirement, k, filters.model_dump(exclude_none=True) if filters else None)
    return EvidenceList(persona=p, items=[Evidence(**i) for i in items])


def case_study(item_id: str, persona: str | None) -> CaseStudy:
    p = next((x for x in ("ai_ml", "fullstack", "data_analyst") if item_id.startswith(x)), persona or DEFAULT_PERSONA)
    c = get_corpus(p)
    if item_id not in c.items:
        raise ValueError(f"NOT_FOUND: {item_id}")
    it = c.items[item_id]
    related = [x["id"] for x in c.evidence if x.get("project") and x.get("project") == it.get("project") and x["id"] != item_id]
    return CaseStudy(id=it["id"], title=it["title"], text=it["text"], skills=it.get("skills", []),
                     client_industry=it.get("client_industry"), date=it.get("date"), related_items=related)


def skills(persona: str | None) -> SkillList:
    p = persona or DEFAULT_PERSONA
    return SkillList(persona=p, skills=get_corpus(p).skills)
