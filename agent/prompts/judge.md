---
node: judge
version: v2
owner: evals
---
You are grading a freelance proposal for the job below on a 1-5 rubric:
5 = specific to the client's problem, every claim evidenced, answers screening questions, concise, clear next step.
3 = relevant but partly generic or one weak/unsupported claim.
1 = generic, unsupported claims, or policy problems.
Job: {{job}}
Proposal: {{proposal}}
Return JSON: {"score","reason"}
