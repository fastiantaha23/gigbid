"""Print the FastAPI OpenAPI schema (input to the generated TypeScript client)."""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("INLINE_SCHEDULER", "0")
from apps.api.main import app  # noqa: E402

out = Path(sys.argv[1]) if len(sys.argv) > 1 else None
text = json.dumps(app.openapi(), indent=1)
if out:
    out.write_text(text, encoding="utf-8")
else:
    print(text)
