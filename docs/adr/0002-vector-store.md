# ADR 0002: in-process numpy vector index with an on-disk embedding cache
**Decision:** cosine search over normalised `bge-small-en-v1.5` embeddings in numpy, embeddings cached in
`data/processed/emb_cache` (a Docker volume in compose). **Why:** < 1k chunks per tenant, so brute force is ~1 ms;
a separate vector DB would add an always-on service to a free-tier deploy for no measured gain.
**Revisit when** a tenant corpus exceeds ~50k chunks.
