"""Repo rules CI enforces: no secrets, gigsim/ untouched, prompts only in agent/prompts/."""
import hashlib
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
fails = []

try:
    tracked = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split()
except Exception:  # not a git checkout: scan the tree
    tracked = [str(p.relative_to(ROOT)).replace("\\", "/") for p in ROOT.rglob("*") if p.is_file() and not any(
        s in p.parts for s in (".venv", "node_modules", "data", ".git", "dist", "test-results", "playwright-report"))]

SECRET = re.compile(r"(sk-[A-Za-z0-9]{20,}|gsk_[A-Za-z0-9]{20,}|ghp_[A-Za-z0-9]{30,}|AKIA[0-9A-Z]{16}|-----BEGIN (RSA )?PRIVATE KEY)")
for f in tracked:
    if f == ".env" or f.endswith("/.env"):
        fails.append(f"{f}: .env must never be committed")
    p = ROOT / f
    if p.suffix in (".py", ".ts", ".tsx", ".yml", ".yaml", ".md", ".json", ".toml", ".example") and p.stat().st_size < 2_000_000:
        if SECRET.search(p.read_text(encoding="utf-8", errors="ignore")):
            fails.append(f"{f}: looks like a secret")

# gigsim/ is instructor-provided: compare against the recorded manifest
man = ROOT / "gigsim" / "MANIFEST.sha256"
if man.exists():
    for line in man.read_text().splitlines():
        h, name = line.split("  ", 1)
        if hashlib.sha256((ROOT / "gigsim" / name).read_bytes()).hexdigest() != h:
            fails.append(f"gigsim/{name} modified")

# no inline prompts: LLM calls must go through llm.structured(prompt_name=...)
for f in tracked:
    if f.endswith(".py") and f.startswith("agent/") and "prompts" not in f:
        t = (ROOT / f).read_text(encoding="utf-8")
        if re.search(r'"(You are (a|an|the) [A-Z])', t):
            fails.append(f"{f}: inline prompt text; move it to agent/prompts/")

print("\n".join(fails) if fails else "repo rules OK")
sys.exit(1 if fails else 0)
