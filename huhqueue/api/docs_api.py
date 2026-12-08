"""Docs routes: the in-app guide (#/docs) and its agent-readable markdown.

  GET /api/help                 pages (slug, title, summary); `?q=` searches every section       (signed in, scope read)
  GET /api/help/{slug}          one page: markdown, table of contents, prev/next                  (signed in, scope read)
  GET /docs, /docs/index.md     public markdown index of the guides (no instance data)
  GET /docs/{slug}.md           public clean markdown of one guide
  GET /docs/img/{name}          the screenshots the guides embed (strict file-name pattern, no traversal)
"""
from __future__ import annotations

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, PlainTextResponse

from .. import actions as reg
from .. import userdocs
from ..actions import I, S, Action

MD = "text/markdown; charset=utf-8"


def index_md() -> str:
    lines = ["# HuhbyteAI docs", "", "> " + userdocs.WHAT_IT_IS + " " + WHAT_SHORT, ""]
    lines += [f"- [{t}](/docs/{s}.md): {d}" for s, t, d in userdocs.PAGES]
    return "\n".join(lines) + "\n"


WHAT_SHORT = ("HuhbyteAI is a free, open-source (MIT), self-hosted alternative to Buffer and Linktree: schedule "
              "posts to Instagram, YouTube, X, TikTok and LinkedIn, answer comments, read insights and run a link-in-bio "
              "page, with every action also available to AI agents over REST, MCP and a CLI.")


def add_docs_routes(app: FastAPI) -> None:
    @app.get("/api/help", tags=["docs"])
    def help_list(q: str = Query("", max_length=userdocs.MAX_Q), limit: int = Query(20, ge=1, le=userdocs.MAX_HITS)):
        """The guides in the Docs section; with `q`, the sections that match every word (best first)."""
        out = {"pages": userdocs.listing(), "available": userdocs.docs_dir() is not None}
        if q.strip():
            out["results"] = userdocs.search(q, limit)
        return out

    @app.get("/api/help/{slug}", tags=["docs"])
    def help_get(slug: str):
        """One guide as markdown, with its table of contents and the previous / next guide."""
        p = userdocs.page(slug)
        if not p:
            raise HTTPException(404, "No such docs page")
        return p

    @app.get("/docs", include_in_schema=False)
    @app.get("/docs/index.md", include_in_schema=False)
    def docs_index():
        return PlainTextResponse(index_md(), media_type=MD)

    @app.get("/docs/img/{name}", include_in_schema=False)
    def docs_img(name: str):
        d = userdocs.docs_dir()
        if not d or not userdocs.IMG_NAME.match(name):
            raise HTTPException(404, "Not found")
        f = d / "img" / name
        if not f.is_file():
            raise HTTPException(404, "Not found")
        return FileResponse(f, headers={"Cache-Control": "public, max-age=3600", "X-Content-Type-Options": "nosniff"})

    @app.get("/docs/{slug}.md", include_in_schema=False)
    def docs_md(slug: str):
        md = userdocs.raw(slug)
        if md is None:
            raise HTTPException(404, "No such docs page")
        return PlainTextResponse(md, media_type=MD)


for _a in (
    Action("docs.list", "List the docs pages, or search them", "GET", "/api/help",
           {"q": {**S, "description": "words to find (every word must match)"}, "limit": I},
           examples=("how do I connect Claude Desktop", "search the docs for posting times"), group="docs", ui="Docs"),
    Action("docs.get", "Read one docs page (markdown)", "GET", "/api/help/{slug}",
           {"slug": {**S, "enum": [p[0] for p in userdocs.PAGES]}}, ("slug",), group="docs", ui="Docs › page"),
    Action("nav.docs", "Go to Docs", nav="#/docs", mcp=False, group="nav", ui="Sidebar › Docs / ⌘K"),
):
    reg.register(_a)
