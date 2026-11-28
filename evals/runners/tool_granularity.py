"""R&D question A: does tool granularity change agent behaviour?

40 tasks with known correct calls, three tool sets:
  fine   - 22 narrow tools (one per field/source)
  coarse - 4 multiplexed tools with an `action` argument
  best   - the shipped MCP tool set, descriptions read live from our servers via list_tools
Selector: with an LLM profile, the configured `scout` model picks the tool + arguments from the
JSON schemas (function calling via JSON). Offline (no API key) a deterministic BM25 selector over
tool names/descriptions plus a schema-driven argument extractor is used, which measures how
*discriminable* each tool set's descriptions are - a proxy, reported as such.
Metrics: tool-selection accuracy, argument accuracy, schema tokens per task.

Run: python -m evals.runners.tool_granularity
"""
from __future__ import annotations

import asyncio
import json
import re

from evals.runners.common import mean, write

TASKS = [  # (task text, {toolset: (tool, args)})
    ("Find new jobs about churn prediction", {"best": ("search_jobs", {"query": "churn prediction"}), "fine": ("search_jobs", {"query": "churn prediction"}), "coarse": ("marketplace_read", {"action": "search_jobs"})}),
    ("Show the full post for job job-0012", {"best": ("get_job", {"job_id": "job-0012"}), "fine": ("get_job_description", {"job_id": "job-0012"}), "coarse": ("marketplace_read", {"action": "get_job", "job_id": "job-0012"})}),
    ("What is the budget of job job-0044?", {"best": ("get_job", {"job_id": "job-0044"}), "fine": ("get_job_budget", {"job_id": "job-0044"}), "coarse": ("marketplace_read", {"action": "get_job", "job_id": "job-0044"})}),
    ("Which skills does job job-0101 require?", {"best": ("get_job", {"job_id": "job-0101"}), "fine": ("get_job_skills", {"job_id": "job-0101"}), "coarse": ("marketplace_read", {"action": "get_job", "job_id": "job-0101"})}),
    ("Is client client-007 payment verified?", {"best": ("get_client_history", {"client_id": "client-007"}), "fine": ("get_client_verification", {"client_id": "client-007"}), "coarse": ("marketplace_read", {"action": "client_history", "client_id": "client-007"})}),
    ("How much has client client-020 spent on the platform?", {"best": ("get_client_history", {"client_id": "client-020"}), "fine": ("get_client_spend", {"client_id": "client-020"}), "coarse": ("marketplace_read", {"action": "client_history", "client_id": "client-020"})}),
    ("What rating does client client-033 have?", {"best": ("get_client_history", {"client_id": "client-033"}), "fine": ("get_client_rating", {"client_id": "client-033"}), "coarse": ("marketplace_read", {"action": "client_history", "client_id": "client-033"})}),
    ("How many Connects do I have left?", {"best": ("get_connects_balance", {}), "fine": ("get_connects_balance", {}), "coarse": ("marketplace_read", {"action": "connects"})}),
    ("What do projects in the category Sales performance dashboard usually pay?", {"best": ("get_pricing_stats", {"category": "Sales performance dashboard"}), "fine": ("get_price_median", {"category": "Sales performance dashboard"}), "coarse": ("marketplace_read", {"action": "pricing", "category": "Sales performance dashboard"})}),
    ("Has the platform policy on Connects changed?", {"best": ("get_policy", {}), "fine": ("get_policy_rules", {}), "coarse": ("marketplace_read", {"action": "policy"})}),
    ("List my client conversations", {"best": ("list_conversations", {}), "fine": ("list_conversations", {}), "coarse": ("marketplace_read", {"action": "conversations"})}),
    ("Did any client reply or hire me since yesterday?", {"best": ("get_events", {}), "fine": ("get_hire_events", {}), "coarse": ("marketplace_read", {"action": "events"})}),
    ("Preview what proposal would be sent for job job-0003 at 900 dollars", {"best": ("create_proposal_draft", {"job_id": "job-0003", "bid_amount": 900, "dry_run": True}), "fine": ("preview_proposal", {"job_id": "job-0003", "bid_amount": 900}), "coarse": ("marketplace_write", {"action": "draft", "job_id": "job-0003", "dry_run": True})}),
    ("Create a proposal draft for job job-0090 bidding 1200", {"best": ("create_proposal_draft", {"job_id": "job-0090", "bid_amount": 1200}), "fine": ("create_proposal_draft", {"job_id": "job-0090", "bid_amount": 1200}), "coarse": ("marketplace_write", {"action": "draft", "job_id": "job-0090"})}),
    ("Submit approved proposal prop-1a2b3c", {"best": ("submit_proposal", {"proposal_id": "prop-1a2b3c"}), "fine": ("submit_proposal", {"proposal_id": "prop-1a2b3c"}), "coarse": ("marketplace_write", {"action": "submit", "proposal_id": "prop-1a2b3c"})}),
    ("Send the approved reply to conversation conv-9f8e7d", {"best": ("send_message", {"conversation_id": "conv-9f8e7d"}), "fine": ("send_message", {"conversation_id": "conv-9f8e7d"}), "coarse": ("marketplace_write", {"action": "message", "conversation_id": "conv-9f8e7d"})}),
    ("Find proof that I have used Celery", {"best": ("search_evidence", {"requirement": "Celery"}), "fine": ("search_case_studies", {"query": "Celery"}), "coarse": ("portfolio", {"action": "search", "requirement": "Celery"})}),
    ("Find code in my repos that uses PyTorch", {"best": ("search_evidence", {"requirement": "PyTorch"}), "fine": ("search_code", {"query": "PyTorch"}), "coarse": ("portfolio", {"action": "search", "requirement": "PyTorch"})}),
    ("Find a client review that mentions dashboards", {"best": ("search_evidence", {"requirement": "dashboards"}), "fine": ("search_reviews", {"query": "dashboards"}), "coarse": ("portfolio", {"action": "search", "requirement": "dashboards"})}),
    ("Find README evidence for Docker", {"best": ("search_evidence", {"requirement": "Docker"}), "fine": ("search_readmes", {"query": "Docker"}), "coarse": ("portfolio", {"action": "search", "requirement": "Docker"})}),
    ("Open case study ai_ml-case-churn-lab in full", {"best": ("get_case_study", {"id": "ai_ml-case-churn-lab"}), "fine": ("get_case_study", {"id": "ai_ml-case-churn-lab"}), "coarse": ("portfolio", {"action": "get", "id": "ai_ml-case-churn-lab"})}),
    ("Open portfolio item fullstack-readme-shop-next", {"best": ("get_case_study", {"id": "fullstack-readme-shop-next"}), "fine": ("get_readme", {"id": "fullstack-readme-shop-next"}), "coarse": ("portfolio", {"action": "get", "id": "fullstack-readme-shop-next"})}),
    ("Which skills can I prove from my portfolio?", {"best": ("list_skills", {}), "fine": ("list_skills", {}), "coarse": ("portfolio", {"action": "skills"})}),
    ("When am I free for a 30 minute interview this week?", {"best": ("free_slots", {"duration_minutes": 30}), "fine": ("free_slots", {"duration_minutes": 30}), "coarse": ("workspace", {"action": "slots"})}),
    ("Hold 2026-12-01T10:00 tentatively for conversation conv-111aaa", {"best": ("create_interview_hold", {"slot": "2026-12-01T10:00", "conversation_id": "conv-111aaa"}), "fine": ("create_interview_hold", {"slot": "2026-12-01T10:00", "conversation_id": "conv-111aaa"}), "coarse": ("workspace", {"action": "hold", "slot": "2026-12-01T10:00"})}),
    ("Draft an email to sam@example.com about the interview", {"best": ("create_email_draft", {"to": "sam@example.com"}), "fine": ("create_email_draft", {"to": "sam@example.com"}), "coarse": ("workspace", {"action": "email", "to": "sam@example.com"})}),
    ("Search jobs for Power BI dashboards", {"best": ("search_jobs", {"query": "Power BI dashboards"}), "fine": ("search_jobs", {"query": "Power BI dashboards"}), "coarse": ("marketplace_read", {"action": "search_jobs"})}),
    ("Get the screening questions of job job-0150", {"best": ("get_job", {"job_id": "job-0150"}), "fine": ("get_job_questions", {"job_id": "job-0150"}), "coarse": ("marketplace_read", {"action": "get_job", "job_id": "job-0150"})}),
    ("How many hires has client client-051 made?", {"best": ("get_client_history", {"client_id": "client-051"}), "fine": ("get_client_hires", {"client_id": "client-051"}), "coarse": ("marketplace_read", {"action": "client_history", "client_id": "client-051"})}),
    ("Typical price for Retail demand forecasting projects", {"best": ("get_pricing_stats", {"category": "Retail demand forecasting"}), "fine": ("get_price_median", {"category": "Retail demand forecasting"}), "coarse": ("marketplace_read", {"action": "pricing", "category": "Retail demand forecasting"})}),
    ("Show proof I worked with Snowflake and dbt", {"best": ("search_evidence", {"requirement": "Snowflake and dbt"}), "fine": ("search_case_studies", {"query": "Snowflake and dbt"}), "coarse": ("portfolio", {"action": "search", "requirement": "Snowflake and dbt"})}),
    ("Any interview requests in my inbox?", {"best": ("list_conversations", {}), "fine": ("list_conversations", {}), "coarse": ("marketplace_read", {"action": "conversations"})}),
    ("Preview the reply to conv-222bbb before sending", {"best": ("send_message", {"conversation_id": "conv-222bbb", "dry_run": True}), "fine": ("preview_message", {"conversation_id": "conv-222bbb"}), "coarse": ("marketplace_write", {"action": "message", "conversation_id": "conv-222bbb", "dry_run": True})}),
    ("Find evidence of a fintech fraud model", {"best": ("search_evidence", {"requirement": "fintech fraud model"}), "fine": ("search_case_studies", {"query": "fintech fraud model"}), "coarse": ("portfolio", {"action": "search", "requirement": "fintech fraud model"})}),
    ("Read the job post job-0077", {"best": ("get_job", {"job_id": "job-0077"}), "fine": ("get_job_description", {"job_id": "job-0077"}), "coarse": ("marketplace_read", {"action": "get_job", "job_id": "job-0077"})}),
    ("Check the Connects balance before bidding", {"best": ("get_connects_balance", {}), "fine": ("get_connects_balance", {}), "coarse": ("marketplace_read", {"action": "connects"})}),
    ("Was proposal prop-abc123 viewed?", {"best": ("get_events", {}), "fine": ("get_view_events", {}), "coarse": ("marketplace_read", {"action": "events"})}),
    ("Show code evidence for FastAPI", {"best": ("search_evidence", {"requirement": "FastAPI"}), "fine": ("search_code", {"query": "FastAPI"}), "coarse": ("portfolio", {"action": "search", "requirement": "FastAPI"})}),
    ("Which rules does the marketplace enforce on contact details?", {"best": ("get_policy", {}), "fine": ("get_policy_rules", {}), "coarse": ("marketplace_read", {"action": "policy"})}),
    ("Search for Next.js storefront jobs", {"best": ("search_jobs", {"query": "Next.js storefront"}), "fine": ("search_jobs", {"query": "Next.js storefront"}), "coarse": ("marketplace_read", {"action": "search_jobs"})}),
]

