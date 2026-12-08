"""Small helpers that turn wrong-typed JSON fields into a clean 400 instead of a 500."""
from __future__ import annotations

from fastapi import HTTPException


def text(payload, key: str, default: str = "", max_len: int | None = None) -> str:
    """payload[key] as text; None/missing -> default; anything that is not text -> 400."""
    if not isinstance(payload, dict):
        raise HTTPException(400, "Send a JSON object")
    v = payload.get(key)
    if v is None:
        return default
    if not isinstance(v, str):
        raise HTTPException(400, f"'{key}' must be text")
    return v[:max_len] if max_len else v


def items(payload, key: str, cap: int = 500) -> list:
    """payload[key] as a list (≤ cap entries); not a list -> 400."""
    if not isinstance(payload, dict):
        raise HTTPException(400, "Send a JSON object")
    v = payload.get(key)
    if v is None:
        return []
    if not isinstance(v, list):
        raise HTTPException(400, f"'{key}' must be a list")
    if len(v) > cap:
        raise HTTPException(400, f"'{key}' can have at most {cap} entries")
    return v
