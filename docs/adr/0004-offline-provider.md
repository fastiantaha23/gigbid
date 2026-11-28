# ADR 0004: deterministic offline provider as the zero-cost floor of the open profile
**Decision:** every node has a rule-based implementation used when no LLM key is configured, or when the
routed model and the fallback model both fail. **Why:** the deployed link must work on the open profile with
no paid API and no GPU, and CI must be deterministic. **Consequence:** results in `evals/results/` measure the
system with rule-based nodes plus real open embedding/reranker models. LLM-dependent comparisons (R&D A with a real
selector, R&D C ReAct/supervisor) are marked not run instead of being estimated.
