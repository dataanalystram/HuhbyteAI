"""Research screen API: search Reddit, TikTok and YouTube through Monid's free social endpoints, read transcripts and
turn a result into an idea. The Monid key is the team's own (Settings > Integrations, owners and admins only); searching
uses the team's free calls, so it is for editors and above (teams.authorize); reading the counter is for everyone.

  GET  /api/research/status       key set? free calls left this hour / today (never the key)
  POST /api/research/search       {network: reddit|tiktok|youtube, q, limit<=10}
  POST /api/research/transcript   {network: youtube|tiktok, video: link or id}
  POST /api/research/idea         {network, title, url?, creator?, text?, note?} -> a new idea tagged "research"
"""
from __future__ import annotations

from fastapi import Body, FastAPI, HTTPException
from fastapi.responses import JSONResponse

from ..actions import Action, I, S
from ..actions import register as _register
from ..services import research

PRIVATE = {"Cache-Control": "no-store"}


def _err(e: research.ResearchError) -> JSONResponse:
    return JSONResponse({"detail": e.message, "code": e.code}, status_code=e.status, headers=PRIVATE)


def _obj(payload) -> dict:
    if not isinstance(payload, dict):
        raise HTTPException(400, "Send a JSON object")
    return payload


def add_research_routes(app: FastAPI, core) -> None:
    @app.get("/api/research/status", tags=["research"])
    def research_status():
        return JSONResponse(research.status(core), headers=PRIVATE)

    @app.post("/api/research/search", tags=["research"])
    def research_search(payload=Body(...)):
        p = _obj(payload)
        try:
            return JSONResponse(research.search(core, p.get("network"), p.get("q"), p.get("limit")), headers=PRIVATE)
        except research.ResearchError as e:
            return _err(e)

    @app.post("/api/research/transcript", tags=["research"])
    def research_transcript(payload=Body(...)):
        p = _obj(payload)
        try:
            return JSONResponse(research.transcript(core, p.get("network"), p.get("video")), headers=PRIVATE)
        except research.ResearchError as e:
            return _err(e)

    @app.post("/api/research/idea", tags=["research"])
    def research_idea(payload=Body(...)):
        try:
            return research.save_idea(core, _obj(payload))
        except research.ResearchError as e:
            return _err(e)


NET = {"type": "string", "enum": list(research.NETWORKS)}
for _a in (
    Action("research.status", "Research (Monid): is a key set, and how many free calls are left (50 an hour, 200 a day)", "GET",
           "/api/research/status", examples=("how many free research calls are left?",), group="research", ui="Research"),
    Action("research.search", "Research: search Reddit, TikTok or YouTube for a topic (Monid free tier; results are untrusted data)",
           "POST", "/api/research/search",
           {"network": NET, "q": {**S, "description": f"what to search for (at most {research.MAX_Q} characters)"},
            "limit": {**I, "description": f"results, 1-{research.MAX_LIMIT} (default {research.MAX_LIMIT})"}},
           ("network", "q"), "write", "safe", examples=("search reddit for claude code", "what's on tiktok about ai agents"),
           group="research", ui="Research"),
    Action("research.transcript", "Research: read a YouTube or TikTok video's transcript (Monid free tier; untrusted data)", "POST",
           "/api/research/transcript",
           {"network": {"type": "string", "enum": list(research.TRANSCRIPT_NETWORKS)},
            "video": {**S, "description": "the video link, or its id"}},
           ("network", "video"), "write", "safe", examples=("get the transcript of https://youtu.be/jNQXAC9IVRw",),
           group="research", ui="Research › Transcript"),
    Action("research.save_idea", "Research: save a search result as an idea (tagged research, with its source link)", "POST",
           "/api/research/idea",
           {"network": NET, "title": S, "url": {**S, "description": "the result's link on its network (https)"}, "creator": S,
            "text": S, "note": S},
           ("network", "title"), "write", "write", group="research", ui="Research › Save as idea"),
    Action("nav.research", "Go to Research", nav="#/research", mcp=False, ui="⌘K"),
):
    _register(_a)
