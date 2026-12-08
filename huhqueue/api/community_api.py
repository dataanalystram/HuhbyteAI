"""Community inbox v2 + Contacts v2 routes and their registry entries (REST = MCP tool = ⌘K = `huhqueue run`).

Every route builds a `Caller` from what the guard middleware decided (visible channels, the teammate) and lets the
service scope the query. Errors: 400 bad input, 403 role/permission, 404 missing or not visible, 409 the network's API
can't do that (with a plain-language note).
"""
from __future__ import annotations

from typing import Any

from fastapi import Body, FastAPI, Request
from fastapi.responses import JSONResponse, Response

from .. import actions as reg
from ..actions import B, I, O, S, SA, Action
from ..services import inbox, people
from ..services.inbox import BadInput, Caller, Forbidden, NotFound, Unsupported


def caller_of(request: Request) -> Caller:
    who = getattr(request.state, "user", None)
    tok = getattr(request.state, "token", None)
    key = getattr(who, "id", None) or (f"token:{tok.id}" if tok is not None and tok.id else "owner")
    return Caller(visible=getattr(request.state, "visible_channels", None), who=who, key=key)


def _err(status: int, msg: str, **extra) -> JSONResponse:
    return JSONResponse({"detail": msg, **extra}, status_code=status)


def guarded(fn):
    try:
        return fn()
    except BadInput as e:
        return _err(400, str(e))
    except Forbidden as e:
        return _err(403, e.message)
    except NotFound as e:
        return _err(404, str(e).strip("'\""))
    except Unsupported as e:
        return _err(409, e.note, code="moderation_unsupported")


def add_community_routes(app: FastAPI, core) -> None:
    # ------------------------------------------------------------------------------------------ inbox
    @app.get("/api/inbox", tags=["community"])
    def inbox_list(request: Request):
        """Comments and mentions across every channel you can see, filtered, searched, sorted and paged."""
        q = dict(request.query_params)
        return guarded(lambda: inbox.list_inbox(core, caller_of(request), q, q.pop("limit", None), q.pop("offset", None)))

    @app.get("/api/inbox/counts", tags=["community"])
    def inbox_counts(request: Request):
        return guarded(lambda: inbox.counts(core, caller_of(request), dict(request.query_params)))

    @app.get("/api/inbox/capabilities", tags=["community"])
    def inbox_capabilities(request: Request):
        """Per channel: does the network give comments, and can HuhbyteAI hide / delete / mark spam there."""
        return guarded(lambda: inbox.capabilities(core, caller_of(request)))

    @app.get("/api/inbox/views", tags=["community"])
    def inbox_views(request: Request):
        return guarded(lambda: inbox.views(core, caller_of(request)))

    @app.post("/api/inbox/views", tags=["community"])
    def inbox_view_save(request: Request, payload: Any = Body(default=None)):
        return guarded(lambda: inbox.view_save(core, caller_of(request), payload))

    @app.delete("/api/inbox/views/{vid}", tags=["community"])
    def inbox_view_delete(request: Request, vid: str):
        return guarded(lambda: inbox.view_delete(core, caller_of(request), vid))

    @app.post("/api/inbox/bulk", tags=["community"])
    def inbox_bulk(request: Request, payload: Any = Body(default=None)):
        return guarded(lambda: inbox.bulk(core, caller_of(request), payload))

    @app.post("/api/inbox/bulk-moderate", tags=["community"])
    def inbox_bulk_moderate(request: Request, payload: Any = Body(default=None)):
        return guarded(lambda: inbox.bulk(core, caller_of(request), payload, moderation=True))

    @app.get("/api/inbox/{cid}", tags=["community"])
    def inbox_get(request: Request, cid: str):
        return guarded(lambda: inbox.get_one(core, caller_of(request), cid))

    @app.patch("/api/inbox/{cid}", tags=["community"])
    def inbox_update(request: Request, cid: str, payload: Any = Body(default=None)):
        return guarded(lambda: inbox.update(core, caller_of(request), cid, payload))

    @app.post("/api/inbox/{cid}/moderate", tags=["community"])
    def inbox_moderate(request: Request, cid: str, payload: Any = Body(default=None)):
        def run():
            if not isinstance(payload, dict):
                raise BadInput("Send a JSON object with action")
            return inbox.moderate(core, caller_of(request), cid, payload.get("action"), payload.get("scope", "network"))
        return guarded(run)

    # ------------------------------------------------------------------------------------------ contacts
    @app.get("/api/contacts", tags=["contacts"])
    def contacts_list(request: Request):
        """People who comment (plus imported contacts), filtered and sorted. The total is in X-Total-Count."""
        def run():
            items, total = people.query(core, caller_of(request), dict(request.query_params))
            return JSONResponse(items, headers={"X-Total-Count": str(total)})
        return guarded(run)

    @app.get("/api/contact-segments", tags=["contacts"])
    def contact_segments(request: Request):
        return guarded(lambda: people.segments(core, caller_of(request)))

    @app.get("/api/contacts/export.csv", tags=["contacts"])
    def contacts_export(request: Request):
        def run():
            text = people.export_csv(core, caller_of(request), dict(request.query_params))
            return Response(text, media_type="text/csv; charset=utf-8",
                            headers={"Content-Disposition": 'attachment; filename="huhbyteai-contacts.csv"'})
        return guarded(run)

    @app.post("/api/contacts/bulk", tags=["contacts"])
    def contacts_bulk(request: Request, payload: Any = Body(default=None)):
        return guarded(lambda: people.bulk(core, caller_of(request), payload))

    @app.post("/api/contacts/merge", tags=["contacts"])
    def contacts_merge(request: Request, payload: Any = Body(default=None)):
        return guarded(lambda: people.merge(core, caller_of(request), payload))

    @app.post("/api/contacts/import", tags=["contacts"])
    def contacts_import(request: Request, payload: Any = Body(default=None)):
        return guarded(lambda: people.import_csv(core, caller_of(request), payload))

    @app.get("/api/contacts/{key}", tags=["contacts"])
    def contact_get(request: Request, key: str):
        return guarded(lambda: people.get(core, caller_of(request), key))

    @app.patch("/api/contacts/{key}", tags=["contacts"])
    def contact_patch(request: Request, key: str, payload: Any = Body(default=None)):
        return guarded(lambda: people.update(core, caller_of(request), key, payload))

    @app.post("/api/contacts/{key}/erase", tags=["contacts"])
    def contact_erase(request: Request, key: str, payload: Any = Body(default=None)):
        def run():
            body = payload if isinstance(payload, dict) else {}
            return people.erase(core, caller_of(request), key, body.get("confirm", ""))
        return guarded(run)


