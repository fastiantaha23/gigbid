# Submission checklist (AI-4016 GigBid)

## Done and in this folder
| Item | Where |
|---|---|
| Full repo in the required structure | this folder |
| R&D report PDF (≤ 10 pages) | `docs/report/GigBid_RnD_Report.pdf` |
| Technical write-up text (1,200–1,800 words) | `docs/WRITEUP.md` (publish it) |
| README with demo GIF, architecture, RAG table, multi-agent table | `README.md`, `docs/images/demo.gif` |
| Results that every number cites | `evals/results/*.json` |
| Portfolio MCP server + its README (uvx / Docker) | `mcp_servers/portfolio/` |
| TOOLS, DATA_CARD, RUNBOOK, EXTENSION (X2), AI_USAGE, CHANGE_REQUEST, ADRs | `docs/` |
| Graphs rendered from code | `docs/images/bid_graph.mmd`, `conversation_graph.mmd` |
| Playwright report (6/6 passing) | `apps/web/playwright-report/index.html` |
| App screenshots | `docs/images/screens/` |
| `docker compose up` | `infra/docker-compose.yml` (validated with `docker compose config`) |
| CI: lint, unit, contract, integration, Playwright, 30-job smoke eval with gates | `.github/workflows/` |

## Only you can do these (before the deadline)
1. **GitHub:** create a public repo and commit your work in meaningful steps, not one giant commit
   (the brief says commit history is reviewed). Never commit `.env`.
2. **Deploy** with the single-container image `infra/docker/deploy.Dockerfile` (UI + API + worker + MCP servers +
   GigSim stand-in; it needs about 1.5 GB RAM because the embedding and reranker models load in memory). On Render: New Web Service → Docker →
   Dockerfile path `infra/docker/deploy.Dockerfile`, root = repo. Set `APP_SECRET_KEY`, `TOKEN_ENCRYPTION_KEY`,
   `REVIEWER_PASSWORD` (and `EMBEDDINGS_BACKEND=hashing` if the free tier has < 1 GB RAM). Put the URL in the README. Keep it live until grades are released.
3. **Reviewer login:** `reviewer@gigbid.dev` plus the password you set. Put it in a **private Classroom comment**, never in the repo.
4. **3-minute demo video:** one job inbox → approved proposal, one scam caught, one injected instruction
   ignored, one client reply handled. The flow in `docs/images/screens/` is a ready script.
5. **Publish** `docs/WRITEUP.md` on LinkedIn, Medium or your blog, and add the link to the README.
6. **Judge calibration:** fill `human_score` (1–5) for the 30 rows in
   `evals/datasets/judge_calibration_labels.csv`, run `python -m evals.runners.judge_calibration`, then `make report`.
7. **Optional, adds marks:** set `LLM_API_KEY` (Groq/OpenRouter free tier, open models) and rerun `make eval` to fill the
   LLM-only comparisons; connect your Upwork account for live mode; get classmates to do the blind pairwise ratings.
8. **Viva:** read `docs/ARCHITECTURE.md`, `docs/RUNBOOK.md` (it answers the viva questions) and the report. You must be
   able to explain and change this system live.

## Honest limitations to state if asked
* The kit had no GigSim, persona data or dev set. Everything runs on a deterministic synthetic stand-in
  (`sim/gigsim_standin`, `scripts/generate_standin_data.py`). Rerun `make eval` on the official data.
* No LLM key was available, so agents ran their rule-based implementations. Embeddings and the reranker are real
  open models. The ReAct and supervisor baselines and the human panel were not run.
