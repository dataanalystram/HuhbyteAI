"""User docs: the guides under `docs/user/*.md`, shown in the app (#/docs), on GitHub and to agents.

One set of markdown files serves three readers:
  * people, in the app's Docs section (`GET /api/help`, `GET /api/help/{slug}`; searchable),
  * GitHub, where the same files render as they are (images in `docs/user/img/`),
  * AI agents, as clean markdown at the public `/docs/<slug>.md` and inside `/llms.txt` / `/llms-full.txt`.

Generated blocks keep the guides from going stale: an HTML comment such as `<!-- huhq:mcp-tools -->` in a page is
replaced at read time by a table built from the action registry (MCP tools, REST actions, CLI commands). The same
tables are written to `docs/MCP_TOOLS.md` by `python -m huhqueue.userdocs --write`, and a test keeps that file in sync.

The pages carry no data from the instance (no channels, posts or keys), so the markdown routes are safe to leave public.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from . import actions as reg

# (slug, title, one-line summary). The order is the sidebar order. Every file here must exist and vice versa (tested).
PAGES: list[tuple[str, str, str]] = [
    ("getting-started", "Getting started", "Install with Docker or Python, connect your first channel, schedule your first post."),
    ("connecting-networks", "Connecting networks", "Link Instagram, YouTube, X, TikTok and LinkedIn, step by step."),
    ("composer", "Composer guide", "Write once, tailor per network, add media, pick a time."),
    ("link-in-bio", "Link in bio", "Build a Linktree-style page with your links, socials and theme."),
    ("teams", "Teams & roles", "Invite people, choose what each role can do, review posts before they go out."),
    ("integrations", "Other integrations", "Buffer import, your own AI model, email, webhooks, storage and the free tunnel."),
    ("research", "Research", "Free social API: search Reddit, TikTok and YouTube and read transcripts at $0 a call (50 an hour, 200 a day) with your own free Monid key, then save ideas."),
    ("api", "REST API", "Authenticate with scoped tokens and call every action over HTTP."),
    ("mcp", "MCP (AI agents)", "Connect Claude Desktop, Cursor or Claude Code and let an agent run your queue safely."),
    ("agent-tools", "Bring more tools to your agent: Composio and treg", "Run HuhbyteAI's MCP server next to Composio's app actions or treg's pay-per-call data in Claude, Cursor or Claude Code. No built-in integration; they can cost money."),
    ("cli", "Command line", "Script HuhbyteAI from a terminal: schedule, list, upload and run any action."),
    ("self-hosting", "Self-hosting & security", "Run it on your own machine or server, back it up and keep it safe."),
    ("faq", "FAQ", "Short answers to the questions people ask most."),
]
SLUGS = {p[0] for p in PAGES}
WHAT_IT_IS = "**What HuhbyteAI is:**"   # every page opens with this paragraph (tested)
GITHUB = "https://github.com/dataanalystram/HuhbyteAI"
SITE = "https://huhbyteai.com"
MAX_Q = 200
MAX_HITS = 50
IMG_NAME = re.compile(r"^[a-z0-9][a-z0-9-]{0,80}\.(webp|png|jpg|svg)$")


def docs_dir() -> Path | None:
    """Where the guides live: $HUHQ_DOCS_DIR, the copy bundled into the package (Docker), or the repo checkout."""
    here = Path(__file__).resolve().parent
    for cand in (os.environ.get("HUHQ_DOCS_DIR"), here / "docs_user", here.parent / "docs" / "user"):
        if cand and (Path(cand) / "getting-started.md").is_file():
            return Path(cand)
    return None


def slugify(text: str) -> str:
    """GitHub-style heading anchor (the web UI uses the same rule)."""
    s = re.sub(r"[`*_\[\]()]", "", text.strip().lower())
    s = re.sub(r"[^a-z0-9 \-]", "", s)
    return re.sub(r" ", "-", s).strip("-")


# ------------------------------------------------------------------------------------------- generated blocks
def _cell(s: str) -> str:
    return str(s).replace("|", "\\|").replace("\n", " ")


def mcp_tools_table() -> str:
    """Every MCP tool an agent can be offered, straight from the registry (scope and risk decide the token it needs)."""
    from .mcp_server import TOOLS
    rows = ["| Tool | What it does | Scope | Risk |", "|---|---|---|---|"]
    legacy = {t["name"]: t["description"] for t in TOOLS}
    for name, aid in reg.LEGACY_TOOLS.items():
        a = reg.BY_ID.get(aid)
        rows.append(f"| `{name}` | {_cell(legacy.get(name, a.title if a else ''))} | {a.scope if a else 'read'} | {a.risk if a else 'safe'} |")
    for name in reg.mcp_tool_names():
        if name in legacy:
            continue
        a = reg.get(name)
        if a:
            rows.append(f"| `{name}` | {_cell(a.summary or a.title)} | {a.scope} | {a.risk} |")
    return "\n".join(rows)


def rest_actions_table() -> str:
    rows = ["| Action | Method and path | Scope | Risk |", "|---|---|---|---|"]
    for a in reg.ACTIONS:
        if a.method and a.agent_visible():
            rows.append(f"| `{a.id}` {_cell(a.title)} | `{a.method} {a.path}` | {a.scope} | {a.risk} |")
    return "\n".join(rows)


def cli_table() -> str:
    from .cli import build_parser
    p = build_parser()
    sub = next(a for a in p._actions if a.__class__.__name__ == "_SubParsersAction")   # argparse has no public API for this
    helps = {c.dest: c.help or "" for c in sub._choices_actions}
    rows = ["| Command | What it does |", "|---|---|"]
    for name in sub.choices:
        rows.append(f"| `huhqueue {name}` | {_cell(helps.get(name) or name)} |")
    return "\n".join(rows)


BLOCKS = {"mcp-tools": mcp_tools_table, "rest-actions": rest_actions_table, "cli-commands": cli_table}
BLOCK = re.compile(r"<!--\s*huhq:([a-z-]+)\s*-->")


def expand(md: str) -> str:
    return BLOCK.sub(lambda m: BLOCKS[m.group(1)]() if m.group(1) in BLOCKS else m.group(0), md)


# ------------------------------------------------------------------------------------------- pages
@dataclass
class Section:
    heading: str
    anchor: str
    text: str


@lru_cache(maxsize=64)
def _read(path: str, mtime: float) -> str:
    return Path(path).read_text(encoding="utf-8")


def raw(slug: str) -> str | None:
    """A page's markdown with generated blocks filled in, or None for an unknown slug."""
    if slug not in SLUGS:
        return None
    d = docs_dir()
    if not d:
        return None
    f = d / f"{slug}.md"
    if not f.is_file():
        return None
    return expand(_read(str(f), f.stat().st_mtime))


