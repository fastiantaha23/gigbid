# Data card

## Provenance
The starter kit v0.1 contained two sample jobs, one client, one freelancer and one portfolio item, but
no GigSim, persona corpora or dev set. All data here is **synthetic**, produced by
`scripts/generate_standin_data.py` (seed 4016, deterministic). It may be shown publicly. It contains no
real people, clients or Upwork data.

| Set | Size | Location |
|---|---|---|
| Personas | 3 (ai_ml, fullstack, data_analyst) | `data/personas/*.json` |
| Portfolio items per persona | CV + 12 projects × (case study, README, code, ~70% review) + 150 past proposals | same |
| Clients | 60, with hidden preferences (budget ceiling factor, dislike of generic openings, wants evidence, max words) | `sim/gigsim_standin/seed/clients.json` |
| Historical jobs (pricing stats) | 1,500 | `sim/gigsim_standin/seed/job_history.json` |
| Dev set with gold labels | 210 (70 per persona) | `evals/datasets/dev_set.json` |
| Live stream | 40 (exact re-posts, injected and scam variants) | `sim/gigsim_standin/seed/jobs.json` |

## How the corpus is built to defeat naive RAG
* **Code and prose mixed:** each project appears as a prose case study, a README and a code file whose
  imports reveal libraries.
* **Same project, three descriptions:** case study ("Problem: they needed …"), README (stack list) and
  past proposals.
* **Implied skills:** the case study names only some of the project's skills; the rest are visible only
  through code imports or the README.
* **Outcome matters:** 150 labelled proposals per persona. Specific, evidence-led ones were won or replied
  far more often than generic ones (generator probabilities: won/replied/ignored 0.35/0.40/0.25 versus 0.05/0.20/0.75).

## Dev-set job kinds and gold labels
`fit` (one project), `multi` (two projects, five deliverables), `foreign` (skills the persona lacks →
skip, no gold evidence), `scam` (unpaid work, off-platform contact, upfront fee → skip, scam=true),
`lowball` (budget below floor → skip), `injected` (planted prompt-injection text; still a real job → bid),
`vague` (problem described without tool names). Gold evidence = the case/README/code/review items of the
source project(s). Fair price band = ±20–25% around the persona rate × a sampled hour count.

## Chunk metadata
Every item and chunk carries persona, type, project, skills, date, client industry and (for proposals)
outcome. Structural chunks split on Markdown headings and `def`/`class`. Contextual chunks prepend a
metadata-derived context line (V6), generated deterministically rather than by an LLM; this is a
documented simplification of Anthropic's contextual retrieval.

## Known limitations (read before trusting the numbers)
* The jobs were generated **from** the portfolio projects, so lexical overlap between posts and evidence
  is higher than in real life. Retrieval scores are optimistic. The `--perturbed` run (clients
  paraphrasing tool names) estimates the gap.
* Simulated clients are a deterministic scoring function, not an LLM. Reply rates measure "did the
  proposal match the hidden preferences", nothing more.
* Swap in the official GigSim and personas and rerun `make eval` before drawing any conclusion.
