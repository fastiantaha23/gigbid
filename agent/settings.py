"""Loads agent/config.yaml with ${ENV:-default} expansion and GIGBID__A__B overrides."""
from __future__ import annotations

import os
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = Path(os.getenv("GIGBID_CONFIG", ROOT / "agent" / "config.yaml"))
_ENV = re.compile(r"\$\{([A-Z0-9_]+)(?::-([^}]*))?\}")


def _expand(v: Any) -> Any:
    if isinstance(v, str):
        return _ENV.sub(lambda m: os.getenv(m.group(1), m.group(2) or ""), v)
    if isinstance(v, dict):
        return {k: _expand(x) for k, x in v.items()}
    if isinstance(v, list):
        return [_expand(x) for x in v]
    return v


def _coerce(s: str) -> Any:
    try:
        return yaml.safe_load(s)
    except yaml.YAMLError:
        return s


@lru_cache(maxsize=1)
def config() -> dict[str, Any]:
    cfg = _expand(yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8")))
    for key, val in os.environ.items():
        if key.startswith("GIGBID__"):
            parts = key.removeprefix("GIGBID__").lower().split("__")
            node = cfg
            for p in parts[:-1]:
                node = node.setdefault(p, {})
            node[parts[-1]] = _coerce(val)
    return cfg


def get(path: str, default: Any = None) -> Any:
    node: Any = config()
    for p in path.split("."):
        if not isinstance(node, dict) or p not in node:
            return default
        node = node[p]
    return node


def reload() -> None:
    config.cache_clear()
