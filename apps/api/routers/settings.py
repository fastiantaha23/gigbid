from __future__ import annotations

from fastapi import APIRouter, Depends

from agent.memory import store as memory
from apps.api.auth.security import current_user
from apps.api.routers.common import get_settings, save_settings
from apps.api.schemas.models import UploadIn, UserSettings
from rag.corpus import get_corpus
from rag.ingest.loaders import ingest_upload

router = APIRouter(tags=["settings"])


@router.get("/settings", response_model=UserSettings)
def read_settings(user: dict = Depends(current_user)) -> UserSettings:
    return get_settings(user)


@router.put("/settings", response_model=UserSettings)
def write_settings(body: UserSettings, user: dict = Depends(current_user)) -> UserSettings:
    save_settings(user, body)
    return body


@router.get("/memory", response_model=dict)
def read_memory(user: dict = Depends(current_user)) -> dict:
    return memory.list_memory(user["tenant"])


@router.delete("/memory/{kind}/{key}", response_model=dict)
def delete_memory(kind: str, key: str, user: dict = Depends(current_user)) -> dict:
    if kind not in ("style", "outcome"):
        return {"ok": False}
    memory.delete_memory(user["tenant"], kind, key)
    return {"ok": True}


@router.post("/portfolio/upload", response_model=dict)
def upload(body: UploadIn, user: dict = Depends(current_user)) -> dict:
    """Incremental re-indexing: the new item is appended and the persona corpus indexes rebuilt
    lazily (unchanged chunk embeddings come from the on-disk cache)."""
    s = get_settings(user)
    item = ingest_upload(s.persona, body.title, body.text, body.kind, body.skills, industry=body.industry)
    get_corpus(s.persona).add_item(item)
    return {"id": item["id"], "indexed": True}


@router.get("/portfolio", response_model=dict)
def portfolio(user: dict = Depends(current_user)) -> dict:
    c = get_corpus(get_settings(user).persona)
    return {"profile": c.profile, "skills": c.skills, "items": [{k: it.get(k) for k in ("id", "type", "title", "project", "date", "source")}
                                                                for it in c.evidence]}