def sections(md: str) -> list[Section]:
    out, cur, buf, fence = [], ("", ""), [], False
    for line in md.splitlines():
        if line.startswith("```"):
            fence = not fence
        m = None if fence else re.match(r"^(#{1,3})\s+(.+?)\s*#*$", line)
        if m:
            out.append(Section(cur[0], cur[1], "\n".join(buf)))
            cur, buf = (m.group(2), slugify(m.group(2))), []
        else:
            buf.append(line)
    out.append(Section(cur[0], cur[1], "\n".join(buf)))
    return [s for s in out if s.heading or s.text.strip()]


def toc(md: str) -> list[dict]:
    out, fence = [], False
    for line in md.splitlines():
        if line.startswith("```"):
            fence = not fence
            continue
        m = None if fence else re.match(r"^(#{2,3})\s+(.+?)\s*#*$", line)
        if m:
            out.append({"level": len(m.group(1)), "text": m.group(2), "anchor": slugify(m.group(2))})
    return out


def page(slug: str) -> dict | None:
    md = raw(slug)
    if md is None:
        return None
    i = [p[0] for p in PAGES].index(slug)
    meta = PAGES[i]
    nb = lambda j: {"slug": PAGES[j][0], "title": PAGES[j][1]} if 0 <= j < len(PAGES) else None
    return {"slug": slug, "title": meta[1], "summary": meta[2], "markdown": md, "toc": toc(md),
            "prev": nb(i - 1), "next": nb(i + 1), "source": f"{GITHUB}/blob/main/docs/user/{slug}.md",
            "markdown_url": f"/docs/{slug}.md"}


def listing() -> list[dict]:
    return [{"slug": s, "title": t, "summary": d, "markdown_url": f"/docs/{s}.md"} for s, t, d in PAGES]


def _plain(text: str) -> str:
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"<!--.*?-->|[`*_>#|]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def search(q: str, limit: int = 20) -> list[dict]:
    """Sections whose text holds every word of the query, best first (title hits weigh most)."""
    words = [w for w in re.split(r"\s+", (q or "").lower()[:MAX_Q]) if w]
    if not words:
        return []
    hits = []
    for slug, title, _ in PAGES:
        md = raw(slug)
        if md is None:
            continue
        for s in sections(md):
            body = _plain(s.text)
            hay = f"{title} {s.heading} {body}".lower()
            if not all(w in hay for w in words):
                continue
            score = sum(3 * (w in s.heading.lower()) + 2 * (w in title.lower()) + hay.count(w) for w in words)
            pos = min((body.lower().find(w) for w in words if w in body.lower()), default=0)
            start = max(0, pos - 60)
            snippet = ("…" if start else "") + body[start:start + 180].strip() + ("…" if len(body) > start + 180 else "")
            hits.append({"slug": slug, "title": title, "heading": s.heading or title, "anchor": s.anchor,
                         "snippet": snippet, "score": score})
    hits.sort(key=lambda h: -h["score"])
    return hits[:max(1, min(int(limit), MAX_HITS))]


def all_markdown() -> str:
    """Every page, for /llms-full.txt."""
    parts = []
    for slug, title, _ in PAGES:
        md = raw(slug)
        if md:
            parts.append(f"<!-- page: /docs/{slug}.md -->\n{md.strip()}\n")
    return "\n\n".join(parts)


def mcp_tools_doc() -> str:
    return ("# MCP tools and REST actions\n\n"
            "Generated from the action registry (`huhqueue/actions.py`) by `python -m huhqueue.userdocs --write`. "
            "Do not edit by hand: a test fails when this file and the registry disagree. "
            "The guide is [docs/user/mcp.md](user/mcp.md).\n\n"
            "## MCP tools\n\nTool name = action id with `.` replaced by `_`. The token's scopes decide which ones an agent sees; "
            "`public` and `destructive` tools first answer with a preview and a `confirm_token` for a human.\n\n"
            f"{mcp_tools_table()}\n\n## REST actions\n\nRun any of these with `POST /api/actions/<id>:run` "
            "and `{\"input\": {...}}`, or call the route directly.\n\n"
            f"{rest_actions_table()}\n\n## CLI commands\n\n`huhqueue run <action> key=value ...` runs any REST action above.\n\n"
            f"{cli_table()}\n")


if __name__ == "__main__":  # pragma: no cover
    import sys
    import huhqueue.api.app  # noqa: F401  (feature modules register their actions on import)
    out = Path(__file__).resolve().parents[1] / "docs" / "MCP_TOOLS.md"
    if "--write" in sys.argv:
        out.write_text(mcp_tools_doc(), encoding="utf-8")
        print(f"wrote {out}")
    else:
        print(mcp_tools_doc())
