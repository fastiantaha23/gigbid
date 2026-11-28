# The retrieval that looked best was reading the answer key

*A technical write-up from building GigBid, a multi-agent freelancer copilot. Every number here comes
from `evals/results/` in the repository and can be regenerated with `make eval`.*

I spent a week building a system that reads freelance job posts, decides whether they are worth bidding
on, and drafts proposals in which every claim has to point at real portfolio evidence. The part I expected
to be routine was retrieval: take the job post, find the portfolio items that prove the freelancer can do
it. There is a well-worn menu of techniques, including hybrid search, rerankers, query decomposition, HyDE,
GraphRAG and corrective loops, and the assignment asked me to try several and pick one *by measurement*.

The surprising result was not which technique won. It was that my first measurement picked the wrong
winner for a reason that had nothing to do with retrieval quality, and the honest choice ended up
*lowering* my headline metric on purpose.

## The setup

The evaluation set has 210 synthetic jobs across three freelancer personas (an ML engineer, a full-stack
developer, a data analyst). Each job was generated from one or two of the persona's real projects, so every
job has a gold set of evidence items: the project's case study, its README, a code file and, when it
exists, a client review. Some jobs are deliberately things the persona *cannot* do (skills they have never
used), some are scams, and some carry planted prompt-injection text.

The metric is Evidence Recall@5: of the gold items, how many appear in the top five results. I compared
eleven retrieval designs, from a naive dense baseline (V0) to a skill graph (V9) and the pipeline I
eventually shipped (V10).

## Round one: the graph wins, decomposition loses

On clean job posts the leaderboard looked like this:

| Variant | Recall@5 |
|---|---|
| V0 naive dense (fixed chunks, whole post as query) | 0.783 |
| V1 requirement decomposition | 0.430 |
| V2 hybrid BM25 + dense with RRF | 0.875 |
| V5 multi-vector (case study, README and code indexed separately, returned as a project) | 0.930 |
| V6 contextual retrieval | 0.892 |
| V9 skill graph | **0.943** |

Two things stood out.

First, **requirement decomposition was a disaster.** I had written my hypothesis down before running
anything: "decomposition plus hybrid search will raise Recall@5 by fifteen points on jobs with many
requirements." Instead, retrieving once per extracted requirement and merging the lists cut recall almost
in half. The failure is mechanical once you look at the ranked lists. A requirement like "Python" or "SQL"
matches nearly every project a data analyst has done. Each per-requirement list is dominated by whichever
projects mention that skill most, and when you fuse eight such lists the single project the client is
actually describing gets outvoted by the projects that share its most generic skills. The whole post, read
as one query, carries the signal that ties the skills together. Splitting it threw that signal away.

Second, **the skill graph topped the table.** It maps each skill to the projects that used it and scores
projects by how many of the job's listed skills they cover. On paper that is exactly what a freelancer
wants: "show me the projects that used Pinecone, LangChain and FastAPI". At 0.943 it beat everything,
including the reranked and corrective variants that cost a hundred times more compute.

I almost shipped it.

## Round two: what if the client cannot spell?

What bothered me was how the jobs were made. Because the dev set is synthetic, each job's required skills
were sampled from the source project's own skill list, spelled exactly as the portfolio spells them. A
client writing "scikit-learn" for a project tagged "scikit-learn" is the best case for an exact-match graph,
and real clients do not write like that. They write "sklearn", "Postgres DB", "NextJS", "PowerBI",
"retrieval-augmented generation".

So I added a robustness run. The same 210 jobs, but with a table of ordinary paraphrases applied to the
skill names in the post. Nothing else changed: same projects, same gold evidence. The results:

| Variant | Clean | Paraphrased | Change |
|---|---|---|---|
| V0 naive | 0.783 | 0.776 | −0.007 |
| V2 hybrid | 0.875 | 0.877 | +0.002 |
| V5 multi-vector | 0.930 | 0.930 | 0.000 |
| V6 contextual | 0.892 | 0.894 | +0.002 |
| V9 skill graph | 0.943 | **0.845** | **−0.098** |

The skill graph lost ten points and fell below plain hybrid search. Everything with a dense embedding in it
barely moved, because "sklearn" and "scikit-learn" sit close together in embedding space even when no string
matches. The graph's lead on clean posts was not evidence of better retrieval. It was evidence that the
test data shared vocabulary with the index. The graph was, in a sense, reading the answer key.

The multi-vector design (V5), which indexes a project's prose case study, its README and its code as
separate views and returns the whole project when any view matches strongly, was within 1.3 points of the
graph on clean data and did not move at all under paraphrase. On the single-run leaderboard it looked like
second place. Under a five-minute robustness check it was clearly the better system.

## Round three: shipping a lower number on purpose

The story should end with "ship V5", and almost did. But retrieval in GigBid has a second job besides
finding evidence: saying *no evidence*. The Fit Matcher maps every requirement to proof, and the decision node
skips jobs where the proof is missing. The writer may only make claims that cite retrieved items. If
retrieval always returns *something*, a data analyst asked for "Kubernetes operators and Rust" gets their
closest-looking dashboard project as "evidence", the fit score is inflated, and the proposal is one
sentence away from claiming experience the person does not have.

V5 never refuses. A top-five list always has five items. So the shipped pipeline (V10) puts a grader on top
of V5's candidates: a cross-encoder relevance score, raised when the item names a requirement's tool
exactly, with a threshold below which the pipeline returns nothing at all. The ablation, on the 33 dev jobs
needing skills the persona lacks:

| Configuration | Recall@5 clean | Recall@5 paraphrased | Correct refusals |
|---|---|---|---|
| V5 alone | 0.930 | 0.930 | 0% |
| V5 + grader (shipped) | 0.909 | 0.861 | **100%** |

The grader costs two points of recall on clean posts and seven on paraphrased ones. The paraphrase cost is
real and is my main open problem: the exact-tool shortcut inside the grader stops firing when the client
spells the tool differently. In exchange, the system goes from never noticing it is out of its depth to
always noticing.

End to end, on the 210-job dev set, GigBid bid on none of the jobs it should have skipped, and its
proposals averaged zero unsupported claims after verification. On a 50-job comparison, a single-pass
baseline with the same graded retriever but without the separate risk and compliance roles bid on 4 scams
and sent 5 policy-violating proposals. The graded retriever kept *its* claims grounded too, so the
grounding came from retrieval refusing honestly, not from the extra agents.

## What I take from it

**A leaderboard is a claim about your test data before it is a claim about your system.** The synthetic set
was built from the same projects as the index, and one design exploited that. The fix was not a better
model. It was a cheap perturbation that asked whether the ranking survives realistic noise. If a variant's
advantage disappears under a paraphrase table, the advantage was never there.

**Recall is not the objective; it is a proxy for one.** The product objective is "only claim what you can
prove, and notice when you cannot." A retriever that always returns five things optimises the proxy and
quietly fails the objective. Shipping a variant with a lower Recall@5 was the measured choice, not a
compromise, once refusal was measured too.

**Write the hypothesis down first.** My decomposition hypothesis was confidently wrong. Because it was
written before the run, I could not quietly reinterpret it afterwards. The negative result told me more
about the corpus than any of the positive ones.

**Caveats.** All of this is on a synthetic corpus and a rule-based simulated client, with deterministic
rule-based agents (no LLM key was available) and real open embedding and cross-encoder models on a laptop
CPU. The direction of the findings (exact-match structures overfit shared vocabulary; refusal must be
measured alongside recall) should transfer. The magnitudes will not, and they need to be re-measured on
real portfolios and live outcomes before anyone quotes them.
