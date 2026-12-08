"""Composer v2 routes: preflight, link unfurl and scheduling one post at several times.

Each route is a registry action, so the composer's checks are the same for a person, an MCP agent, the CLI and
the command bar.
"""
from __future__ import annotations

import threading
import time

from fastapi import Body, FastAPI, HTTPException, Request

from .. import actions as reg
from .. import netguard
from ..actions import POST_BODY, SA, S, Action
from ..services import composer as composer_svc
from ..services import unfurl as unfurl_svc

_UNFURL_PER_MIN = 60
_hits: list[float] = []
_hits_lock = threading.Lock()


def _unfurl_allowed() -> bool:
    now = time.time()
    with _hits_lock:
        _hits[:] = [t for t in _hits if now - t < 60]
        if len(_hits) >= _UNFURL_PER_MIN:
            return False
        _hits.append(now)
        return True


def add_composer_routes(app: FastAPI, core, approval_actor) -> None:
    @app.post("/api/compose/preflight", tags=["composer"])
    def compose_preflight(payload: dict = Body(...)):
        """Everything about a draft before scheduling: per-channel counters, issues and one-click fixes."""
        return composer_svc.preflight(core, payload)

    @app.post("/api/compose/unfurl", tags=["composer"])
    def compose_unfurl(payload: dict = Body(...)):
        """Link card for a URL: title, description, image, site (public http(s) pages only)."""
        url = payload.get("url") if isinstance(payload, dict) else None
        if not isinstance(url, str) or not url.strip():
            raise HTTPException(400, "Send {'url': 'https://...'}")
        if not _unfurl_allowed():
            raise HTTPException(429, "Too many link previews - try again in a minute")
        try:
            return unfurl_svc.unfurl(url.strip())
        except netguard.FetchError as e:
            raise HTTPException(400, str(e)) from e

    @app.post("/api/compose/schedule-many", tags=["composer"])
    def compose_schedule_many(request: Request, payload: dict = Body(...)):
        """The same post at several times (one post per time), each checked like a normal schedule."""
        src = ("api" if request.state.via == "token" else "ui")
        if isinstance(payload, dict):
            payload.pop("source", None)
        return composer_svc.schedule_many(core, payload, src, approval_actor(request))


PREFLIGHT_BODY = {**POST_BODY, "target_id": {**S, "description": "when editing, the post being edited (not a duplicate of itself)"}}
for _a in (
    Action("compose.preflight", "Check a draft before scheduling: per-network counters, issues and one-click fixes",
           "POST", "/api/compose/preflight", PREFLIGHT_BODY, ("channel_ids",), "read", "safe",
           examples=("is this post ok for instagram and x?", "check my draft before I schedule it"),
           group="post", ui="Composer (live checks, Fix buttons)"),
    Action("compose.unfurl", "Link preview card for a URL (title, description, image)", "POST", "/api/compose/unfurl",
           {"url": {**S, "description": "public http(s) page"}}, ("url",), "read", "safe",
           examples=("what preview will this link get?",), group="post", ui="Composer › Link card"),
    Action("compose.schedule_many", "Schedule the same post at several times (one post per time)", "POST",
           "/api/compose/schedule-many",
           {**POST_BODY, "times": {**SA, "description": "up to 20 date-times (ISO; channel timezone if no offset)"},
            "timezone": S, "override_rate_limit": {"type": "boolean"}},
           ("channel_ids", "times"), "publish", "public",
           examples=("post this at 9am, 1pm and 6pm tomorrow on x",), group="post",
           ui="Composer › Schedule › Several times"),
):
    reg.register(_a)
