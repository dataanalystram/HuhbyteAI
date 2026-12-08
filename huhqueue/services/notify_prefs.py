"""Per-teammate notification preferences: for each kind, show it in the bell (in_app) and/or email it (email).

Stored in the KV table as notif_prefs:<user id> ("_owner" in single-password mode). Missing = the defaults below.
Worker-safe (no FastAPI imports): teams.notify_user reads it when the worker or a request notifies someone.
"""
from __future__ import annotations

from ..models import KV
from .events import NOTIFY_KINDS

PERSONAL_EMAIL = {"approval", "mention", "comment", "team", "security"}   # emailed by default (as before)


def kinds() -> dict:
    return {**NOTIFY_KINDS}


def default_prefs() -> dict:
    return {k: {"in_app": True, "email": k in PERSONAL_EMAIL} for k in kinds()}


def load_prefs(s, key: str) -> dict:
    row = s.get(KV, f"notif_prefs:{key}")
    saved = (row.value or {}) if row else {}
    out = default_prefs()
    for k, v in (saved.items() if isinstance(saved, dict) else ()):
        if k in out and isinstance(v, dict):
            out[k] = {"in_app": bool(v.get("in_app", True)), "email": bool(v.get("email", out[k]["email"]))}
    return out


def wants_email(s, user_id: str, kind: str) -> bool:
    """Does this teammate want an email for this kind of notification?"""
    p = load_prefs(s, user_id).get(kind)
    return bool(p["email"]) if p else kind in PERSONAL_EMAIL
