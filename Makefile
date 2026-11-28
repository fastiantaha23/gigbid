PY ?= python
.PHONY: install dev test test-all eval eval-smoke seed demo lint gen-api web report

install:            ## Python + web dependencies
	$(PY) -m pip install -e ".[dev,report]"
	cd apps/web && npm ci

seed:               ## regenerate the deterministic GigSim stand-in corpus + dev set
	$(PY) scripts/generate_standin_data.py

dev:                ## GigSim on :8081, API (+inline worker, built UI) on :8000, Vite on :5173
	$(PY) -m uvicorn sim.gigsim_standin.app:app --port 8081 & \
	$(PY) -m uvicorn apps.api.main:app --port 8000 --reload & \
	cd apps/web && npm run dev

test:               ## unit + MCP in-memory + contract snapshot tests
	$(PY) -m pytest -q tests/unit tests/contract mcp_servers

test-all: test      ## + integration (needs GigSim on :8081) + Playwright
	$(PY) -m pytest -q tests/integration
	cd apps/web && npx playwright test

eval:               ## full dev-set evaluation -> evals/results/*.json (needs GigSim on :8082)
	$(PY) -m evals.runners.rag_eval
	$(PY) -m evals.runners.rag_eval --perturbed --variants v0_naive,v2_hybrid,v5_multivector,v6_contextual,v9_skill_graph,v10_graded
	$(PY) -m evals.runners.ablation
	$(PY) -m evals.runners.verifier_eval
	$(PY) -m evals.runners.pipeline_eval
	$(PY) -m evals.runners.injection_eval
	$(PY) -m evals.runners.agent_comparison
	$(PY) -m evals.runners.tool_granularity
	$(PY) -m evals.runners.judge_calibration
	$(PY) scripts/results_table.py

eval-smoke:         ## 30-job smoke eval with CI gates
	$(PY) -m evals.runners.pipeline_eval --smoke
	$(PY) scripts/check_eval_gates.py evals/results/pipeline_smoke.json

demo:               ## everything in containers
	docker compose -f infra/docker-compose.yml up --build

gen-api:            ## regenerate the typed TS client from FastAPI's OpenAPI
	$(PY) scripts/export_openapi.py apps/web/openapi.json && cd apps/web && npm run gen:api

web:
	cd apps/web && npm run build

report:             ## render docs/report/GigBid_RnD_Report.pdf from evals/results
	$(PY) scripts/build_report.py

lint:
	$(PY) -m ruff check .
	$(PY) scripts/check_repo_rules.py
