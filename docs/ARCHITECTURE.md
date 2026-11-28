# Architecture

```
React (Vite, TS) ──REST + SSE──▶ FastAPI ──▶ worker (Arq/Redis, or inline scheduler)
                                    │              │
                                    │        LangGraph: bid graph (thread per job)
                                    │                   conversation graph (thread per conversation)
                                    │        Postgres / SQLite checkpointer · LangGraph store (memory)
                                    │              │ MCP (in-memory or Streamable HTTP), per-agent allowlists
                                    ▼              ▼
                  Portfolio MCP (read)   Marketplace MCP (read + approved writes)   Workspace MCP
                         │                       │ MarketplacePort (R1)
                   RAG indexes            ┌──────┴────────┐
                  (fastembed, BM25,   GigSim adapter   Upwork live adapter ──▶ official Upwork MCP (OAuth 2.1)
                   skill graph)          │
                                    GigSim (stand-in)
         GitHub MCP (third party) ──▶ repo ingestion into the Portfolio corpus
```

## Bid graph (rendered from code: `docs/images/bid_graph.mmd`, `python scripts/render_graphs.py`)

```mermaid
graph TD
  start((start)) --> intake
  intake -->|Send| job_analyst & risk_assessor & fit_matcher
  job_analyst --> decide
  risk_assessor --> decide
  fit_matcher --> decide
  decide -->|skip / watch| stop((end))
  decide -->|bid| pricing --> writer --> verifier --> critic
  critic -->|revise, max 2| writer
  critic --> compliance
  compliance -->|blocked: needs attention| stop
  compliance --> preview[preview: dry_run] --> approval{{"approval: interrupt()"}}
  approval -->|approve| execute --> stop
  approval -->|edit: diff, style memory, compliance re-check| preview
  approval -->|reject + reason| stop
```

## Conversation graph (`docs/images/conversation_graph.mmd`)

```mermaid
graph TD
  start((start)) --> classify
  classify -->|interview_request| propose_slots --> draft_reply
  classify -->|question / negotiation / scam_signal / other| draft_reply
  draft_reply --> message_approval{{"approval: interrupt()"}}
  message_approval -->|approve / edit| send_reply --> stop((end))
  message_approval -->|reject| stop
```

## Why each agent exists

| Agent | Why a separate role | MCP tools |
|---|---|---|
| Scout | Scheduled and deterministic; deduplicates by id **and** content hash so re-posts don't cost a second analysis. | search_jobs, get_job, get_events |
| Job Analyst | Turns untrusted prose into a `JobSpec`; it is the only node that reads the raw post, and it flags injected instructions. | none |
| Risk Assessor | Client history plus scam and injection signals. In the offline monolith baseline without this role, scams with good skill overlap get bids (`evals/results/agent_comparison.json`). | get_client_history |
| Fit Matcher | Builds a requirement→evidence matrix with graded retrieval; it is allowed to say "no evidence", which drives honest skips. | search_evidence, list_skills |
| Pricing Strategist | Market stats, floor, budget ceiling, Connects expected value and policy updates, all from config. | get_pricing_stats, get_policy, get_connects_balance |
| Proposal Writer | Writes only from evidence items and cites each one; applies promoted style memory. | search_evidence, get_case_study |
| Verifier (claim check) | Splits claims and removes unsupported ones **before** the Critic sees the draft (R5). | none (uses retrieved evidence) |
| Critic | Grounding, personalisation, length and screening answers; at most 2 revisions. | search_evidence |
| Compliance Guard | Policy pack: contact details, off-platform requests, guarantees, injected text, unsupported claims. It can block. | none |
| Client Liaison | Intent, interview slots and reply drafts; same approval gate. | list_conversations, workspace tools |

Parallelism: `intake` fans out with `Send` to the three analysis nodes; their outputs land in separate
state keys, and the list-valued keys (`analyses_done`, `evidence`) use `operator.add` reducers.

## State, trace and memory are kept apart (C2)
* **State** (`agent/state.py`): typed `BidState` / `ConversationState`. Job, analyses, evidence, decision,
  price, drafts, critiques, compliance, approval, submission, budgets.
* **Execution trace** (`agent/tracing.py` → `spans`, plus the marketplace audit log): every node and MCP
  tool call with args (PII-masked), latency, tokens and cost under one trace id that starts at the HTTP
  request (`X-Trace-Id`).
* **Long-term memory** (`agent/memory/store.py`, LangGraph `SqliteStore`): only *promoted* knowledge, written
  by `agent/memory/promotion_rules.py`. Style rules need the same edit in ≥ 3 different jobs and no
  contradiction in the last 5. Outcome hints need ≥ 5 proposals in a category and a +15-point reply lift.
  Raw tool output never reaches memory. Users can see and delete both stores in Settings.

## Budgets and failure handling (C4, C7)
Step budget 40 and token budget 24k per thread (config); exceeding either sets `needs_attention`. Each
node has a timeout and retries; cheap nodes fall back from the routed model to `fallback_model`, then to
the deterministic rules; a node that still fails sets `dead_letter`. Marketplace outages raise
`MarketplaceDegraded`: the checkpoint is kept and the worker resumes later. GigSim 429s respect
`Retry-After`; 5xx errors back off exponentially.

## Models (open-first)
Every node's model is set in `agent/config.yaml` (`models.profiles.open.nodes`): small `gpt-oss-20b` for
cheap nodes, `gpt-oss-120b` for Writer/Critic/Liaison via any OpenAI-compatible open-model host (Groq,
OpenRouter, Together, vLLM, Ollama). Embeddings (`bge-small-en-v1.5`) and the reranker
(`ms-marco-MiniLM-L-6-v2`) are open models on CPU (fastembed/ONNX) in both profiles. With no API key the
`offline` provider runs each node's deterministic rule implementation, which is what produced every
number in `evals/results/` (see the report for what that does and does not show).
