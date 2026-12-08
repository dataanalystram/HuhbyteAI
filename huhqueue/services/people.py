"""Contacts v2: the people who comment, as a small CRM (filters, tags, notes, merge, CSV import/export, timeline,
GDPR erase). Rows are built from the comments the caller may see, so a teammate limited to some channels only sees
people (and history) from those channels.
"""
from __future__ import annotations

import csv
import io
import re
from datetime import timedelta

from sqlalchemy import case, func, select

from ..models import KV, Channel, Comment, Contact, Event, User, WebhookDelivery, utcnow
from .community import ERASED_KEY, handle_hash
from .inbox import MAX_IDS, BadInput, Caller, Forbidden, NotFound, _bool, _str, _strs, clean_tags, sentiment_of

SEGMENTS = {
    "superfans": ("Superfans", "3+ comments", lambda c: c["comments"] >= 3),
    "new": ("New", "first comment in the last 7 days", lambda c: (c["first_seen"] or "") >= _iso(utcnow() - timedelta(days=7))),
    "questions": ("Asked a question", "a comment with a question", lambda c: c["questions"] > 0),
    "unanswered": ("Waiting for you", "has an unanswered comment", lambda c: c["open"] > 0),
    "flagged": ("Flagged", "a flagged comment", lambda c: c["flagged"] > 0),
    "assigned": ("Assigned", "assigned to someone", lambda c: bool(c["assignee"] or c["assignee_id"])),
    "critics": ("Critical", "a negative comment in the last 30 days", lambda c: c["negative"] > 0),
    "quiet": ("Gone quiet", "no comment in 30+ days",
              lambda c: bool(c["last_seen"]) and c["last_seen"] < _iso(utcnow() - timedelta(days=30))),
}
SORTS = ("last_seen", "first_seen", "comments", "handle", "open", "likes")
MAX_IMPORT_BYTES = 1_000_000
MAX_IMPORT_ROWS = 5000
EMAIL = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,190}\.[^@\s]{2,}$")
DM_NOTE = ("Direct messages aren't in HuhbyteAI yet: Instagram DMs need Meta's messaging permission and review, and "
           "YouTube has no DMs. Comments and mentions are shown here.")


def _iso(d):
    return d.isoformat() + "Z" if d else None


def clean_handle(v, name: str = "handle") -> str:
    h = _str(v, name, 120).lstrip("@").strip()
    if not h:
        raise BadInput(f"'{name}' is required")
    if any(ch in h for ch in "\r\n\t,"):
        raise BadInput(f"'{name}' can't contain commas or line breaks")
    return h


def _alias_map(s) -> tuple[dict, dict]:
    """(alias handle -> primary handle, primary handle -> Contact)."""
    contacts = {c.handle: c for c in s.scalars(select(Contact))}
    amap = {}
    for c in contacts.values():
        for a in c.aliases or []:
            amap[a] = c.handle
    return amap, contacts


def _comment_scope(caller: Caller, channel_ids: list[str] | None = None):
    conds = [Comment.is_own.is_(False), Comment.author != ""]
    if caller.visible is not None:
        conds.append(Comment.channel_id.in_(sorted(caller.visible) or ["-"]))
    if channel_ids:
        conds.append(Comment.channel_id.in_(channel_ids))
    return conds