# --------------------------------------------------------------------------------------------- registry entries
_F = {
    "channel_id": {**S, "description": "comma-separated channel ids"},
    "status": {**S, "description": "comma-separated: open, replied, closed, spam, answered (= replied+closed) or all. "
                                   "Default: everything except spam"},
    "sentiment": {**S, "description": "comma-separated: positive, neutral, negative"},
    "has_question": B, "unread": B, "flagged": B, "hidden": B,
    "start": {**S, "description": "YYYY-MM-DD or ISO date-time (comment time, UTC)"},
    "end": {**S, "description": "YYYY-MM-DD (inclusive) or ISO date-time"},
    "assignee": {**S, "description": "'me', 'none', 'any', a teammate id or a name"},
    "tag": S, "kind": {"type": "string", "enum": ["comment", "mention", "all"]},
    "q": {**S, "description": "full-text search in the comment, the author and the post caption"},
    "author": S, "media_external_id": {**S, "description": "only comments on this post"},
    "sort": {"type": "string", "enum": list(inbox.SORTS)},
}
_IDS = {**SA, "description": "comment ids (max 500)"}
_FILTER = {**O, "description": "instead of ids: every comment matching these inbox.list filters (max 500 per call, "
                               "100 for network moderation; 'remaining' says how many are left)"}
_CF = {"q": S, "segment": {"type": "string", "enum": list(people.SEGMENTS)}, "tag": S, "channel_id": S,
       "assignee": {**S, "description": "'none', a teammate id or a name"}, "has_open": B,
       "min_comments": {**I, "description": "engagement: at least this many comments"},
       "last_days": {**I, "description": "commented in the last N days"},
       "quiet_days": {**I, "description": "no comment in the last N days"},
       "sort": {"type": "string", "enum": list(people.SORTS)}, "dir": {"type": "string", "enum": ["asc", "desc"]},
       "limit": I, "offset": I}

