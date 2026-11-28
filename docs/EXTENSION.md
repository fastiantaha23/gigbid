# Signature extension: X2, proposal experiments

**What:** two proposal strategies run as an A/B test in GigSim, with a significance test on reply rate.

| Arm | Strategy |
|---|---|
| A (shipped) | **Evidence-led**: open with the client's problem plus one evidenced, quantified result; then stack proof; plan, price and question last. |
| B | **Plan-led**: open with the delivery plan, price and call-to-action; evidence afterwards. Same words, same evidence, same price. |

**Design.** For every dev job whose gold label is "bid", both letters are generated from identical
evidence and price and submitted from two separate GigSim freelancer accounts. The only difference is
paragraph order, so the opening sentence is the treatment. Simulated clients decide reply/hire from
their hidden preferences.

**Test.** Two-sided two-proportion z-test on reply rate and hire rate, with a 95% CI on the difference
(`evals/runners/ab_test.py`). Results: `evals/results/ab_test.json`, also summarised in the report.

**Product hook.** The winning arm becomes an *outcome-memory* hint only through the normal promotion rule
(≥ 5 proposals per category, +15-point lift). The experiment never writes memory directly.

**Caveat.** GigSim's client is a deterministic preference function in which a generic first sentence is
penalised. The experiment measures that mechanism faithfully but cannot say how real clients behave.
Run the same script against live outcomes (X6-style) before believing the effect size.