def rows(s, caller: Caller, channel_ids: list[str] | None = None) -> list[dict]:
    month = utcnow() - timedelta(days=30)
    agg = s.execute(select(
        Comment.author, func.count(), func.min(Comment.at), func.max(Comment.at),
        func.sum(case((Comment.status == "open", 1), else_=0)), func.sum(case((Comment.flagged.is_(True), 1), else_=0)),
        func.sum(case((Comment.has_question.is_(True), 1), (Comment.text.like("%?%"), 1), else_=0)),
        func.sum(case(((Comment.sentiment == "negative") & (Comment.at >= month), 1), else_=0)),
        func.sum(func.coalesce(Comment.like_count, 0)), func.group_concat(Comment.channel_id.distinct()))
        .where(*_comment_scope(caller, channel_ids)).group_by(Comment.author)).all()
    amap, contacts = _alias_map(s)
    providers = dict(s.execute(select(Channel.id, Channel.provider)).all())
    out: dict[str, dict] = {}
    for author, n, first, last, open_, flagged, questions, negative, likes, chans in agg:
        key = amap.get(author, author)
        r = out.get(key)
        if not r:
            r = out[key] = _blank(key, contacts.get(key))
        r["comments"] += n
        r["open"] += open_ or 0
        r["flagged"] += flagged or 0
        r["questions"] += questions or 0
        r["negative"] += negative or 0
        r["likes"] += likes or 0
        r["_first"] = min([x for x in (r["_first"], first) if x], default=None)
        r["_last"] = max([x for x in (r["_last"], last) if x], default=None)
        r["channel_ids"] = sorted(set(r["channel_ids"]) | {x for x in (chans or "").split(",") if x})
    if caller.visible is None and not channel_ids:   # imported / manual contacts with no comments yet
        for h, c in contacts.items():
            if h not in out:
                out[h] = _blank(h, c)
    for r in out.values():
        r["first_seen"], r["last_seen"] = _iso(r.pop("_first")), _iso(r.pop("_last"))
        r["providers"] = sorted({providers.get(x, "") for x in r["channel_ids"]} - {""})
    return list(out.values())


def _blank(handle: str, c: Contact | None) -> dict:
    return {"id": c.id if c else "", "key": c.id if c else handle, "handle": handle, "name": (c.name if c else "") or handle,
            "email": (c.email or "") if c else "", "notes": (c.notes or "") if c else "", "tags": list(c.tags or []) if c else [],
            "assignee": (c.assignee or "") if c else "", "assignee_id": (c.assignee_id or "") if c else "",
            "aliases": list(c.aliases or []) if c else [], "source": (c.source or "comments") if c else "comments",
            "comments": 0, "open": 0, "flagged": 0, "questions": 0, "negative": 0, "likes": 0, "_first": None, "_last": None,
            "channel_ids": []}


def clean_list_params(p: dict) -> dict:
    f = {"q": _str(p.get("q"), "q", 200).lower(), "segment": _str(p.get("segment"), "segment", 30),
         "tag": _str(p.get("tag"), "tag", 40).lower(), "channel_id": _strs(p.get("channel_id"), "channel_id"),
         "assignee": p.get("assignee"), "has_open": _bool(p.get("has_open"), "has_open"),
         "ids": _strs(p.get("ids"), "ids")}
    if f["assignee"] is not None:
        f["assignee"] = _str(f["assignee"], "assignee", 80)
    if f["segment"] and f["segment"] not in SEGMENTS:
        raise BadInput(f"Unknown segment (use one of {', '.join(SEGMENTS)})")
    for k in ("min_comments", "last_days", "quiet_days", "limit", "offset"):
        v = p.get(k)
        if v in (None, ""):
            f[k] = None
            continue
        if isinstance(v, bool):
            raise BadInput(f"'{k}' must be a whole number")
        try:
            f[k] = int(v)
        except (TypeError, ValueError) as e:
            raise BadInput(f"'{k}' must be a whole number") from e
        if f[k] < 0:
            raise BadInput(f"'{k}' can't be negative")
    sort = _str(p.get("sort"), "sort", 20) or "last_seen"
    desc = sort != "handle"
    if sort.startswith("-"):
        sort, desc = sort[1:], True
    if p.get("dir") not in (None, ""):
        d = _str(p.get("dir"), "dir", 4)
        if d not in ("asc", "desc"):
            raise BadInput("dir must be asc or desc")
        desc = d == "desc"
    if sort not in SORTS:
        raise BadInput(f"sort must be one of {', '.join(SORTS)}")
    f["sort"], f["desc"] = sort, desc
    return f


