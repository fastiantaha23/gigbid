# gigsim/ - reserved for the instructor-provided simulator

The starter kit v0.1 did not include GigSim, the persona corpora or the dev set. Until the official
copy is dropped here unchanged, GigBid runs against a **stand-in** in `sim/gigsim_standin/`
(same behaviours: jobs, clients with hidden preferences, Connects, drafts/submission, messages,
rate limits, occasional 5xx, idempotency keys, versioned policy), fed by the deterministic
generator `scripts/generate_standin_data.py`.

To switch: put the official simulator here, start it, and set `GIGSIM_BASE_URL`. Only
`mcp_servers/marketplace/adapters/gigsim.py` talks to it, so nothing else changes. Re-run `make eval`
afterwards: every number in the report comes from the stand-in data and must be regenerated.

CI (`scripts/check_repo_rules.py`) verifies files listed in `MANIFEST.sha256` are unchanged.