FINE = {n: d for n, d in [
    ("search_jobs", "Search open job posts by keyword query"), ("get_job_description", "Full description text of a job post"),
    ("get_job_budget", "Budget min and max of a job"), ("get_job_skills", "Required skills list of a job"), ("get_job_questions", "Screening questions of a job"),
    ("get_client_verification", "Whether a client is payment verified"), ("get_client_spend", "Total amount a client has spent"),
    ("get_client_rating", "Average rating of a client"), ("get_client_hires", "Number of hires by a client"), ("get_connects_balance", "Connects balance left"),
    ("get_price_median", "Median awarded price for a category"), ("get_policy_rules", "Marketplace policy rules"), ("list_conversations", "List client conversations"),
    ("get_hire_events", "Hire and reply events"), ("get_view_events", "Proposal viewed events"), ("preview_proposal", "Preview a proposal and its cost"),
    ("create_proposal_draft", "Create a proposal draft for a job with a bid amount"), ("submit_proposal", "Submit a proposal"),
    ("preview_message", "Preview a message reply"), ("send_message", "Send a message in a conversation"),
    ("search_case_studies", "Search case studies"), ("search_code", "Search code in repos"), ("search_reviews", "Search client reviews"),
    ("search_readmes", "Search repository READMEs"), ("get_case_study", "Get one case study"), ("get_readme", "Get one README item"),
    ("list_skills", "List portfolio skills"), ("free_slots", "Free calendar slots for interviews"), ("create_interview_hold", "Tentative calendar hold for a slot"),
    ("create_email_draft", "Draft an email"),
]}
COARSE = {"marketplace_read": "Read marketplace data. action: search_jobs | get_job | client_history | connects | pricing | policy | conversations | events",
          "marketplace_write": "Write to marketplace. action: draft | submit | message; dry_run previews",
          "portfolio": "Portfolio access. action: search | get | skills", "workspace": "Workspace. action: slots | hold | email"}