def query(core, caller: Caller, params: dict) -> tuple[list[dict], int]:
    f = clean_list_params(params or {})
    with core.db.session() as s:
        out = rows(s, caller, f["channel_id"] or None)
    now = utcnow()
    if f["q"]:
        out = [c for c in out if f["q"] in " ".join([c["handle"], c["name"], c["email"], c["notes"], " ".join(c["tags"]),
                                                     " ".join(c["aliases"])]).lower()]
    if f["segment"]:
        out = [c for c in out if SEGMENTS[f["segment"]][2](c)]
    if f["tag"]:
        out = [c for c in out if f["tag"] in c["tags"]]
    if f["assignee"] is not None:
        a = f["assignee"]
        if a == "none":
            out = [c for c in out if not c["assignee"] and not c["assignee_id"]]
        else:
            out = [c for c in out if a in (c["assignee"], c["assignee_id"])]
    if f["has_open"] is not None:
        out = [c for c in out if (c["open"] > 0) == f["has_open"]]
    if f["min_comments"]:
        out = [c for c in out if c["comments"] >= f["min_comments"]]
    if f["last_days"]:
        lo = _iso(now - timedelta(days=f["last_days"]))
        out = [c for c in out if (c["last_seen"] or "") >= lo]
    if f["quiet_days"]:
        lo = _iso(now - timedelta(days=f["quiet_days"]))
        out = [c for c in out if (c["last_seen"] or "") < lo]
    if f["ids"]:
        want = set(f["ids"])
        out = [c for c in out if c["id"] in want or c["handle"] in want]
    keyf = {"handle": lambda c: c["handle"].lower(), "last_seen": lambda c: c["last_seen"] or "",
            "first_seen": lambda c: c["first_seen"] or "", "comments": lambda c: c["comments"],
            "open": lambda c: c["open"], "likes": lambda c: c["likes"]}[f["sort"]]
    out.sort(key=lambda c: c["handle"].lower())
    out.sort(key=keyf, reverse=f["desc"])
    total = len(out)
    off = min(f["offset"] or 0, 1_000_000)
    lim = max(1, min(f["limit"] or 500, 500))
    return out[off:off + lim], total


def segments(core, caller: Caller) -> list[dict]:
    with core.db.session() as s:
        rs = rows(s, caller)
    return [{"id": k, "label": v[0], "rule": v[1], "count": sum(1 for c in rs if v[2](c))} for k, v in SEGMENTS.items()]


def _find(s, caller: Caller, key, cache: dict | None = None) -> tuple[dict, Contact | None]:
    """A contact row by id or handle that the caller may see; else NotFound (missing and hidden look the same).
    Pass `cache` (a dict) when looking up many keys in one request so the rows are aggregated once."""
    if not isinstance(key, str) or not key.strip():
        raise NotFound("Contact not found")
    key = key.strip().lstrip("@")
    c = s.get(Contact, key) or s.scalar(select(Contact).where(Contact.handle == key))
    if not c:
        amap, contacts = _alias_map(s)
        if key in amap:
            c = contacts.get(amap[key])
    handle = c.handle if c else key
    if cache is None:
        cache = {}
    if "by_handle" not in cache:
        cache["by_handle"] = {r["handle"]: r for r in rows(s, caller)}
    row = cache["by_handle"].get(handle)
    if not row:
        raise NotFound("Contact not found")
    return row, c


def _ensure(s, row: dict, c: Contact | None) -> Contact:
    if c:
        return c
    c = Contact(handle=row["handle"], name=row["handle"], source="comments", tags=[], aliases=[])
    s.add(c)
    s.flush()
    return c


