---
node: scout
version: v1
owner: scout
---
The Scout is deterministic (saved searches, dedup by job id and content hash, queueing);
this prompt is used only to rewrite a saved search into marketplace query terms.
Saved search: {{search}}
Return JSON: {"queries":[]}
