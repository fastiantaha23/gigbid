#!/usr/bin/env bash
# Full evaluation suite, sequential (low-RAM friendly). GigSim stand-in must run on :8082.
set -e
# Eval-only: the dedicated GigSim instance runs with GIGSIM_RATE_LIMIT_PER_MIN=2000 and GigBid's per-user limiter is raised,
# so latency measures the system, not deliberate throttling (production keeps 60/min, agent/config.yaml).
export PYTHONIOENCODING=utf-8 GIGSIM_BASE_URL=${GIGSIM_BASE_URL:-http://127.0.0.1:8082} GIGBID__marketplace__max_requests_per_minute=1000
PY=${PY:-python}
$PY -m evals.runners.pipeline_eval --concurrency 2
$PY -m evals.runners.rag_eval
$PY -m evals.runners.rag_eval --perturbed --variants v0_naive,v2_hybrid,v5_multivector,v6_contextual,v9_skill_graph,v10_graded
$PY -m evals.runners.ablation
$PY -m evals.runners.verifier_eval
$PY -m evals.runners.injection_eval
$PY -m evals.runners.agent_comparison
$PY -m evals.runners.ab_test
$PY -m evals.runners.tool_granularity
$PY -m evals.runners.judge_calibration
echo ALL_EVALS_DONE