def get(core, caller: Caller, key: str) -> dict:
    with core.db.session() as s:
        row, c = _find(s, caller, key)
        handles = [row["handle"], *row["aliases"]]
        chans = {ch.id: ch for ch in s.scalars(select(Channel))}
        mine = list(s.scalars(select(Comment).where(*_comment_scope(caller), Comment.author.in_(handles))
                              .order_by(Comment.at.desc()).limit(500)))
        ext = [x.external_id for x in mine]
        replies: dict = {}
        if ext:
            for r in s.scalars(select(Comment).where(Comment.is_own.is_(True), Comment.parent_external_id.in_(ext))):
                replies.setdefault((r.channel_id, r.parent_external_id), []).append(r)
        timeline, posts = [], {}
        for x in mine:
            ch = chans.get(x.channel_id)
            timeline.append({"type": "mention" if (x.kind or "comment") == "mention" else "comment", "id": x.id,
                             "text": x.text, "at": _iso(x.at), "status": x.status, "channel_id": x.channel_id,
                             "provider": ch.provider if ch else "", "channel_username": ch.username if ch else "",
                             "author": x.author, "media_caption": (x.media_caption or "")[:140],
                             "media_permalink": x.media_permalink, "flagged": bool(x.flagged),
                             "sentiment": x.sentiment or sentiment_of(x.text), "tags": list(x.tags or [])})
            for r in replies.get((x.channel_id, x.external_id), []):
                timeline.append({"type": "reply", "id": r.id, "text": r.text, "at": _iso(r.at), "channel_id": r.channel_id,
                                 "provider": ch.provider if ch else "", "in_reply_to": x.id})
            if x.media_external_id:
                p = posts.setdefault((x.channel_id, x.media_external_id), {
                    "channel_id": x.channel_id, "provider": ch.provider if ch else "", "media_external_id": x.media_external_id,
                    "caption": (x.media_caption or "")[:140], "permalink": x.media_permalink, "comments": 0,
                    "last_at": _iso(x.at)})
                p["comments"] += 1
        timeline.sort(key=lambda e: e["at"] or "", reverse=True)
        sentiments = {k: sum(1 for e in timeline if e.get("sentiment") == k) for k in ("positive", "neutral", "negative")}
        return {**row, "timeline": timeline, "history": [e for e in timeline if e["type"] != "reply"],
                "posts": sorted(posts.values(), key=lambda p: p["last_at"] or "", reverse=True),
                "sentiment": sentiments, "dms": {"available": False, "note": DM_NOTE},
                "created_at": _iso(c.created_at) if c else None, "updated_at": _iso(c.updated_at) if c else None}


def _assignee(s, payload: dict) -> tuple[str, str] | None:
    if "assignee_id" in payload:
        uid = _str(payload["assignee_id"], "assignee_id", 60)
        if not uid:
            return "", ""
        u = s.get(User, uid)
        if not u or u.disabled:
            raise NotFound("Teammate not found")
        return u.id, (u.name or u.email or "")[:60]
    if "assignee" in payload:
        return "", _str(payload["assignee"], "assignee", 60)
    return None


def _out(c: Contact) -> dict:
    return {"id": c.id, "handle": c.handle, "name": c.name, "email": c.email or "", "notes": c.notes or "",
            "tags": c.tags or [], "assignee": c.assignee or "", "assignee_id": c.assignee_id or "", "aliases": c.aliases or []}