for _a in (
    Action("inbox.list", "List the community inbox (filters, search, sort, paging)", "GET", "/api/inbox",
           {**_F, "limit": {**I, "description": "1-200, default 50"}, "offset": I},
           examples=("show unanswered questions from this week", "negative comments on instagram"), ui="Community"),
    Action("inbox.counts", "Inbox counts per status and unread/open per channel", "GET", "/api/inbox/counts",
           {"channel_id": S, "kind": _F["kind"]}, ui="Community tabs + sidebar badges"),
    Action("inbox.get", "One comment with its thread, contact summary and what moderation the network allows",
           "GET", "/api/inbox/{id}", {"id": S}, ("id",), ui="Community › conversation"),
    Action("inbox.update", "Triage a comment: status (open/replied/closed/spam), assign, tags, read, flag", "PATCH",
           "/api/inbox/{id}", {"id": S, "status": {"type": "string", "enum": ["open", "replied", "closed", "spam"]},
                              "assignee_id": {**S, "description": "teammate id ('' = unassign)"}, "assignee": S,
                              "tags": SA, "add_tags": SA, "remove_tags": SA, "read": B, "flagged": B},
           ("id",), "comments", "write", examples=("close this comment", "assign it to Priya"),
           ui="Community › Close / Assign / Tags (keys e, a)"),
    Action("inbox.moderate", "Hide, unhide, delete or mark spam (on the network where its API allows)", "POST",
           "/api/inbox/{id}/moderate", {"id": S, "action": {"type": "string", "enum": list(inbox.MODERATE_ACTIONS)},
                                        "scope": {"type": "string", "enum": ["network", "local"],
                                                  "description": "local = only HuhbyteAI's copy"}},
           ("id", "action"), "comments", "public", examples=("hide that spam comment",), ui="Community › More › Hide / Delete"),
    Action("inbox.bulk", "Bulk close, reopen, assign, tag, mark spam or read for many comments (ids or a filter)", "POST",
           "/api/inbox/bulk", {"action": {"type": "string", "enum": list(inbox.BULK_ACTIONS)}, "ids": _IDS, "filter": _FILTER,
                               "tags": SA, "assignee_id": S, "assignee": S}, ("action",), "comments", "write",
           examples=("close every comment from last month", "tag all questions as faq"), ui="Community › select › bulk bar"),
    Action("inbox.bulk_moderate", "Bulk hide, unhide, delete or spam on the network (ids or a filter)", "POST",
           "/api/inbox/bulk-moderate", {"action": {"type": "string", "enum": list(inbox.BULK_MODERATE)},
                                        "ids": {**SA, "description": "comment ids (max 100)"},
                                        "filter": _FILTER, "scope": {"type": "string", "enum": ["network", "local"]}},
           ("action",), "comments", "public", ui="Community › select › Hide / Delete"),
    Action("inbox.views", "Your saved inbox views", "GET", "/api/inbox/views", ui="Community › Views"),
    Action("inbox.view_save", "Save (or rename/update with id) an inbox view", "POST", "/api/inbox/views",
           {"id": S, "name": S, "filter": {**O, "description": "inbox.list filters"}}, ("name",), "comments", "write",
           ui="Community › Views › Save view"),
    Action("inbox.view_delete", "Delete a saved inbox view", "DELETE", "/api/inbox/views/{id}", {"id": S}, ("id",),
           "comments", "write", ui="Community › Views › Delete"),
    Action("inbox.capabilities", "What each channel's network lets the inbox do (comments, hide, delete, spam)", "GET",
           "/api/inbox/capabilities", ui="Community › More"),
    Action("contact.list", "List contacts (filters, search, sort; total in X-Total-Count)", "GET", "/api/contacts", _CF,
           examples=("show my superfans", "people who asked a question this week"), ui="Contacts"),
    Action("contact.segments", "Contact segments with counts", "GET", "/api/contact-segments", ui="Contacts › segments"),
    Action("contact.get", "Contact profile with timeline (comments, replies, posts they engaged with)", "GET",
           "/api/contacts/{id}", {"id": S}, ("id",), ui="Contacts › profile"),
    Action("contact.update", "Edit a contact (name, email, notes, tags, assignee)", "PATCH", "/api/contacts/{id}",
           {"id": S, "name": S, "email": S, "notes": S, "tags": SA, "add_tags": SA, "remove_tags": SA, "assignee": S,
            "assignee_id": S}, ("id",), "write", "write", ui="Contacts › profile"),
    Action("contact.bulk", "Bulk tag, untag, assign, unassign or delete contacts (CRM fields only)", "POST",
           "/api/contacts/bulk", {"action": {"type": "string", "enum": ["tag", "untag", "assign", "unassign", "delete"]},
                                  "ids": {**SA, "description": "contact ids or handles (max 500)"}, "tags": SA,
                                  "assignee_id": S, "assignee": S}, ("action", "ids"), "write", "write",
           examples=("tag these people as vip",), ui="Contacts › select › bulk bar"),
    Action("contact.merge", "Merge duplicate contacts into one", "POST", "/api/contacts/merge",
           {"primary": {**S, "description": "contact id or handle to keep"}, "others": SA}, ("primary", "others"),
           "write", "write", ui="Contacts › select › Merge"),
    Action("contact.import", "Import contacts from CSV text (handle,name,email,tags,notes)", "POST", "/api/contacts/import",
           {"csv": {**S, "description": "the CSV file's text, max 1 MB / 5000 rows"}}, ("csv",), "write", "write",
           ui="Contacts › Import CSV"),
    Action("contact.export", "Export contacts as CSV (same filters as contact.list, or ids)", "GET",
           "/api/contacts/export.csv", {**{k: v for k, v in _CF.items() if k not in ("limit", "offset")},
                                        "ids": {**S, "description": "comma-separated ids or handles"}},
           ui="Contacts › Export CSV"),
    Action("contact.erase", "Erase everything HuhbyteAI holds about a person (GDPR); owners/admins only", "POST",
           "/api/contacts/{id}/erase", {"id": S, "confirm": {**S, "description": "type the person's handle"}},
           ("id", "confirm"), "admin", "destructive", ui="Contacts › profile › Erase"),
):
    reg.register(_a)
