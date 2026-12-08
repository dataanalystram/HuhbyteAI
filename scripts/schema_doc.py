"""Regenerate the table reference in docs/DATABASE.md from huhqueue/models.py (between the AUTOGEN markers).

    python scripts/schema_doc.py          # rewrite docs/DATABASE.md
    python scripts/schema_doc.py --check  # exit 1 when the doc is out of date (tests/test_db_schema.py runs this)
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sqlalchemy import CheckConstraint, ForeignKeyConstraint, UniqueConstraint  # noqa: E402
from sqlalchemy.dialects import sqlite  # noqa: E402

from huhqueue.models import Base  # noqa: E402

DOC = Path(__file__).resolve().parents[1] / "docs" / "DATABASE.md"
BEGIN, END = "<!-- AUTOGEN:tables (scripts/schema_doc.py) -->", "<!-- /AUTOGEN:tables -->"

# who creates / owns the rows of each table (what deletes them is in the FK column)
OWNER = {
    "channels": "A connected social account (OAuth). Created by the connect flow; deleted by disconnect / Meta data deletion.",
    "slots": "Weekly posting times of a channel (Settings > Posting schedule).",
    "media": "An uploaded file in the library (`data/media/<stored_name>`). `deleted_at` = in the trash.",
    "posts": "What the composer saves once; fans out into post_targets.",
    "post_targets": "One post on one channel: schedule, status, result, insights. The worker's unit of work.",
    "publish_attempts": "Delivery log: one row per publish/poll call of a target.",
    "events": "Timeline + notification bell. `user_id` NULL = broadcast to everyone, else one teammate.",
    "ideas": "Ideas board cards.",
    "oauth_states": "Short-lived OAuth state + PKCE verifier (10 min, one-time).",
    "settings": "Key/value store: prefs, encrypted app keys, library collections, read watermarks, TOTP steps.",
    "follower_snapshots": "One follower total per channel per UTC day (audience charts).",
    "story_snapshots": "Last metrics of a story, kept after the network drops them (24 h).",
    "comments": "Community inbox: comments/mentions pulled from the networks, plus our own replies (`is_own`).",
    "api_tokens": "Scoped API tokens (agents, MCP, CLI). Only the SHA-256 of the token is stored.",
    "audit_log": "Append-only trail of every token request and non-GET call. No FKs on purpose: rows outlive tokens.",
    "revisions": "Version history of a post.",
    "post_notes": "Internal team notes on a post, with @mentions.",
    "contacts": "People who comment, built from comments; notes/tags are the team's.",
    "users": "Teammates (Owner first). Password scrypt, TOTP secret Fernet-encrypted, recovery codes HMAC'd.",
    "user_sessions": "One signed-in browser; only the SHA-256 of the cookie secret is stored.",
    "links": "Short links /l/{code} with UTM data.",
    "link_clicks": "One row per short-link click (no cookies; user agent hashed).",
    "webhooks": "Outgoing webhooks (Zapier/Make/n8n); signing secret Fernet-encrypted.",
    "webhook_deliveries": "Queue + log of webhook deliveries (sent by the worker).",
    "automations": "Recurring / evergreen / RSS / first-comment rules.",
    "campaigns": "Named campaigns (Post.campaign holds the name).",
    "channel_groups": "Saved sets of channels for the composer.",
    "bio_pages": "Public link-in-bio pages /bio/{slug}.",
    "waitlist_entries": "Landing waitlist; email and note Fernet-encrypted, `email_hash` keyed HMAC.",
    "bio_subscribers": "Email signups from a bio page block.",
}


def _type(col) -> str:
    name = type(col.type).__name__
    named = {"JSONList": "JSON array", "JSONDict": "JSON object", "UTCDateTime": "DATETIME (UTC)"}
    return named.get(name) or col.type.compile(dialect=sqlite.dialect())


def table_md(t) -> str:
    fks = {list(fk.columns)[0].name: fk for fk in t.constraints if isinstance(fk, ForeignKeyConstraint)}
    rows = ["| column | type | null | key / default |", "|---|---|---|---|"]
    for c in t.columns:
        key = []
        if c.primary_key:
            key.append("PK")
        if c.name in fks:
            fk = fks[c.name]
            key.append(f"FK → {fk.elements[0].target_fullname} ON DELETE {fk.ondelete or 'NO ACTION'}")
        if c.unique:
            key.append("unique")
        d = c.default
        if d is not None and getattr(d, "is_scalar", False):
            key.append(f"default `{d.arg!r}`")
        rows.append(f"| `{c.name}` | {_type(c)} | {'yes' if c.nullable else 'no'} | {'; '.join(key)} |")
    extra = []
    for uc in t.constraints:
        if isinstance(uc, UniqueConstraint) and uc.columns and not (len(uc.columns) == 1 and list(uc.columns)[0].unique):
            extra.append(f"- unique `{uc.name}` ({', '.join(c.name for c in uc.columns)})")
    for ix in sorted(t.indexes, key=lambda i: i.name):
        where = ix.dialect_options["sqlite"].get("where")
        extra.append(f"- {'unique index' if ix.unique else 'index'} `{ix.name}` ({', '.join(c.name for c in ix.columns)})"
                     + (f" WHERE {where}" if where is not None else ""))
    for ck in sorted((c for c in t.constraints if isinstance(c, CheckConstraint)), key=lambda c: str(c.name)):
        extra.append(f"- check `{ck.name}`: `{ck.sqltext}`")
    return f"### `{t.name}`\n\n{OWNER.get(t.name, '')}\n\n" + "\n".join(rows) + "\n\n" + "\n".join(extra) + "\n"


def render() -> str:
    return "\n".join(table_md(t) for t in sorted(Base.metadata.sorted_tables, key=lambda t: t.name))


def main(check: bool = False) -> int:
    doc = DOC.read_text()
    a, b = doc.index(BEGIN) + len(BEGIN), doc.index(END)
    new = doc[:a] + "\n\n" + render() + "\n" + doc[b:]
    if check:
        return 0 if new == doc else 1
    DOC.write_text(new)
    return 0


if __name__ == "__main__":
    sys.exit(main("--check" in sys.argv))