def update(core, caller: Caller, key: str, payload: dict) -> dict:
    if not isinstance(payload, dict):
        raise BadInput("Send a JSON object")
    extra = set(payload) - {"name", "email", "notes", "tags", "add_tags", "remove_tags", "assignee", "assignee_id"}
    if extra:
        raise BadInput(f"Unknown field(s): {', '.join(sorted(extra))}")
    vals = {}
    if "name" in payload:
        vals["name"] = _str(payload["name"], "name", 120)
    if "notes" in payload:
        vals["notes"] = _str(payload["notes"], "notes", 4000)
    if "email" in payload:
        e = _str(payload["email"], "email", 254)
        if e and not EMAIL.match(e):
            raise BadInput("That email address doesn't look right")
        vals["email"] = e
    tags = clean_tags(payload["tags"]) if "tags" in payload else None
    add = clean_tags(payload["add_tags"], "add_tags") if "add_tags" in payload else []
    rm = clean_tags(payload["remove_tags"], "remove_tags") if "remove_tags" in payload else []
    with core.db.session() as s:
        row, c = _find(s, caller, key)
        who = _assignee(s, payload)
        c = _ensure(s, row, c)
        for k, v in vals.items():
            setattr(c, k, v or (c.handle if k == "name" else ""))
        if tags is not None:
            c.tags = sorted(set(tags))
        if add or rm:
            c.tags = sorted((set(c.tags or []) | set(add)) - set(rm))
        if who is not None:
            c.assignee_id, c.assignee = (who[0] or None), who[1]
        c.updated_at = utcnow()
        s.flush()
        return _out(c)


def _keys(payload: dict, name: str = "ids") -> list[str]:
    if not isinstance(payload.get(name), list):
        raise BadInput(f"'{name}' must be a list of contact ids or handles")
    ks = _strs(payload[name], name, MAX_IDS)
    if not ks:
        raise BadInput("Pick at least one contact")
    return ks


def _need_editor(caller: Caller, what: str) -> None:
    from ..teams import RANK
    if caller.who is not None and RANK.get(caller.who.role, 0) < RANK["editor"]:
        raise Forbidden(f"Only editors and above can {what}")


def bulk(core, caller: Caller, payload: dict) -> dict:
    if not isinstance(payload, dict):
        raise BadInput("Send a JSON object")
    action = payload.get("action")
    if action not in ("tag", "untag", "assign", "unassign", "delete"):
        raise BadInput("action must be tag, untag, assign, unassign or delete")
    keys = _keys(payload)
    tags = clean_tags(payload.get("tags")) if action in ("tag", "untag") else []
    if action in ("tag", "untag") and not tags:
        raise BadInput("Send tags: a list of tag names")
    if action == "delete":
        _need_editor(caller, "delete contacts")
    with core.db.session() as s:
        found, missing, cache = [], 0, {}
        for k in keys:
            try:
                found.append(_find(s, caller, k, cache))
            except NotFound:
                missing += 1
        if missing:
            raise NotFound(f"{missing} contact(s) not found")
        who = _assignee(s, payload) if action == "assign" else None
        if action == "assign" and (who is None or not (who[0] or who[1])):
            raise BadInput("Send assignee_id (a teammate) or assignee (a name)")
        n = 0
        for row, c in found:
            if action == "delete":
                if c:
                    s.delete(c)
                    n += 1
                continue
            c = _ensure(s, row, c)
            if action == "tag":
                c.tags = sorted(set(c.tags or []) | set(tags))
            elif action == "untag":
                c.tags = sorted(set(c.tags or []) - set(tags))
            elif action == "assign":
                c.assignee_id, c.assignee = (who[0] or None), who[1]
            else:
                c.assignee_id, c.assignee = None, ""
            c.updated_at = utcnow()
            n += 1
    out = {"action": action, "ok": len(found), "changed": n}
    if action == "delete":
        out["note"] = ("Deleted your notes, tags and merges. People who still have comments stay in the list; use Erase "
                       "to remove everything HuhbyteAI holds about someone.")
    return out


