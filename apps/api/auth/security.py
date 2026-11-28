"""Users and sessions: PBKDF2 password hashes, HMAC-signed bearer session tokens, tenant scoping."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import time
import uuid

from fastapi import Depends, HTTPException, Request

from agent import db

SECRET = os.getenv("APP_SECRET_KEY", "dev-only-secret-change-me").encode()
TTL = 7 * 24 * 3600


def hash_pw(pw: str, salt: str | None = None) -> str:
    salt = salt or secrets.token_hex(8)
    return salt + "$" + hashlib.pbkdf2_hmac("sha256", pw.encode(), salt.encode(), 200_000).hex()


def check_pw(pw: str, stored: str) -> bool:
    salt = stored.split("$", 1)[0]
    return hmac.compare_digest(hash_pw(pw, salt), stored)


def make_token(user_id: str) -> str:
    body = base64.urlsafe_b64encode(json.dumps({"u": user_id, "exp": time.time() + TTL}).encode()).decode().rstrip("=")
    sig = hmac.new(SECRET, body.encode(), hashlib.sha256).hexdigest()[:32]
    return f"{body}.{sig}"


def read_token(tok: str) -> str | None:
    try:
        body, sig = tok.rsplit(".", 1)
        if not hmac.compare_digest(sig, hmac.new(SECRET, body.encode(), hashlib.sha256).hexdigest()[:32]):
            return None
        data = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
        return data["u"] if data["exp"] > time.time() else None
    except Exception:  # noqa: BLE001
        return None


def create_user(email: str, password: str, persona: str = "ai_ml") -> dict:
    uid = "u_" + uuid.uuid4().hex[:10]
    db.ex("INSERT INTO users VALUES (?,?,?,?,?,?)", (uid, email.lower(), hash_pw(password), persona, uid, time.time()))
    return {"id": uid, "email": email.lower(), "persona": persona}


def current_user(request: Request) -> dict:
    auth = request.headers.get("authorization", "")
    tok = auth.removeprefix("Bearer ").strip() if auth.startswith("Bearer ") else request.query_params.get("token", "")
    uid = read_token(tok) if tok else None
    if not uid:
        raise HTTPException(401, "not signed in")
    u = db.one("SELECT id, email, persona, tenant FROM users WHERE id=?", (uid,))
    if not u:
        raise HTTPException(401, "unknown user")
    return u


CurrentUser = Depends(current_user)
