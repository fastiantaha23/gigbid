from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from agent import db
from apps.api.auth import tokens
from apps.api.auth.security import check_pw, create_user, current_user, make_token
from apps.api.routers.common import get_settings, save_settings
from apps.api.schemas.models import ConnectIn, LoginIn, RegisterIn, TokenOut, UserSettings

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=TokenOut)
def login(body: LoginIn) -> TokenOut:
    u = db.one("SELECT * FROM users WHERE email=?", (body.email.lower(),))
    if not u or not check_pw(body.password, u["pw_hash"]):
        raise HTTPException(401, "wrong email or password")
    return TokenOut(token=make_token(u["id"]), user_id=u["id"], persona=u["persona"], onboarded=get_settings(u).onboarded)


@router.post("/register", response_model=TokenOut)
def register(body: RegisterIn) -> TokenOut:
    if db.one("SELECT 1 FROM users WHERE email=?", (body.email.lower(),)):
        raise HTTPException(409, "email already registered")
    u = create_user(body.email, body.password, body.persona)
    save_settings(u, UserSettings(persona=body.persona))
    return TokenOut(token=make_token(u["id"]), user_id=u["id"], persona=body.persona, onboarded=False)


@router.get("/me")
def me(user: dict = Depends(current_user)) -> dict:
    return {**user, "connected": tokens.connected(user["id"]), "settings": get_settings(user).model_dump()}


@router.post("/connect")
def connect(body: ConnectIn, user: dict = Depends(current_user)) -> dict:
    """Stores an OAuth access token encrypted. In production the Upwork token arrives via the
    OAuth 2.1 redirect (/auth/upwork/callback); this endpoint is the storage step both use."""
    tokens.save_token(user["id"], body.provider, body.access_token)
    return {"connected": tokens.connected(user["id"])}


@router.delete("/connect/{provider}")
def disconnect(provider: str, user: dict = Depends(current_user)) -> dict:
    tokens.delete_token(user["id"], provider)
    return {"connected": tokens.connected(user["id"])}


@router.get("/upwork/start")
def upwork_start(user: dict = Depends(current_user)) -> dict:
    """OAuth 2.1 (PKCE) authorization URL for the official Upwork MCP server. The MCP server
    advertises its authorization server via /.well-known/oauth-protected-resource."""
    return {"authorize_via": "https://mcp.upwork.com/mcp", "note": "discover the authorization server from the MCP server's "
            "protected-resource metadata, then redirect the user; the callback stores the token with /auth/connect."}