def merge(core, caller: Caller, payload: dict) -> dict:
    if not isinstance(payload, dict):
        raise BadInput("Send a JSON object")
    _need_editor(caller, "merge contacts")
    primary = payload.get("primary")
    if not isinstance(primary, str) or not primary.strip():
        raise BadInput("'primary' must be the contact id or handle to keep")
    others = _keys(payload, "others")
    if len(others) > 50:
        raise BadInput("Merge at most 50 contacts at once")
    with core.db.session() as s:
        cache: dict = {}
        prow, pc = _find(s, caller, primary, cache)
        found = []
        for k in others:
            r, c = _find(s, caller, k, cache)
            if r["handle"] == prow["handle"]:
                raise BadInput("A contact can't be merged into itself")
            found.append((r, c))
        pc = _ensure(s, prow, pc)
        aliases, tags = list(pc.aliases or []), set(pc.tags or [])
        notes = [pc.notes] if pc.notes else []
        for r, c in found:
            aliases += [r["handle"], *r["aliases"]]
            tags |= set(r["tags"])
            if r["notes"]:
                notes.append(f"[from @{r['handle']}] {r['notes']}")
            pc.email = pc.email or r["email"]
            if c:
                s.delete(c)
        pc.aliases = sorted(set(aliases) - {pc.handle})
        pc.tags = sorted(tags)
        pc.notes = "\n\n".join(notes)[:4000]
        pc.updated_at = utcnow()
        s.flush()
        return {**_out(pc), "merged": len(found)}


def import_csv(core, caller: Caller, payload: dict) -> dict:
    if not isinstance(payload, dict) or not isinstance(payload.get("csv"), str):
        raise BadInput("Send csv: the file's text (columns handle,name,email,tags,notes)")
    if caller.visible is not None:
        raise Forbidden("Importing contacts needs access to every channel - ask an owner or admin")
    _need_editor(caller, "import contacts")
    text = payload["csv"]
    if len(text.encode()) > MAX_IMPORT_BYTES:
        raise BadInput("That file is over 1 MB - split it into smaller files")
    reader = csv.reader(io.StringIO(text.lstrip("\ufeff")))
    try:
        header = [(x or "").strip().lower() for x in next(reader)]
    except StopIteration:
        header = []
    except csv.Error as e:
        raise BadInput(f"That isn't a readable CSV file ({e})") from e
    if "handle" not in header:
        raise BadInput("The first row must be a header with a 'handle' column (optional: name, email, tags, notes)")
    created = updated = skipped = 0
    errors = []
    with core.db.session() as s:
        existing = {c.handle: c for c in s.scalars(select(Contact))}
        try:
            for i, cells in enumerate(reader, start=2):
                if i - 1 > MAX_IMPORT_ROWS:
                    raise BadInput(f"At most {MAX_IMPORT_ROWS} rows per import")
                if not any(x.strip() for x in cells):
                    continue
                r = dict(zip(header, cells))
                try:
                    h = clean_handle(r.get("handle") or "")
                    email = (r.get("email") or "").strip()
                    if email and not EMAIL.match(email):
                        raise BadInput("email doesn't look right")
                    tags = clean_tags([t for t in re.split(r"[;|,]", r.get("tags") or "") if t.strip()])
                    name, notes = (r.get("name") or "").strip()[:120], (r.get("notes") or "").strip()[:4000]
                except BadInput as e:
                    skipped += 1
                    if len(errors) < 20:
                        errors.append({"row": i, "error": str(e)})
                    continue
                c = existing.get(h)
                if c:
                    c.name, c.email, c.notes = name or c.name, email or c.email, notes or c.notes
                    c.tags = sorted(set(c.tags or []) | set(tags))
                    c.updated_at = utcnow()
                    updated += 1
                else:
                    c = Contact(handle=h, name=name or h, email=email, notes=notes, tags=sorted(set(tags)), aliases=[],
                                source="import")
                    s.add(c)
                    existing[h] = c
                    created += 1
        except csv.Error as e:
            raise BadInput(f"That isn't a readable CSV file ({e})") from e
    return {"created": created, "updated": updated, "skipped": skipped, "errors": errors}


def _cell(v) -> str:
    """Cells a spreadsheet would run as a formula get a leading apostrophe (CSV injection)."""
    v = "" if v is None else str(v)
    return "'" + v if v[:1] in ("=", "+", "-", "@", "\t", "\r") else v


