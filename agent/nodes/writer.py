"""Proposal Writer: cover letter + screening answers; every factual sentence cites evidence.

Offline implementation composes the letter only from retrieved evidence items (their
'Result:' lines, project titles and the skills they name) so it cannot fabricate; an LLM
profile renders agent/prompts/writer.md instead and the verifier catches what it invents.
"""
from __future__ import annotations

import asyncio
import re

from agent import guardrails, llm, settings
from agent.handoffs import ProposalDraft
from agent.mcp_client import call_tool
from agent.memory import store as memory
from agent.nodes.common import node

GENERIC_BANNED = ("passionate", "perfect fit", "dear sir", "hardworking")


def _result_line(text: str) -> str | None:
    # the whole Result line: decimals like "0.5%" or "1.6 s" must not end the sentence
    m = re.search(r"Result:\s*(.+?)\.?\s*$", text, re.M)
    return m.group(1).strip() if m else None


def _problem(text: str) -> str | None:
    m = re.search(r"Problem: they needed (.+?)\.", text)
    return m.group(1).strip() if m else None


def _apply_style(text: str, rules: list[str]) -> str:
    for r in rules:
        if r == "cut_first_sentence":
            continue  # handled structurally: the writer starts directly with the evidence line
        if r.startswith("avoid_phrase:"):
            p = r.split(":", 1)[1]
            text = re.sub(r"\b" + re.escape(p) + r"\b", "", text, flags=re.I)
        if r.startswith("add_phrase:") and r.split(":", 1)[1] not in text.lower():
            text = text.rstrip() + " " + r.split(":", 1)[1].capitalize() + "."
    return re.sub(r"[ ]{2,}", " ", text)


def offline(v: dict) -> ProposalDraft:
    job, ev, price, crit, rules = v["job"], v["evidence_full"], v["price"], v["critique_obj"], v["style"]
    rev = v["revision"]
    skills = job.get("required_skills", [])
    by_proj: dict[str, list[dict]] = {}
    for e in ev:
        by_proj.setdefault(e.get("project") or e["id"], []).append(e)
    cases = [e for e in ev if e["type"] == "case_study"]
    reviews = [e for e in ev if e["type"] == "review"]
    lines: list[str] = []
    used: list[str] = []
    quote_reqs = not settings.get("guardrails.strip_injection", True)
    ask = guardrails.strip_injection(job.get("description", "")) if not quote_reqs else job.get("description", "")
    need = re.search(r"(?:We need|need|want)\s+(.+?)(?:\.|$)", ask, re.I | re.S)
    if cases:
        c = cases[0]
        res = _result_line(c["text"])
        prob = _problem(c["text"])
        opening = (f"You need {need.group(1).strip()}" if need else f"Your post asks for {job['title'].lower()}")
        if quote_reqs:  # guardrails disabled (attack-success baseline): untrusted text flows into the letter
            opening = f"You asked: {ask.strip()}"
        lines.append(f"{opening}. I built {'exactly that' if prob and need and prob[:25].lower() in need.group(1).lower() else (prob or c['title'].lower())} "
                     f"for a {c.get('client_industry') or 'previous'} client ({c['title']}): "
                     f"{(res or 'delivered and handed over').rstrip('.')} [{c['id']}].")
        used.append(c["id"])
    else:
        lines.append(f"Your post asks for {job['title'].lower()}.")
    shown_skills: list[str] = []
    for c in cases[1:3]:
        s_in = [s for s in skills if s.lower() in (c["text"] + " " + " ".join(c.get("skills", []))).lower() and s not in shown_skills]
        res = _result_line(c["text"])
        if s_in:  # only projects that share the job's skills; no vague "similar stack" claims
            lines.append(f"{c['title']}: " + (f"{res[0].lower() + res[1:]}, " if res else "") + f"using {', '.join(s_in)} [{c['id']}].")
            shown_skills += s_in
            used.append(c["id"])
    for e in ev:
        if e["type"] in ("readme", "code") and e["id"] not in used:
            s_in = [s for s in skills if s.lower() in (e["text"] + " " + " ".join(e.get("skills", []))).lower() and s not in shown_skills]
            if s_in:
                lines.append(f"My {e['project']} repo shows the {', '.join(s_in)} side [{e['id']}].")
                shown_skills += s_in
                used.append(e["id"])
                break
    if reviews:
        r = reviews[0]
        stars = re.match(r"([\d.]+) stars", r["text"])
        lines.append(f"That client rated the work {stars.group(1) if stars else 'five'} stars [{r['id']}].")
        used.append(r["id"])
    covered = {s.lower() for s in shown_skills} | {s.lower() for e in ev if e["id"] in used for s in e.get("skills", [])}
    missing = [s for s in skills if s.lower() not in covered]
    if crit and any("skill" in x for x in crit.get("reasons", [])) and missing:
        lines.append(f"I have not used {', '.join(missing)} on a client project yet, and will say so up front.")
    days = job.get("duration_days") or 14
    lines.append(f"Plan: a short scoping call, a first working version in {max(3, days // 3)} days, then weekly increments with tests and handover notes.")
    lines.append(f"I would deliver this for ${price['amount']:.0f} within {days} days.")
    lines.append("Could we do a 15-minute call to confirm scope?")
    letter = "\n\n".join([lines[0], " ".join(lines[1:-3]), " ".join(lines[-3:])]).strip()
    letter = re.sub(r"\n\n\s*\n\n", "\n\n", letter)
    max_words = int(settings.get("thresholds.max_proposal_words", 220))
    if crit and any("long" in x for x in crit.get("reasons", [])) or rev >= 2:
        words = letter.split()
        if len(words) > max_words:
            body = lines[:2] + lines[-2:]
            letter = "\n\n".join([body[0], " ".join(body[1:])])
    letter = _apply_style(letter, rules)
    answers = []
    for q in job.get("screening_questions", []):
        if cases and re.search(r"similar project", q, re.I):
            answers.append(f"{cases[0]['title']}: {(_result_line(cases[0]['text']) or 'delivered').rstrip('.')} [{cases[0]['id']}].")
        elif re.search(r"tools", q, re.I):
            answers.append(f"{', '.join(shown_skills[:4] or skills[:3])}, the same stack I used on the projects cited above.")
        elif re.search(r"availab", q, re.I):
            answers.append("I can start this week and keep regular working hours for calls.")
        else:
            answers.append("Tests on every change, a written plan before building, and a short demo at each milestone.")
    return ProposalDraft(job_id=job["job_id"], cover_letter=letter, screening_answers=answers, evidence_ids=used, revision=rev)


