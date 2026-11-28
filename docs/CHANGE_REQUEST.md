# Change request: 2 Nov 2026 platform policy update

**What changed.** The marketplace introduced a Connects surcharge: a bid *above the client's stated
budget* costs 4 extra Connects (GigSim policy version `2026-11-02`, exposed at `GET /policy`).

**What we edited.** Configuration only:

```diff
 bidding:
+  policy_updates:
+    - id: "2026-11-02-over-budget-surcharge"
+      enabled: true
+      surcharge_connects_if_over_budget: 4
+      allow_boost: false
```

No node, prompt or graph code changed: `agent/nodes/pricing.py` already reads
`bidding.policy_updates` and the live `get_policy` tool (it applies whichever is stricter), the
dry-run preview in the Marketplace MCP server reads the same config, and the price rationale shown
in the UI names the policy id. 5 config lines, 0 code lines.

**Effect.** With `respect_budget_ceiling: true` (default) GigBid simply never bids over budget, so the
surcharge never applies; if the user turns the ceiling off, the quote and the approval screen show the
extra 4 Connects and the expected-value-per-Connect rule may downgrade the job to "watch".
Test: `tests/unit/test_decide_pricing.py::test_policy_surcharge_from_config_when_over_budget`.

**What it says about the design.** Rules and costs were config from day one, so a policy change is
a reviewed config diff, not a code change.
