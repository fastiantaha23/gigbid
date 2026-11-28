"""Request/response models (the TypeScript client is generated from these via OpenAPI)."""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class LoginIn(BaseModel):
    email: str = Field(min_length=3, max_length=200)
    password: str = Field(min_length=6, max_length=200)


class RegisterIn(LoginIn):
    persona: Literal["ai_ml", "fullstack", "data_analyst"] = "ai_ml"


class TokenOut(BaseModel):
    token: str
    user_id: str
    persona: str
    onboarded: bool


class UserSettings(BaseModel):
    persona: Literal["ai_ml", "fullstack", "data_analyst"] = "ai_ml"
    marketplace: Literal["gigsim", "upwork_live"] = "gigsim"
    hourly_rate: float = Field(default=30, gt=0, le=1000)
    min_budget: float = Field(default=200, ge=0)
    weekly_connects_budget: int = Field(default=80, ge=0, le=1000)
    saved_searches: list[str] = Field(default_factory=lambda: ["python", "dashboard"])
    autonomy: Literal["suggest", "auto_skip_low_fit"] = "suggest"
    scouting_enabled: bool = True
    scout_limit: int = Field(default=6, ge=1, le=50)
    onboarded: bool = False


class JobCard(BaseModel):
    job_id: str
    title: str | None = None
    category: str | None = None
    skills: list[str] = []
    budget: dict[str, Any] | None = None
    connects_cost: int | None = None
    fit: float | None = None
    risk: float | None = None
    risk_flags: list[str] = []
    is_scam: bool = False
    action: str | None = None
    reasons: list[str] = []
    price: float | None = None
    status: str | None = None
    errors: list[str] = []


class InboxOut(BaseModel):
    items: list[JobCard]
    health: dict[str, Any]


class JobDetail(BaseModel):
    job_id: str
    status: str | None
    thread_id: str
    values: dict[str, Any]
    pending_approval: dict[str, Any] | None = None
    next: list[str] = []


class ApprovalIn(BaseModel):
    action: Literal["approve", "edit", "reject"]
    edited_text: str | None = Field(default=None, max_length=5000)
    reason: str | None = Field(default=None, max_length=500)
    slot: str | None = None


class RunRef(BaseModel):
    run_id: str | None = None
    status: str
    trace_id: str | None = None


class RegenerateIn(BaseModel):
    paragraph: int = Field(ge=0, le=20)


class UploadIn(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    text: str = Field(min_length=20, max_length=50000)
    kind: Literal["case_study", "readme", "review", "cv"] = "case_study"
    skills: list[str] = []
    industry: str | None = None


class ConnectIn(BaseModel):
    provider: Literal["upwork", "github"]
    access_token: str = Field(min_length=8, max_length=4000)
