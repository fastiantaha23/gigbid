# GigBid Portfolio MCP server

A read-only MCP server that lets any MCP host (Claude Desktop, Cursor, your own agent) answer
"can I prove this?" from a freelancer's portfolio: CV, case studies, repo READMEs and code, client
reviews and past proposals with outcomes.

**Tools:** `search_evidence(requirement, k, filters)` (graded hybrid retrieval that returns nothing
rather than weak evidence), `get_case_study(id)`, `list_skills()`.
**Resources:** `portfolio://case/{id}`, `portfolio://proposal/{id}`, `portfolio://skills`.
**Prompts:** *Answer a screening question from my portfolio*, *Prove one requirement*, *Write an evidence-backed opening*.

## Install

uvx (from the repo; stdio):
```powershell
uvx --from git+https://github.com/<you>/gigbid gigbid-portfolio-mcp
```

Docker (Streamable HTTP on :9101):
```powershell
docker build -f infra/docker/python.Dockerfile -t gigbid-portfolio-mcp .
```
```powershell
docker run -p 9101:9101 gigbid-portfolio-mcp python -m mcp_servers.portfolio.server --http 9101
```

Claude Desktop (`claude_desktop_config.json`):
```json
{ "mcpServers": { "gigbid-portfolio": { "command": "uvx",
  "args": ["--from", "git+https://github.com/<you>/gigbid", "gigbid-portfolio-mcp"],
  "env": { "PORTFOLIO_PERSONA": "ai_ml" } } } }
```

## Your own portfolio
Add items in the GigBid UI (Settings → upload) or append JSON lines to
`data/processed/uploads/<persona>.jsonl` (`id, type, title, text, skills, project, client_industry, date`).
Indexes rebuild incrementally; embeddings are cached on disk.

Inspect it: `npx @modelcontextprotocol/inspector python -m mcp_servers.portfolio.server`.
Tests: `pytest mcp_servers/portfolio/tests` (in-memory MCP client).
