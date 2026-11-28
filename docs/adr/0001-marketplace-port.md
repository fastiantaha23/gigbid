# ADR 0001: one marketplace port behind the Marketplace MCP server
**Decision:** agents never hold a marketplace client. The Marketplace MCP server owns a `MarketplacePort`
(`agent/marketplace_port.py`) with GigSim and Upwork-live adapters selected by `marketplace.mode`.
**Why:** the graph cannot tell which marketplace it uses (R1). Idempotency, dry-run, rate limiting and the
audit log live in one place. **Cost:** one extra hop (an MCP call) per marketplace read, about 5 ms in memory.