EXPORT_COLS = ("handle", "name", "email", "tags", "notes", "comments", "open", "questions", "likes", "first_seen",
               "last_seen", "providers", "assignee", "aliases")


def export_csv(core, caller: Caller, params: dict) -> str:
    params = {k: v for k, v in (params or {}).items() if k not in ("limit", "offset")}
    out, off = [], 0
    while True:
        page, total = query(core, caller, {**params, "limit": 500, "offset": off})
        out += page
        off += 500
        if off >= total or off >= 50_000:
            break
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(EXPORT_COLS)
    for r in out:
        w.writerow([_cell(";".join(r[k]) if isinstance(r[k], list) else r[k]) for k in EXPORT_COLS])
    return buf.getvalue()


def _redact(v, handles: list[str]):
    """Copy of a JSON value with every '@handle' (and a bare author field) replaced by '@[erased]'."""
    if isinstance(v, dict):
        return {k: ("[erased]" if k in ("author", "username") and isinstance(x, str) and x.lstrip("@") in handles
                    else _redact(x, handles)) for k, x in v.items()}
    if isinstance(v, list):
        return [_redact(x, handles) for x in v]
    if isinstance(v, str):
        for h in handles:
            v = re.sub(rf"@{re.escape(h)}(?![\w.])", "@[erased]", v)
    return v


def erase(core, caller: Caller, key: str, confirm="") -> dict:
    """GDPR erasure: every stored comment by this person (and merged aliases), our local replies to them, the contact
    record and their handle in event messages and webhook delivery logs. A hash of each handle is kept so the next sync doesn't re-import them.
    Content on the networks themselves is not touched (HuhbyteAI can't delete other people's comments there)."""
    if not caller.manager:
        raise Forbidden("Only owners and admins can erase a person's data")
    if caller.visible is not None:
        raise Forbidden("Erasing needs access to every channel - ask an owner or admin")
    with core.db.session() as s:
        row, c = _find(s, caller, key)
        if not isinstance(confirm, str) or confirm.strip().lstrip("@") != row["handle"]:
            raise BadInput(f"Type the handle ({row['handle']}) in 'confirm' to erase this person")
        handles = sorted({row["handle"], *row["aliases"]})
        theirs = list(s.scalars(select(Comment).where(Comment.author.in_(handles), Comment.is_own.is_(False))))
        pairs = {(x.channel_id, x.external_id) for x in theirs}
        ours = [r for r in s.scalars(select(Comment).where(
            Comment.is_own.is_(True), Comment.parent_external_id.in_(sorted({p[1] for p in pairs}) or ["-"])))
            if (r.channel_id, r.parent_external_id) in pairs]
        for x in theirs + ours:
            s.delete(x)
        if c:
            s.delete(c)
        for ev in s.scalars(select(Event).where(Event.message.contains("@"))):
            msg = ev.message
            for h in handles:
                msg = re.sub(rf"@{re.escape(h)}(?![\w.])", "@[erased]", msg)
            if msg != ev.message:
                ev.message = msg
        for d in s.scalars(select(WebhookDelivery).where(WebhookDelivery.event.in_(("comment.received", "mention.received")))):
            red = _redact(d.payload, handles)
            if red != d.payload:
                d.payload = red
        kv = s.get(KV, ERASED_KEY)
        if not kv:
            kv = KV(key=ERASED_KEY, value={"hashes": []})
            s.add(kv)
        kv.value = {"hashes": sorted(set((kv.value or {}).get("hashes", [])) | {handle_hash(h) for h in handles})}
    return {"erased": row["handle"], "handles": len(handles), "comments_deleted": len(theirs), "replies_deleted": len(ours),
            "note": "Removed from HuhbyteAI. Their comments still exist on the networks; delete them there if needed."}
