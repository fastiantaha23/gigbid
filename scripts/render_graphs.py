"""Render both LangGraph graphs from code (Mermaid source + PNG drawn locally with matplotlib)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from agent.graphs.bid_graph import build_bid_graph  # noqa: E402
from agent.graphs.conversation_graph import build_conversation_graph  # noqa: E402

for name, g in (("bid_graph", build_bid_graph()), ("conversation_graph", build_conversation_graph())):
    gg = g.get_graph()
    (ROOT / "docs" / "images" / f"{name}.mmd").write_text(gg.draw_mermaid(), encoding="utf-8")
    try:
        (ROOT / "docs" / "images" / f"{name}.png").write_bytes(gg.draw_png())
    except Exception:
        pass
    print(name, len(gg.nodes), "nodes", len(gg.edges), "edges")