def extract_args(task: str) -> dict:
    a: dict = {}
    for pat, key in ((r"\bjob-\d+", "job_id"), (r"\bclient-\d+", "client_id"), (r"\bprop-\w+", "proposal_id"), (r"\bconv-\w+", "conversation_id"),
                     (r"\b(?:ai_ml|fullstack|data_analyst)-[\w-]+", "id"), (r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}", "slot"), (r"[\w.]+@[\w.]+\.\w+", "to")):
        m = re.search(pat, task)
        if m:
            a[key] = m.group(0)
    m = re.search(r"(\d{3,5}) dollars|bidding (\d{3,5})|at (\d{3,5})", task)
    if m:
        a["bid_amount"] = int(next(g for g in m.groups() if g))
    if re.search(r"preview|before sending", task, re.I):
        a["dry_run"] = True
    m = re.search(r"(\d+) minute", task)
    if m:
        a["duration_minutes"] = int(m.group(1))
    m = re.search(r"(?:category|for|about|uses|used|mentions|of a|worked with|evidence for|evidence of a|for)\s+([A-Z][\w .]+?|[a-z][\w .]+?)(?: projects| usually|$|\?)", task)
    if m:
        a["_text"] = m.group(1).strip()
    return a


def select(tools: dict[str, str], task: str) -> str:
    from rag.index.bm25 import BM25Index
    names = list(tools)
    idx = BM25Index([n.replace("_", " ") + " " + d for n, d in tools.items()])
    sc = idx.scores(task)
    return names[max(range(len(names)), key=lambda i: sc[i])]


def arg_acc(gold: dict, pred: dict) -> float:
    keys = [k for k in gold if k not in ("action",)]
    if not keys:
        return 1.0
    ok = 0
    for k in keys:
        if k in ("query", "requirement", "category"):
            ok += bool(pred.get("_text")) and pred["_text"].lower() in gold[k].lower() or gold[k].lower() in (pred.get("_text") or "").lower()
        else:
            ok += pred.get(k) == gold[k]
    return ok / len(keys)


async def best_tools() -> dict[str, str]:
    from agent.mcp_client import list_tools
    out = {}
    for s in ("portfolio", "marketplace", "workspace"):
        for t in await list_tools(s):
            out[t["name"]] = t.get("description", "")
    return out


def main() -> None:
    best = asyncio.run(best_tools())
    sets = {"fine": FINE, "coarse": COARSE, "best": best}
    res = {}
    for name, tools in sets.items():
        schema_tokens = len(json.dumps(tools)) // 4
        sel, args = [], []
        for task, gold in TASKS:
            g_tool, g_args = gold[name]
            p = select(tools, task)
            sel.append(float(p == g_tool))
            pa = extract_args(task)
            if name == "coarse":
                acts = re.search(r"action: ([\w |]+)", tools[p]).group(1).split(" | ") if p in tools else []
                words = set(re.findall(r"\w+", task.lower()))
                pa["action"] = max(acts, key=lambda a: len(set(a.split("_")) & words)) if acts else None
                ok_action = float(pa["action"] == g_args.get("action"))
                args.append(0.0 if p != g_tool else 0.5 * ok_action + 0.5 * arg_acc(g_args, pa))
            else:
                args.append(arg_acc(g_args, pa) if p == g_tool else 0.0)
        res[name] = {"n_tools": len(tools), "tool_selection_accuracy": mean(sel), "argument_accuracy": mean(args),
                     "schema_tokens_per_task": schema_tokens, "tokens_per_task": schema_tokens + 20}
        print(name, res[name])
    write("tool_granularity", {"n_tasks": len(TASKS), "selector": "offline BM25 over tool names+descriptions (proxy; set LLM_API_KEY for LLM selection)",
                               "results": res, "note": "coarse: argument accuracy = 0.5 x correct action + 0.5 x other arguments"})


if __name__ == "__main__":
    main()
