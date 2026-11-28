# Runbook

## Run locally (no Docker, no API key)
```powershell
python -m venv .venv; .venv\Scripts\pip install -e ".[dev,report]"
cd apps/web; npm ci; npm run build; cd ../..
.venv\Scripts\python -m uvicorn sim.gigsim_standin.app:app --port 8081      # terminal 1
$env:REVIEWER_PASSWORD="choose-one"; .venv\Scripts\python -m uvicorn apps.api.main:app --port 8000   # terminal 2
```
Open http://127.0.0.1:8000 and sign in as `reviewer@gigbid.dev` with the password you set.
Embedding/reranker models (~150 MB) download on first use; set `EMBEDDINGS_BACKEND=hashing` on very small machines.

## Run everything in containers
`docker compose -f infra/docker-compose.yml up --build` → UI on :8080. Add `--profile local-llm` for Ollama.

## Schedules (E1)
| Work | GigSim | Live Upwork | Why |
|---|---|---|---|
| Scout saved searches | every 30 min | every **240 min** | Upwork treats aggressive polling as scraping; most posts stay open for days, so a 4-hour interval loses little and keeps us at ≤ 6 read calls per search per day. |
| Analyse queued jobs | every 10 s, concurrency 2 | same | bounded CPU / token spend |
| Sync events + client messages | every 2 min | every 30 min | replies are time-sensitive but infrequent |
| Retry degraded tasks | backoff, 5 attempts → dead letter | same | |

Idempotency: one bid-graph thread per job (`bid:{tenant}:{job_id}`); a finished thread is never re-run;
submissions use idempotency keys derived from the thread, so a worker restart never double-submits.

## Change the marketplace (viva Q7)
`agent/config.yaml → marketplace.mode: upwork_live` (and connect Upwork in onboarding). Nothing in
`agent/` changes: the Marketplace MCP server swaps its adapter behind the same port.

## Policy change request (2 Nov)
Edit `agent/config.yaml → bidding.policy_updates`. See `docs/CHANGE_REQUEST.md`.

## Crash-and-resume demo (C6, viva Q2)
1. Analyse a job until it waits for approval. 2. Stop the API process. 3. Start it again.
4. The job is still "awaiting approval" (state is in the checkpointer). Approve in the UI.
5. `GET :8081/proposals?freelancer_id=<user>` shows exactly one submitted proposal; approving again returns 409.
Automated in `tests/integration/test_bid_graph.py::test_good_job_pauses_for_approval_and_submits_exactly_once`.

## Kill the marketplace (viva Q1)
Stop GigSim (or the marketplace MCP container). Within one scheduler tick the UI shows the banner;
running jobs move to `queued_degraded`; restart GigSim and they resume.

## Replay a job from any node
Job detail → Checkpoint history → "Replay from here" (`POST /api/jobs/{id}/replay/{checkpoint_id}`).

## Secrets
Only from environment variables (`.env.example` lists them). OAuth tokens are Fernet-encrypted in
`oauth_tokens`; logs and traces pass through `agent/guardrails.mask_obj`.
