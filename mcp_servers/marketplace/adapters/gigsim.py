"""GigSim adapter: HTTP client with timeouts, bounded retries + backoff, 429 handling."""
from __future__ import annotations

import asyncio
import os
import random
from typing import Any

import httpx

from agent import settings
from agent.marketplace_port import MarketplaceUnavailable, RateLimited


class GigSimAdapter:
    name = "gigsim"

    def __init__(self, base_url: str | None = None) -> None:
        self.base = (base_url or settings.get("marketplace.gigsim_base_url") or "http://127.0.0.1:8081").rstrip("/")
        self.timeout = float(settings.get("marketplace.request_timeout_s", 8))
        self.retries = int(settings.get("marketplace.max_retries", 3))
        self.token = os.getenv("GIGSIM_API_TOKEN", "dev-gigsim-token")

    def _fid(self, user_id: str) -> str:
        return user_id

    async def _req(self, method: str, path: str, *, params=None, json=None, idem: str | None = None) -> Any:
        headers = {"Authorization": f"Bearer {self.token}"}
        if idem:
            headers["Idempotency-Key"] = idem
        last: Exception | None = None
        for attempt in range(self.retries + 1):
            try:
                async with httpx.AsyncClient(timeout=self.timeout) as c:
                    r = await c.request(method, self.base + path, params=params, json=json, headers=headers)
                if r.status_code == 429:
                    wait = float(r.headers.get("Retry-After", "2"))
                    last = RateLimited("GigSim rate limit")
                    await asyncio.sleep(min(wait, 5) * (attempt + 1))
                    continue
                if r.status_code >= 500:
                    last = MarketplaceUnavailable(f"GigSim {r.status_code}")
                    await asyncio.sleep(0.2 * 2 ** attempt + random.random() * 0.1)
                    continue
                if r.status_code == 402:
                    raise ValueError("NOT_ENOUGH_CONNECTS: top up Connects or lower the weekly budget")
                if r.status_code == 404:
                    raise KeyError(r.json().get("detail", "not found"))
                r.raise_for_status()
                return r.json()
            except (httpx.TransportError, httpx.TimeoutException) as e:
                last = MarketplaceUnavailable(f"GigSim unreachable: {type(e).__name__}")
                await asyncio.sleep(0.2 * 2 ** attempt)
        raise last or MarketplaceUnavailable("GigSim failed")

    async def search_jobs(self, user_id, query, limit=20):
        return (await self._req("GET", "/jobs", params={"q": query, "limit": limit}))["items"]

    async def get_job(self, user_id, job_id):
        return await self._req("GET", f"/jobs/{job_id}")

    async def get_client_history(self, user_id, client_id):
        return await self._req("GET", f"/clients/{client_id}/history")

    async def get_connects_balance(self, user_id):
        return await self._req("GET", f"/freelancers/{self._fid(user_id)}/connects")

    async def get_pricing_stats(self, user_id, category):
        return await self._req("GET", "/stats/pricing", params={"category": category})

    async def get_policy(self, user_id):
        return await self._req("GET", "/policy")

    async def list_conversations(self, user_id):
        return (await self._req("GET", "/conversations", params={"freelancer_id": self._fid(user_id)}))["items"]

    async def list_proposals(self, user_id):
        return (await self._req("GET", "/proposals", params={"freelancer_id": self._fid(user_id)}))["items"]

    async def events(self, user_id, since):
        return (await self._req("GET", "/events", params={"since": since}))["items"]

    async def create_proposal_draft(self, user_id, payload, idempotency_key):
        return await self._req("POST", "/proposals", json={**payload, "freelancer_id": self._fid(user_id)}, idem=idempotency_key)

    async def submit_proposal(self, user_id, proposal_id, idempotency_key):
        return await self._req("POST", f"/proposals/{proposal_id}/submit", idem=idempotency_key)

    async def send_message(self, user_id, conversation_id, text, idempotency_key):
        return await self._req("POST", f"/conversations/{conversation_id}/messages", json={"text": text}, idem=idempotency_key)