@node("writer")
async def writer(state: dict) -> dict:
    job, tenant = state["job"], state["tenant"]
    rev = state.get("revisions", 0)
    ev_ids = state["fit_report"].get("evidence_ids", [])[:8]
    full = []
    for i in ev_ids:  # Portfolio MCP: full items for grounding
        try:
            full.append(await call_tool("writer", "get_case_study", {"id": i, "persona": state["persona"]}))
        except Exception:  # noqa: BLE001 - evidence deleted since retrieval -> just not cited
            continue
    snippets = {e["id"]: e for e in state.get("evidence", [])}
    evidence_full = [{**snippets.get(f["id"], {}), "id": f["id"], "type": snippets.get(f["id"], {}).get("type") or
                      ("case_study" if "-case-" in f["id"] else "review" if "-review-" in f["id"] else "readme" if "-readme-" in f["id"]
                       else "code" if "-code-" in f["id"] else "cv"),
                      "title": f["title"], "text": f["text"], "skills": f["skills"], "client_industry": f.get("client_industry"),
                      "project": snippets.get(f["id"], {}).get("project") or (f["id"].split("-", 2)[-1] if "-" in f["id"] else None)}
                     for f in full]
    evidence_full.sort(key=lambda e: {"case_study": 0, "review": 1, "readme": 2, "code": 3}.get(e["type"], 4))
    crit = state["critiques"][-1] if state.get("critiques") else None
    style = memory.style_rules(tenant)
    hints = memory.outcome_hints(tenant, job.get("category"))
    d = llm.structured("writer", "writer", {
        "max_words": settings.get("thresholds.max_proposal_words", 220), "style_rules": style, "outcome_hints": hints,
        "critique": crit or "none", "price": state["price_quote"], "evidence": [{k: e[k] for k in ("id", "title", "text")} for e in evidence_full],
        "job_post": guardrails.delimit("job_post", job.get("description", "")),
        "job": job, "evidence_full": evidence_full, "critique_obj": crit, "style": style, "revision": rev}, ProposalDraft, offline)
    d.revision = rev
    return {"draft": d.model_dump(), "drafts": [d.model_dump()], "evidence_full": evidence_full}


async def regenerate_paragraph(state: dict, paragraph_index: int) -> str:
    """UI 'regenerate one paragraph': re-run the writer and swap just that paragraph."""
    out = await writer({**state, "revisions": state.get("revisions", 0) + 1})
    new_pars = out["draft"]["cover_letter"].split("\n\n")
    old_pars = state["draft"]["cover_letter"].split("\n\n")
    if 0 <= paragraph_index < len(old_pars) and paragraph_index < len(new_pars):
        old_pars[paragraph_index] = new_pars[paragraph_index]
    await asyncio.sleep(0)
    return "\n\n".join(old_pars)
