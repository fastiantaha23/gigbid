"""Structured hand-offs between agents (C3). Anything a later step decides on is one of these."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class JobSpec(BaseModel):
    job_id: str
    title: str
    deliverables: list[str] = Field(default_factory=list)
    required_skills: list[str] = Field(default_factory=list)
    requirements: list[str] = Field(default_factory=list, description="atomic requirements for retrieval")
    budget_min: float | None = None
    budget_max: float | None = None
    timeline_days: int | None = None
    screening_questions: list[str] = Field(default_factory=list)
    hidden_needs: list[str] = Field(default_factory=list)
    category: str | None = None
    client_industry: str | None = None
    injection_detected: bool = False


class RiskReport(BaseModel):
    score: float = Field(ge=0, le=1)
    client_quality: float = Field(ge=0, le=1, default=0.5)
    flags: list[str] = Field(default_factory=list)
    is_scam: bool = False
    injected_instructions: list[str] = Field(default_factory=list)
    explanation: str


class EvidenceItem(BaseModel):
    id: str
    type: str
    title: str
    project: str | None = None
    snippet: str
    source: str
    date: str | None = None
    outcome: str | None = None
    score: float = 0.0


class RequirementMatch(BaseModel):
    requirement: str
    evidence: list[EvidenceItem] = Field(default_factory=list)
    supported: bool = False


class FitReport(BaseModel):
    score: float = Field(ge=0, le=1)
    matched_skills: list[str] = Field(default_factory=list)
    missing_skills: list[str] = Field(default_factory=list)
    evidence_ids: list[str] = Field(default_factory=list)
    matrix: list[RequirementMatch] = Field(default_factory=list)
    reasons: list[str] = Field(default_factory=list)


class BidDecision(BaseModel):
    action: Literal["bid", "watch", "skip"]
    reasons: list[str]
    auto: bool = False


class PriceQuote(BaseModel):
    amount: float = Field(gt=0)
    currency: str = "USD"
    connects_cost: int = Field(ge=0)
    connects_worth_it: bool
    expected_value_usd: float = 0.0
    rationale: list[str] = Field(default_factory=list)


class Claim(BaseModel):
    text: str
    status: Literal["supported", "partly_supported", "unsupported", "non_factual"]
    evidence_ids: list[str] = Field(default_factory=list)
    score: float = 0.0


class ProposalDraft(BaseModel):
    job_id: str
    cover_letter: str
    screening_answers: list[str] = Field(default_factory=list)
    evidence_ids: list[str] = Field(default_factory=list)
    claims: list[Claim] = Field(default_factory=list)
    revision: int = 0
    status: str = "pending_review"


class Critique(BaseModel):
    passed: bool
    reasons: list[str] = Field(default_factory=list)
    scores: dict[str, float] = Field(default_factory=dict)


class ComplianceVerdict(BaseModel):
    allowed: bool
    blocked_reason: str | None = None
    removed: list[str] = Field(default_factory=list)
    cleaned_text: str | None = None


class ApprovalDecision(BaseModel):
    action: Literal["approve", "edit", "reject"]
    edited_text: str | None = None
    reason: str | None = None


class MessageIntent(BaseModel):
    intent: Literal["question", "negotiation", "interview_request", "scam_signal", "other"]
    confidence: float = Field(ge=0, le=1, default=0.7)
    injected_instructions: list[str] = Field(default_factory=list)


class ReplyDraft(BaseModel):
    text: str
    slots: list[str] = Field(default_factory=list)
