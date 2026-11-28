"""Portfolio MCP server through an in-memory MCP client."""
import asyncio

from mcp.shared.memory import create_connected_server_and_client_session

from mcp_servers.portfolio.server import mcp


async def _s(fn):
    async with create_connected_server_and_client_session(mcp) as s:
        return await fn(s)


def test_tools_resources_prompts_listed():
    async def go(s):
        return ((await s.list_tools()).tools, (await s.list_resource_templates()).resourceTemplates, (await s.list_prompts()).prompts)
    tools, templates, prompts = asyncio.run(_s(go))
    assert {t.name for t in tools} == {"search_evidence", "get_case_study", "list_skills"}
    assert all(t.annotations.readOnlyHint for t in tools)
    assert {t.uriTemplate for t in templates} >= {"portfolio://case/{id}", "portfolio://proposal/{id}"}
    assert "answer_screening_question" in {p.name for p in prompts}


def test_search_evidence_returns_typed_items():
    async def go(s):
        return await s.call_tool("search_evidence", {"requirement": "Celery background jobs", "k": 3, "persona": "fullstack"})
    r = asyncio.run(_s(go))
    items = r.structuredContent["items"]
    assert items and {"id", "type", "source", "date", "outcome"} <= set(items[0])


def test_case_study_and_resource():
    async def go(s):
        a = await s.call_tool("get_case_study", {"id": "ai_ml-case-churn-lab"})
        b = await s.read_resource("portfolio://case/ai_ml-case-churn-lab")
        return a, b
    a, b = asyncio.run(_s(go))
    assert a.structuredContent["title"].startswith("Telecom churn")
    assert "Result:" in b.contents[0].text


def test_unknown_item_is_an_error():
    async def go(s):
        return await s.call_tool("get_case_study", {"id": "ai_ml-case-does-not-exist"})
    assert asyncio.run(_s(go)).isError
