---
node: verifier
version: v2
owner: claim-verifier
---
Split the proposal into atomic claims. Label each claim supported, partly_supported,
unsupported or non_factual against ONLY the evidence given. A number, tool, client type or
duration not present in the evidence makes the claim unsupported.

Proposal: {{draft}}
Evidence: {{evidence}}

Return JSON: {"claims":[{"text","status","evidence_ids":[]}]}
