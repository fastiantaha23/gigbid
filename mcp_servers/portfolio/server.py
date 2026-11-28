"""GigBid Portfolio MCP server (A1) - read-only, usable from Claude Desktop / Cursor.

Tools     : search_evidence(requirement, k, filters), get_case_study(id), list_skills()
Resources : portfolio://case/{id}, portfolio://proposal/{id}, portfolio://skills
Prompts   : answer_screening_question, prove_requirement, tailor_opening

Run (stdio): python -m mcp_servers.portfolio.server
Run (HTTP) : python -m mcp_servers.portfolio.server --http 9101
"""
from __future__ import annotations

import sys

import anyio
from typing import Annotated

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations
from pydantic import Field

from mcp_servers.portfolio import prompts as P
from mcp_servers.portfolio import resources as R
from mcp_servers.portfolio import tools as T

mcp = FastMCP("gigbid-portfolio", instructions="Read-only access to a freelancer's verified portfolio evidence. "
              "Cite evidence ids; never claim experience that search_evidence does not return.")
RO = ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False)
Persona = Annotated[str | None, Field(default=None, pattern=r"^[a-z_]+$", description="persona id; defaults to the server's persona")]


@mcp.tool(annotations=RO, description="Find portfolio evidence (case studies, READMEs, code, reviews, CV) that proves one requirement. "
          "Returns items with type, source, date and outcome, best first.")
async def search_evidence(requirement: Annotated[str, Field(min_length=2, max_length=500)],
                          k: Annotated[int, Field(ge=1, le=20)] = 5,
                          filters: T.EvidenceFilters | None = None, persona: Persona = None) -> T.EvidenceList:
    # CPU-bound retrieval runs in a worker thread so the event loop (SSE, other runs) stays responsive
    return await anyio.to_thread.run_sync(T.search, requirement, k, filters, persona)


@mcp.tool(annotations=RO, description="Get one portfolio item in full by id, plus ids of related items from the same project.")
def get_case_study(id: Annotated[str, Field(min_length=3, max_length=120)], persona: Persona = None) -> T.CaseStudy:  # noqa: A002
    return T.case_study(id, persona)


@mcp.tool(annotations=RO, description="List every skill evidenced anywhere in the portfolio.")
def list_skills(persona: Persona = None) -> T.SkillList:
    return T.skills(persona)


@mcp.resource("portfolio://case/{id}", mime_type="text/markdown", description="A case study / README / review in full")
def case_resource(id: str) -> str:  # noqa: A002
    return R.case(id)


@mcp.resource("portfolio://proposal/{id}", mime_type="text/markdown", description="A past proposal with its outcome")
def proposal_resource(id: str) -> str:  # noqa: A002
    return R.proposal(id)


@mcp.resource("portfolio://skills", mime_type="application/json", description="Skills of the default persona")
def skills_resource() -> str:
    return T.skills(None).model_dump_json()


@mcp.prompt(description="Answer a client's screening question using only my portfolio evidence")
def answer_screening_question(question: str) -> str:
    return P.answer_screening_question(question)


@mcp.prompt(description="Find the strongest proof I have for one job requirement")
def prove_requirement(requirement: str) -> str:
    return P.prove_requirement(requirement)


@mcp.prompt(description="Write a specific, evidence-backed opening line for a job post")
def tailor_opening(job_post: str) -> str:
    return P.tailor_opening(job_post)


def main() -> None:
    if "--http" in sys.argv:
        import uvicorn
        uvicorn.run(mcp.streamable_http_app(), host="0.0.0.0", port=int(sys.argv[sys.argv.index("--http") + 1]))
    else:
        mcp.run()


if __name__ == "__main__":
    main()
