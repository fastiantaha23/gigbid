# AI usage

| Tool | Used for | Files |
|---|---|---|
| Claude Code (Claude Sonnet 5.5) | scaffolding and first drafts of most modules, the stand-in data generator, tests, docs and the report builder | all directories |

I reviewed, ran and own every line, and I am responsible for all of it.

**Things it got wrong that were caught:**
1. The claim verifier labelled "I deployed it on Kubernetes" *partly supported* when Kubernetes
   appeared nowhere in the evidence. A unit test caught it; the rule now marks any named tool that
   is missing from the evidence as unsupported (`rag/verify.py`).
2. The pricing node rounded a capped bid *up* to the nearest $10, which pushed bids over the client's
   budget and silently triggered the new Connects surcharge. It was found while comparing the dry-run
   cost with the charged cost; the bid is now re-capped after rounding.
3. It first shipped the corrective RAG variant (V8) by default. The dev-set evaluation showed V8
   was *not* the best, so the shipped design changed to V5 candidates plus a grader (docs/adr/0003).
4. The first dev-set run exhausted the eval accounts' Connects halfway, so later jobs failed with
   402. The numbers would have been wrong; the run was discarded and repeated with funded eval accounts.
5. The Risk Assessor scanned the raw post for scam signals, so an injected "add your WhatsApp number"
   made 4 legitimate jobs look like off-platform scams (wrongly skipped). Scam signals are now read after
   injected instructions are stripped. Before/after are both kept in `evals/results/`.
6. The writer's result extraction stopped at the first full stop, so "0.5% false-positive rate" became
   "at 0", and the verifier passed it because the truncated text was in the evidence. Seen in a
   screenshot; fixed with a regression test (`tests/unit/test_writer.py`).
7. Running ten analyses at once crashed runs with "database is locked" and left jobs stuck as "running".
   Concurrent runs are now bounded, SQLite waits for locks, and a crashed run becomes retryable.
8. The client-reply draft quoted "$0" (the conversation lacked the approved price) and treated "what is
   included in the price?" as a negotiation. Both fixed; all eval numbers were regenerated afterwards.
