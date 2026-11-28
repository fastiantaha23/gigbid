# ADR 0003: ship V10 = V5 multi-vector candidates + corrective grading
**Evidence:** `evals/results/rag_variants.json`, `rag_variants_perturbed.json`, `ablation.json`.
V9 (skill graph) had the best Recall@5 on clean posts but lost the most when clients paraphrase tool names.
V5 (multi-vector) was near-best and robust to paraphrase. Neither can say "no evidence", so the Fit Matcher would
overrate jobs needing skills the persona lacks. Adding the V8 grader costs a little recall and gives correct
refusals on foreign-skill jobs. **Decision:** `rag.shipped_variant: v10_graded`, `rag.base_variants: [v5_multivector]`.
**Rejected:** V8 alone (lower recall, slowest); V3 rerank (slower, no gain over hybrid on this corpus).
