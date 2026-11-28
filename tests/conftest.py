import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
# tests never touch app data
os.environ.setdefault("GIGBID_DB", str(Path(tempfile.mkdtemp()) / "test.db"))
os.environ.setdefault("EMBEDDINGS_BACKEND", os.getenv("TEST_EMBEDDINGS_BACKEND", "hashing"))
