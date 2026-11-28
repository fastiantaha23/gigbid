"""GigBid API (FastAPI). Trace ids start here (X-Trace-Id) and flow through the graph,
every MCP call and the marketplace audit log."""
from __future__ import annotations

import asyncio
import os
import threading
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from agent import db
from agent.mcp_client import HEALTH
from agent.tracing import new_trace_id
from apps.api import streaming
from apps.api.auth.security import create_user
from apps.api.routers import analytics, approvals, auth, jobs, messages, proposals, runs
from apps.api.routers import settings as settings_router
from apps.api.routers.common import save_settings
from apps.api.schemas.models import UserSettings

WEB_DIST = Path(__file__).resolve().parents[1] / "web" / "dist"


def seed_reviewer() -> None:
    email = os.getenv("REVIEWER_EMAIL", "reviewer@gigbid.dev")
    if not db.one("SELECT 1 FROM users WHERE email=?", (email,)):
        u = create_user(email, os.getenv("REVIEWER_PASSWORD", "change-me-reviewer"), "ai_ml")
        save_settings(u, UserSettings(persona="ai_ml", onboarded=True, saved_searches=["rag", "churn", "forecasting"], scout_limit=4))


def warm() -> None:
    from rag.corpus import get_corpus
    from rag.retriever import search_evidence
    for p in ("ai_ml", "fullstack", "data_analyst"):
        try:
            search_evidence(p, "python", 3)
            get_corpus(p).contextual  # noqa: B018
        except Exception:  # noqa: BLE001
            pass


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.conn()
    seed_reviewer()
    threading.Thread(target=warm, daemon=True).start()
    stop = asyncio.Event()
    task = None
    if os.getenv("WORKER_MODE", "inline") == "inline" and os.getenv("INLINE_SCHEDULER", "1") == "1":
        from worker.tasks import inline_scheduler
        task = asyncio.create_task(inline_scheduler(stop))
    yield
    stop.set()
    if task:
        task.cancel()


app = FastAPI(title="GigBid API", version="1.0.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=os.getenv("CORS_ORIGINS", "http://localhost:5173").split(","), allow_credentials=True,
                   allow_methods=["*"], allow_headers=["*"])


@app.middleware("http")
async def trace_mw(request: Request, call_next):
    request.state.trace_id = request.headers.get("x-trace-id") or new_trace_id()
    resp = await call_next(request)
    resp.headers["X-Trace-Id"] = request.state.trace_id
    return resp


@app.get("/api/health", tags=["health"])
def health() -> dict:
    return {"status": "ok", "service": "gigbid-api", **HEALTH.as_dict()}


for r in (auth.router, jobs.router, approvals.router, proposals.router, messages.router, runs.router, analytics.router,
          settings_router.router, streaming.router):
    app.include_router(r, prefix="/api")


@app.exception_handler(PermissionError)
async def perm(_: Request, exc: PermissionError):
    return JSONResponse({"detail": str(exc)}, status_code=403)


# Serve the built React app (single-container deploy). In dev, Vite serves it on :5173.
if WEB_DIST.exists():
    app.mount("/assets", StaticFiles(directory=WEB_DIST / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        f = WEB_DIST / path
        return FileResponse(f if path and f.is_file() else WEB_DIST / "index.html")
