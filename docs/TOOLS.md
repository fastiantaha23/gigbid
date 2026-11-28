# Tools (MCP surface)

Every agent capability is an MCP tool with a schema, an owner and a test. Agents call tools only through
`agent/mcp_client.py`, which enforces per-agent allowlists (`agent/config.yaml → mcp.allowlists`).
Schemas are snapshotted in `tests/contract/snapshots/*.json`; CI fails on an unintended change.

| Tool | Server | R/W | Annotations (readOnly / destructive / idempotent) | Auth | Used by |
|---|---|---|---|---|---|
| `search_evidence(requirement, k, filters, persona)` | portfolio | read | ✔ / ✘ / ✔ | none (local, read-only) | fit_matcher, writer, critic |
| `get_case_study(id, persona)` | portfolio | read | ✔ / ✘ / ✔ | none | writer |
| `list_skills(persona)` | portfolio | read | ✔ / ✘ / ✔ | none | fit_matcher |
| resources `portfolio://case/{id}`, `portfolio://proposal/{id}`, `portfolio://skills` | portfolio | read | – | none | hosts (Claude Desktop, Cursor) |
| prompts `answer_screening_question`, `prove_requirement`, `tailor_opening` | portfolio | – | – | none | hosts |
| `search_jobs(user_id, query, limit)` | marketplace | read | ✔ / ✘ / ✔ | Bearer (HTTP) + per-user rate limit | scout |
| `get_job(user_id, job_id)` | marketplace | read | ✔ / ✘ / ✔ | Bearer | scout (intake) |
| `get_client_history(user_id, client_id)` | marketplace | read | ✔ / ✘ / ✔ | Bearer | risk_assessor |
| `get_connects_balance(user_id)` | marketplace | read | ✔ / ✘ / ✔ | Bearer | pricing |
| `get_pricing_stats(user_id, category)` | marketplace | read | ✔ / ✘ / ✔ | Bearer | pricing |
| `get_policy(user_id)` | marketplace | read | ✔ / ✘ / ✔ | Bearer | pricing |
| `list_conversations(user_id)` | marketplace | read | ✔ / ✘ / ✔ | Bearer | client_liaison |
| `get_events(user_id, since)` | marketplace | read | ✔ / ✘ / ✔ | Bearer | scout (pipeline sync) |
| `create_proposal_draft(..., idempotency_key, dry_run)` | marketplace | write (draft, spends nothing) | ✘ / ✘ / ✔ | Bearer, human approval for non-dry-run | approval_executor (after interrupt) |
| `submit_proposal(user_id, proposal_id, idempotency_key, dry_run)` | marketplace | write, **spends Connects** | ✘ / ✔ / ✔ | Bearer, only after approval | approval_executor |
| `send_message(user_id, conversation_id, text, idempotency_key, dry_run)` | marketplace | write | ✘ / ✔ / ✔ | Bearer, only after approval | approval_executor |
| `free_slots(days, duration_minutes)` | workspace | read | ✔ / ✘ / ✔ | none (local mock) | client_liaison |
| `create_interview_hold(slot, conversation_id, idempotency_key)` | workspace | write (tentative) | ✘ / ✘ / ✔ | none | client_liaison (after approval) |
| `create_email_draft(to, subject, body, idempotency_key)` | workspace | write (draft only) | ✘ / ✘ / ✔ | none | client_liaison |

Every write: Pydantic-constrained inputs, declared output schema, mandatory `idempotency_key`
(retries never submit twice or spend twice), `dry_run` preview shown on the approval screen, and an
append-only, PII-masked audit line (`user, tool, args, result, trace_id`) in
`data/processed/marketplace_audit.jsonl`.

## Third-party servers

| Server | Transport | Used for | Trust rationale (one line) |
|---|---|---|---|
| Upwork official MCP (`https://mcp.upwork.com/mcp`) | Streamable HTTP + OAuth 2.1 | live marketplace adapter (`mcp_servers/marketplace/adapters/upwork_live.py`) | First-party server of the platform itself; every write is a draft the user confirms on Upwork, tokens stored encrypted per user. |
| GitHub MCP (`https://api.githubcopilot.com/mcp/`) | Streamable HTTP, user PAT | repo README/code ingestion (`rag/ingest/github.py`) | Maintained by GitHub; we call only the read-only `get_file_contents`, with a fine-grained read-only token. |

## Degraded mode (A6)
Timeouts (60 s), 2 retries with exponential backoff, then `MarketplaceDegraded`: the API health flag
flips, the UI shows the red "Marketplace unavailable" banner, the job is re-queued (`queued_degraded`)
with its checkpoint intact, and the worker resumes it from the last node when calls succeed again.
Code: `agent/mcp_client.py` (`call_tool`, `HEALTH`), `worker/engine.py` (`run_bid` except branch),
`apps/web/src/components/common.tsx` (`DegradedBanner`).
