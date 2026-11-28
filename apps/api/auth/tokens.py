"""Encrypted per-user OAuth token store (Fernet, key derived from TOKEN_ENCRYPTION_KEY or APP_SECRET_KEY).
Tokens are never logged; the API only ever reports whether a provider is connected."""
from __future__ import annotations

import base64
import hashlib
import os

from cryptography.fernet import Fernet

from agent import db


def _fernet() -> Fernet:
    raw = os.getenv("TOKEN_ENCRYPTION_KEY") or os.getenv("APP_SECRET_KEY", "dev-only-secret-change-me")
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(raw.encode()).digest()))


def save_token(user_id: str, provider: str, token: str) -> None:
    db.ex("INSERT OR REPLACE INTO oauth_tokens VALUES (?,?,?)", (user_id, provider, _fernet().encrypt(token.encode())))


def load_token(user_id: str, provider: str) -> str | None:
    r = db.one("SELECT ciphertext FROM oauth_tokens WHERE user_id=? AND provider=?", (user_id, provider))
    return _fernet().decrypt(r["ciphertext"]).decode() if r else None


def connected(user_id: str) -> list[str]:
    return [r["provider"] for r in db.q("SELECT provider FROM oauth_tokens WHERE user_id=?", (user_id,))]


def delete_token(user_id: str, provider: str) -> None:
    db.ex("DELETE FROM oauth_tokens WHERE user_id=? AND provider=?", (user_id, provider))
