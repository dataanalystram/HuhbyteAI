"""Community inbox v2: filters, counts, triage, bulk, moderation and saved views over the `comments` table.

Every function takes a `Caller` (the channels the request may see and the teammate behind it) and scopes its queries
to those channels first, so a comment on a hidden channel behaves exactly like a missing one (404). Inputs are
type-checked here (BadInput -> 400), never trusted from the route.
"""
from __future__ import annotations

import json
import re
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import Text, and_, cast, func, or_, select, true

from ..connectors import ConnectorError
from ..models import KV, Channel, Comment, User, utcnow

MAX_IDS = 500
MAX_NETWORK = 100     # network moderation goes one call per comment: keep a bulk call bounded
MAX_TAGS = 20
STATUSES = ("open", "replied", "resolved", "spam")
STATUS_IN = {"open": ("open",), "replied": ("replied",), "resolved": ("resolved",), "closed": ("resolved",),
             "spam": ("spam",), "answered": ("replied", "resolved")}
SENTIMENTS = ("positive", "neutral", "negative")
SORTS = ("newest", "oldest", "likes", "waiting")
KINDS = ("comment", "mention", "all")
BULK_ACTIONS = ("close", "reopen", "assign", "unassign", "tag", "untag", "spam", "not_spam", "mark_read", "mark_unread",
                "flag", "unflag")                      # inbox.bulk: HuhbyteAI's copy only (risk: write)
BULK_MODERATE = ("hide", "unhide", "delete", "spam")   # inbox.bulk_moderate: acts on the network (risk: public)
MODERATE_ACTIONS = ("hide", "unhide", "delete", "spam", "not_spam")
FILTER_KEYS = ("channel_id", "status", "sentiment", "has_question", "start", "end", "assignee", "tag", "kind", "unread",
               "flagged", "q", "author", "media_external_id", "hidden", "sort")
MAX_VIEWS = 50


class BadInput(ValueError):
    pass


class NotFound(KeyError):
    pass


class Forbidden(Exception):
    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class Unsupported(Exception):
    def __init__(self, note: str):
        super().__init__(note)
        self.note = note


@dataclass
class Caller:
    visible: set | None = None      # channel ids the caller may see; None = all
    who: object = None              # teams.Who for a teammate (session or user-bound token), else None (owner/env token)
    key: str = "owner"              # whose saved views

    def sees(self, channel_id: str) -> bool:
        return self.visible is None or channel_id in self.visible

    def role_on(self, channel_id: str) -> str:
        return self.who.channel_role(channel_id) if self.who is not None else "owner"

    def require(self, channel_id: str, need: str, what: str) -> None:
        from ..teams import RANK
        role = self.role_on(channel_id)
        if RANK.get(role, 0) < RANK[need]:
            raise Forbidden(f"Your role on this channel ({role}) can't {what} - ask an {need} or higher")

    @property
    def manager(self) -> bool:
        return self.who is None or bool(getattr(self.who, "manager", False))


# ---------------------------------------------------------------------------------------------- local signals (free)
_POS = set("""love loved lovely great awesome amazing nice thanks thank thx brilliant cool excellent perfect helpful useful
best wow fantastic incredible beautiful clear insightful fire goat legend agree yes good wonderful superb
impressive informative inspiring happy glad""".split())
_NEG = set("""hate hated bad worst awful terrible wrong fake scam misleading clickbait boring trash garbage useless stupid
dumb disappointed disappointing annoying spam liar lies lie broken sucks ugly horrible poor waste angry sad
unfollow nonsense rubbish fraud""".split())
_NEGATORS = {"not", "no", "never", "isn't", "isnt", "dont", "don't", "doesn't", "doesnt", "wasn't", "wasnt", "hardly"}
_POS_EMOJI = set("❤️😍🔥👏🙌💯😊🥰👍💜✨🤩")
_NEG_EMOJI = set("😡🤬👎💩😠🙄🤮")
_WORD = re.compile(r"[a-z']+")


def sentiment_of(text: str) -> str:
    """A tiny lexicon scorer: free, local, explainable. Negation flips the next sentiment word."""
    t = (text or "").lower()
    score, flip = 0, False
    for w in _WORD.findall(t):
        if w in _NEGATORS:
            flip = True
            continue
        v = 1 if w in _POS else -1 if w in _NEG else 0
        if v:
            score += -v if flip else v
            flip = False
    score += sum(1 for ch in text or "" if ch in _POS_EMOJI) - sum(1 for ch in text or "" if ch in _NEG_EMOJI)
    return "positive" if score > 0 else "negative" if score < 0 else "neutral"


def question_in(text: str) -> bool:
    t = (text or "").strip().lower()
    return "?" in t or bool(re.match(r"^(how|what|why|when|where|which|who|can|could|does|do|is|are|will|would)\b", t))


def enrich(c: Comment) -> None:
    c.sentiment = sentiment_of(c.text)
    c.has_question = question_in(c.text)


def backfill(s, limit: int = 2000) -> int:
    """Fill sentiment/has_question for comments synced before these columns existed."""
    rows = list(s.scalars(select(Comment).where(or_(Comment.sentiment.is_(None), Comment.sentiment == "")).limit(limit)))
    for c in rows:
        enrich(c)
    if rows:
        s.flush()
    return len(rows)


# ---------------------------------------------------------------------------------------------- input validation
def _strs(v, name: str, cap: int = MAX_IDS) -> list[str]:
    """A csv string or a JSON list of strings -> list (deduped). Anything else is a 400."""
    if v is None or v == "":
        return []
    if isinstance(v, str):
        out = [x.strip() for x in v.split(",") if x.strip()]
    elif isinstance(v, list):
        if not all(isinstance(x, str) for x in v):
            raise BadInput(f"'{name}' must be a list of strings")
        out = [x.strip() for x in v if x.strip()]
    else:
        raise BadInput(f"'{name}' must be a list of strings")
    out = list(dict.fromkeys(out))
    if len(out) > cap:
        raise BadInput(f"'{name}' takes at most {cap} values")
    return out


def _bool(v, name: str) -> bool | None:
    if v is None or v == "":
        return None
    if isinstance(v, bool):
        return v
    if isinstance(v, str) and v.lower() in ("true", "1", "yes"):
        return True
    if isinstance(v, str) and v.lower() in ("false", "0", "no"):
        return False
    raise BadInput(f"'{name}' must be true or false")


def _str(v, name: str, cap: int) -> str:
    if v is None:
        return ""
    if not isinstance(v, str):
        raise BadInput(f"'{name}' must be a string")
    v = v.strip()
    if len(v) > cap:
        raise BadInput(f"'{name}' is too long (max {cap} characters)")
    return v


def _when(v, name: str, end: bool = False) -> datetime | None:
    v = _str(v, name, 40)
    if not v:
        return None
    try:
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", v):
            d = datetime.strptime(v, "%Y-%m-%d")
            return d + timedelta(days=1) if end else d   # an end date includes that whole day
        d = datetime.fromisoformat(v.replace("Z", "+00:00"))
        if d.tzinfo:
            d = (d - d.utcoffset()).replace(tzinfo=None)
        return d
    except ValueError as e:
        raise BadInput(f"'{name}' must be a date (YYYY-MM-DD) or an ISO date-time") from e


def clean_tags(v, name: str = "tags") -> list[str]:
    if v is not None and not isinstance(v, list):
        raise BadInput(f"'{name}' must be a list of strings")
    tags = _strs(v, name, MAX_TAGS)
    out = []
    for t in tags:
        t = re.sub(r"\s+", " ", t.lower())[:40]
        if not re.fullmatch(r"[\w \-]+", t):
            raise BadInput(f"Tag '{t}' may only use letters, numbers, spaces, '-' and '_'")
        out.append(t)
    return out


def clean_filter(raw: dict) -> dict:
    """Validate and normalise inbox filters (query strings or a JSON object)."""
    if raw is None:
        raw = {}
    if not isinstance(raw, dict):
        raise BadInput("'filter' must be an object")
    f: dict = {}
    f["channel_id"] = _strs(raw.get("channel_id"), "channel_id")
    sts = _strs(raw.get("status"), "status", 10)
    for x in sts:
        if x not in STATUS_IN and x not in ("all",):
            raise BadInput(f"Unknown status '{x}' (use open, replied, closed, spam, answered or all)")
    f["status"] = sts
    sen = _strs(raw.get("sentiment"), "sentiment", 3)
    if any(x not in SENTIMENTS for x in sen):
        raise BadInput("sentiment must be positive, neutral or negative")
    f["sentiment"] = sen
    f["has_question"] = _bool(raw.get("has_question"), "has_question")
    f["unread"] = _bool(raw.get("unread"), "unread")
    f["flagged"] = _bool(raw.get("flagged"), "flagged")
    f["hidden"] = _bool(raw.get("hidden"), "hidden")
    f["start"] = _when(raw.get("start"), "start")
    f["end"] = _when(raw.get("end"), "end", end=True)
    if f["start"] and f["end"] and f["start"] > f["end"]:
        raise BadInput("'start' is after 'end'")
    f["assignee"] = _str(raw.get("assignee"), "assignee", 80)
    f["tag"] = _str(raw.get("tag"), "tag", 40).lower()
    kind = _str(raw.get("kind"), "kind", 10) or "all"
    if kind not in KINDS:
        raise BadInput("kind must be comment, mention or all")
    f["kind"] = kind
    f["q"] = _str(raw.get("q"), "q", 200)
    f["author"] = _str(raw.get("author"), "author", 120)
    f["media_external_id"] = _str(raw.get("media_external_id"), "media_external_id", 200)
    sort = _str(raw.get("sort"), "sort", 10) or "newest"
    if sort not in SORTS:
        raise BadInput("sort must be newest, oldest, likes or waiting")
    f["sort"] = sort
    return f


def filter_to_json(f: dict) -> dict:
    """A cleaned filter back to plain strings (saved views, echoes)."""
    out = {}
    for k in FILTER_KEYS:
        v = f.get(k)
        if v in (None, "", []) or (k == "kind" and v == "all") or (k == "sort" and v == "newest"):
            continue
        if isinstance(v, list):
            v = ",".join(v)
        elif isinstance(v, bool):
            v = "true" if v else "false"
        elif isinstance(v, datetime):
            v = v.strftime("%Y-%m-%dT%H:%M:%S")
        out[k] = v
    return out


def _like(term: str) -> str:
    return "%" + term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


# ---------------------------------------------------------------------------------------------- queries
def base_query(caller: Caller, f: dict, *, with_status: bool = True):
    qry = select(Comment, Channel).join(Channel, Channel.id == Comment.channel_id).where(Comment.is_own.is_(False))
    conds = []
    if caller.visible is not None:
        conds.append(Comment.channel_id.in_(sorted(caller.visible) or ["-"]))
    if f["channel_id"]:
        conds.append(Comment.channel_id.in_(f["channel_id"]))
    if f["kind"] != "all":
        conds.append(func.coalesce(Comment.kind, "comment") == f["kind"])
    if with_status:
        sts = f["status"]
        if "all" in sts:
            pass
        elif sts:
            want = sorted({x for s_ in sts for x in STATUS_IN[s_]})
            conds.append(Comment.status.in_(want))
        else:
            conds.append(Comment.status != "spam")   # spam stays out of every view unless asked for
    if f["sentiment"]:
        conds.append(Comment.sentiment.in_(f["sentiment"]))
    for key, col in (("has_question", Comment.has_question), ("flagged", Comment.flagged), ("hidden", Comment.hidden)):
        if f[key] is not None:
            conds.append(func.coalesce(col, False).is_(f[key]))
    if f["unread"] is True:
        conds.append(Comment.read_at.is_(None))
    elif f["unread"] is False:
        conds.append(Comment.read_at.is_not(None))
    if f["start"]:
        conds.append(Comment.at >= f["start"])
    if f["end"]:
        conds.append(Comment.at < f["end"])
    a = f["assignee"]
    if a == "none":
        conds.append(and_(func.coalesce(Comment.assignee_id, "") == "", func.coalesce(Comment.assignee, "") == ""))
    elif a == "any":
        conds.append(or_(func.coalesce(Comment.assignee_id, "") != "", func.coalesce(Comment.assignee, "") != ""))
    elif a == "me":
        me = getattr(caller.who, "id", None)
        conds.append(Comment.assignee_id == me if me else Comment.id == "-")
    elif a:
        conds.append(or_(Comment.assignee_id == a, Comment.assignee == a))
    if f["tag"]:
        conds.append(cast(Comment.tags, Text).like(_like(json.dumps(f["tag"])), escape="\\"))
    if f["author"]:
        conds.append(Comment.author == f["author"])
    if f["media_external_id"]:
        conds.append(Comment.media_external_id == f["media_external_id"])
    for term in f["q"].split()[:8]:
        pat = _like(term)
        conds.append(or_(Comment.text.ilike(pat, escape="\\"), Comment.author.ilike(pat, escape="\\"),
                         Comment.media_caption.ilike(pat, escape="\\")))
    return qry.where(*conds) if conds else qry


def _order(qry, sort: str):
    if sort == "oldest":
        return qry.order_by(Comment.at.is_(None), Comment.at.asc(), Comment.id)
    if sort == "likes":
        return qry.order_by(func.coalesce(Comment.like_count, 0).desc(), Comment.at.desc(), Comment.id)
    if sort == "waiting":   # open first, the longest-waiting on top
        return qry.order_by((Comment.status != "open"), Comment.at.asc(), Comment.id)
    return qry.order_by(Comment.at.is_(None), Comment.at.desc(), Comment.id)


def serialize(c: Comment, ch: Channel) -> dict:
    from .community import serialize as base
    d = base(c, ch)
    d.update({"tags": list(c.tags or []), "sentiment": c.sentiment or sentiment_of(c.text),
              "has_question": bool(c.has_question) if c.has_question is not None else question_in(c.text),
              "hidden": bool(c.hidden), "unread": c.read_at is None, "assignee_id": c.assignee_id or "",
              "state": "closed" if c.status == "resolved" else c.status})
    return d


def _my_replies(s, rows: list[dict]) -> None:
    ext = [r["external_id"] for r in rows]
    if not ext:
        return
    by: dict = {}
    for c in s.scalars(select(Comment).where(Comment.is_own.is_(True), Comment.parent_external_id.in_(ext))):
        by.setdefault((c.channel_id, c.parent_external_id), []).append({"text": c.text, "at": _iso(c.at)})
    for r in rows:
        r["my_replies"] = by.get((r["channel_id"], r["external_id"]), [])


def _iso(d):
    return d.isoformat() + "Z" if d else None


def list_inbox(core, caller: Caller, raw: dict, limit=50, offset=0) -> dict:
    f = clean_filter(raw)
    try:
        limit, offset = int(limit if limit not in (None, "") else 50), int(offset if offset not in (None, "") else 0)
    except (TypeError, ValueError) as e:
        raise BadInput("limit and offset must be integers") from e
    limit, offset = max(1, min(limit, 200)), max(0, min(offset, 100_000))
    with core.db.session() as s:
        backfill(s)
        qry = base_query(caller, f)
        total = s.scalar(select(func.count()).select_from(qry.subquery()))
        rows = s.execute(_order(qry, f["sort"]).limit(limit).offset(offset)).all()
        items = [serialize(c, ch) for c, ch in rows]
        _my_replies(s, items)
    return {"items": items, "total": total, "limit": limit, "offset": offset,
            "next_offset": offset + limit if offset + limit < total else None, "filter": filter_to_json(f)}


def counts(core, caller: Caller, raw: dict) -> dict:
    """Tab counts (under the channel/kind filter) and per-channel open + unread counts for the sidebar."""
    f = clean_filter({k: raw.get(k) for k in ("channel_id", "kind")} if raw else {})
    with core.db.session() as s:
        backfill(s)
        sub = base_query(caller, f, with_status=False).subquery()
        by_status = dict(s.execute(select(sub.c.status, func.count()).group_by(sub.c.status)).all())
        flagged = s.scalar(select(func.count()).select_from(sub).where(func.coalesce(sub.c.flagged, False).is_(True)
                                                                         , sub.c.status != "spam"))
        assigned = s.scalar(select(func.count()).select_from(sub).where(
            or_(func.coalesce(sub.c.assignee_id, "") != "", func.coalesce(sub.c.assignee, "") != ""), sub.c.status != "spam"))
        unread = s.scalar(select(func.count()).select_from(sub).where(sub.c.read_at.is_(None), sub.c.status != "spam"))
        questions = s.scalar(select(func.count()).select_from(sub).where(
            func.coalesce(sub.c.has_question, False).is_(True), sub.c.status == "open"))
        mine = 0
        if getattr(caller.who, "id", None):
            mine = s.scalar(select(func.count()).select_from(sub).where(sub.c.assignee_id == caller.who.id,
                                                                          sub.c.status == "open"))
        per = {}
        for cid, st, rd, n in s.execute(select(sub.c.channel_id, sub.c.status, sub.c.read_at.is_(None), func.count())
                                        .group_by(sub.c.channel_id, sub.c.status, sub.c.read_at.is_(None))).all():
            p = per.setdefault(cid, {"open": 0, "unread": 0})
            if st == "open":
                p["open"] += n
            if rd and st != "spam":
                p["unread"] += n
    st = {k: by_status.get(k, 0) for k in STATUSES}
    return {"open": st["open"], "replied": st["replied"], "closed": st["resolved"], "spam": st["spam"],
            "answered": st["replied"] + st["resolved"], "all": sum(st.values()) - st["spam"], "flagged": flagged,
            "assigned": assigned, "unread": unread, "questions": questions, "mine": mine, "by_channel": per}


def _load(s, caller: Caller, cid: str) -> tuple[Comment, Channel]:
    if not isinstance(cid, str) or not cid:
        raise NotFound("Comment not found")
    c = s.get(Comment, cid)
    if not c or c.is_own or not caller.sees(c.channel_id):
        raise NotFound("Comment not found")
    return c, s.get(Channel, c.channel_id)


def get_one(core, caller: Caller, cid: str) -> dict:
    with core.db.session() as s:
        c, ch = _load(s, caller, cid)
        top = c.parent_external_id or c.external_id
        thread = []
        for x in s.scalars(select(Comment).where(Comment.channel_id == c.channel_id, or_(
                Comment.external_id == top, Comment.parent_external_id == top)).order_by(Comment.at)):
            thread.append({"id": x.id, "author": x.author, "text": x.text, "at": _iso(x.at), "is_own": bool(x.is_own),
                           "status": x.status, "current": x.id == c.id})
        n = s.scalar(select(func.count()).select_from(Comment).where(
            Comment.author == c.author, Comment.is_own.is_(False),
            Comment.channel_id.in_(sorted(caller.visible) or ["-"]) if caller.visible is not None else true()))
        out = serialize(c, ch)
        out["thread"] = thread
        out["contact"] = {"handle": c.author, "comments": n}
        out["moderation"] = moderation_for(core, ch, c)
        _my_replies(s, [out])
        return out


def _assignee(s, payload: dict) -> tuple[str, str] | None:
    """(assignee_id, display name) from assignee_id (a teammate) or assignee (free text, legacy)."""
    if "assignee_id" in payload:
        uid = _str(payload["assignee_id"], "assignee_id", 60)
        if not uid:
            return "", ""
        u = s.get(User, uid)
        if not u or u.disabled:
            raise NotFound("Teammate not found")
        return u.id, (u.name or u.email or "")[:60]
    if "assignee" in payload:
        name = _str(payload["assignee"], "assignee", 60)
        return "", name
    return None


def update(core, caller: Caller, cid: str, payload: dict) -> dict:
    if not isinstance(payload, dict):
        raise BadInput("Send a JSON object")
    allowed = {"status", "assignee", "assignee_id", "tags", "add_tags", "remove_tags", "read", "flagged"}
    extra = set(payload) - allowed
    if extra:
        raise BadInput(f"Unknown field(s): {', '.join(sorted(extra))}")
    with core.db.session() as s:
        c, ch = _load(s, caller, cid)
        caller.require(c.channel_id, "contributor", "triage comments")
        if "status" in payload:
            st = _str(payload["status"], "status", 10)
            st = "resolved" if st == "closed" else st
            if st not in STATUSES:
                raise BadInput("status must be open, replied, closed or spam")
            _set_status(c, st)
        who = _assignee(s, payload)
        if who is not None:
            c.assignee_id, c.assignee = (who[0] or None), who[1]
        if "tags" in payload:
            c.tags = clean_tags(payload["tags"])
        if "add_tags" in payload:
            c.tags = list(dict.fromkeys([*(c.tags or []), *clean_tags(payload["add_tags"], "add_tags")]))[:MAX_TAGS]
        if "remove_tags" in payload:
            rm = set(clean_tags(payload["remove_tags"], "remove_tags"))
            c.tags = [t for t in c.tags or [] if t not in rm]
        if "read" in payload:
            r = _bool(payload["read"], "read")
            if r is None:
                raise BadInput("'read' must be true or false")
            c.read_at = utcnow() if r else None
        if "flagged" in payload:
            fl = _bool(payload["flagged"], "flagged")
            if fl is None:
                raise BadInput("'flagged' must be true or false")
            c.flagged = fl
        s.flush()
        return serialize(c, ch)


def _set_status(c: Comment, st: str) -> None:
    c.status = st
    c.closed_at = utcnow() if st == "resolved" else None


# ---------------------------------------------------------------------------------------------- moderation
def moderation_for(core, ch: Channel, c: Comment | None = None) -> dict:
    """What the network's official API lets us do with a comment on this channel."""
    conn = core.connectors.get(ch.provider) if ch else None
    caps = dict(getattr(conn, "moderation", None) or {}) if conn else {}
    out = {"hide": bool(caps.get("hide")), "delete": bool(caps.get("delete")), "spam": bool(caps.get("spam")),
           "note": caps.get("note") or (f"{getattr(conn, 'name', ch.provider) if conn else ch.provider}'s API doesn't let "
                                         "HuhbyteAI hide or delete comments. Changes here stay in your inbox.")}
    if c is not None and ((c.kind or "comment") == "mention" or (c.external_id or "").startswith(("local-", "tag-"))):
        out.update(hide=False, delete=False, spam=False,
                   note="This is a post that tagged you, not a comment on your media, so only your inbox copy can change.")
    return out


def _network(core, ch: Channel, c: Comment, action: str) -> None:
    conn = core.connector(ch.provider)
    auth = core.channel_auth(ch)
    if action in ("hide", "unhide"):
        conn.hide_comment(auth, c.external_id, action == "hide")
    elif action == "delete":
        conn.delete_comment(auth, c.external_id)
    elif action == "spam":
        conn.spam_comment(auth, c.external_id)


def moderate(core, caller: Caller, cid: str, action: str, scope: str = "network") -> dict:
    """hide | unhide | delete | spam | not_spam. scope='network' acts on the network when its API allows it and answers
    409 (Unsupported) when it doesn't; scope='local' only changes HuhbyteAI's copy (hide/delete become 'remove from inbox')."""
    if not isinstance(action, str) or action not in MODERATE_ACTIONS:
        raise BadInput(f"action must be one of {', '.join(MODERATE_ACTIONS)}")
    if scope not in ("network", "local"):
        raise BadInput("scope must be network or local")
    with core.db.session() as s:
        c, ch = _load(s, caller, cid)
        caller.require(c.channel_id, "editor" if scope == "network" and action != "not_spam" else "contributor",
                       "moderate comments")
        caps = moderation_for(core, ch, c)
        network = "local_only"
        if scope == "network" and action in ("hide", "unhide", "delete", "spam"):
            key = "hide" if action == "unhide" else action
            if caps.get(key):
                _network(core, ch, c, action)
                network = "applied"
            elif action != "spam":
                raise Unsupported(caps["note"])
        if action in ("hide", "unhide"):
            c.hidden = action == "hide"
        elif action == "spam":
            _set_status(c, "spam")
            if network == "applied":
                c.hidden = True
        elif action == "not_spam":
            _set_status(c, "open")
        out = {"id": c.id, "action": action, "network": network,
               "note": "" if network == "applied" else (caps["note"] if action != "not_spam" else "")}
        if action == "delete":
            s.delete(c)
            out["deleted"] = True
        else:
            out["comment"] = serialize(c, ch)
        return out


# ---------------------------------------------------------------------------------------------- bulk
def _bulk_ids(core, caller: Caller, payload: dict, cap: int = MAX_IDS) -> tuple[list[str], int]:
    if "ids" in payload and payload.get("filter") is not None:
        raise BadInput("Send either ids or filter, not both")
    if "ids" in payload:
        if not isinstance(payload["ids"], list):
            raise BadInput("'ids' must be a list of comment ids")
        ids = _strs(payload["ids"], "ids", cap)
        if not ids:
            raise BadInput("Pick at least one comment")
        return ids, 0
    if payload.get("filter") is None:
        raise BadInput("Send ids (a list) or filter (an object) for 'select all matching'")
    f = clean_filter(payload["filter"])
    with core.db.session() as s:
        qry = base_query(caller, f).with_only_columns(Comment.id)
        total = s.scalar(select(func.count()).select_from(qry.subquery()))
        ids = list(s.scalars(_order(qry, f["sort"]).limit(cap)))
    return ids, max(0, total - len(ids))


def bulk(core, caller: Caller, payload: dict, moderation: bool = False) -> dict:
    if not isinstance(payload, dict):
        raise BadInput("Send a JSON object")
    action = payload.get("action")
    allowed = BULK_MODERATE if moderation else BULK_ACTIONS
    if not isinstance(action, str) or action not in allowed:
        raise BadInput(f"action must be one of {', '.join(allowed)}")
    ids, remaining = _bulk_ids(core, caller, payload, MAX_NETWORK if moderation else MAX_IDS)
    tags = clean_tags(payload.get("tags"), "tags") if action in ("tag", "untag") else []
    if action in ("tag", "untag") and not tags:
        raise BadInput("Send tags: a list of tag names")
    scope = payload.get("scope", "network")
    if scope not in ("network", "local"):
        raise BadInput("scope must be network or local")
    with core.db.session() as s:
        rows = {c.id: c for c in s.scalars(select(Comment).where(Comment.id.in_(ids), Comment.is_own.is_(False)))}
        missing = [i for i in ids if i not in rows or not caller.sees(rows[i].channel_id)]
        if missing:
            raise NotFound(f"{len(missing)} comment(s) not found")
        need = "editor" if moderation and scope == "network" else "contributor"
        for cid in {c.channel_id for c in rows.values()}:
            caller.require(cid, need, "do that on every selected comment")
        who = _assignee(s, payload) if action == "assign" else None
        if action == "assign" and (who is None or not (who[0] or who[1])):
            raise BadInput("Send assignee_id (a teammate) or assignee (a name)")
        if not moderation:
            for c in rows.values():
                if action == "spam":
                    _set_status(c, "spam")
                elif action == "close":
                    _set_status(c, "resolved")
                elif action == "reopen":
                    _set_status(c, "open")
                elif action == "assign":
                    c.assignee_id, c.assignee = (who[0] or None), who[1]
                elif action == "unassign":
                    c.assignee_id, c.assignee = None, ""
                elif action == "tag":
                    c.tags = list(dict.fromkeys([*(c.tags or []), *tags]))[:MAX_TAGS]
                elif action == "untag":
                    c.tags = [t for t in c.tags or [] if t not in set(tags)]
                elif action == "not_spam":
                    _set_status(c, "open")
                elif action == "mark_read":
                    c.read_at = c.read_at or utcnow()
                elif action == "mark_unread":
                    c.read_at = None
                elif action == "flag":
                    c.flagged = True
                elif action == "unflag":
                    c.flagged = False
            return {"action": action, "ok": len(rows), "failed": 0, "remaining": remaining,
                    "results": [{"id": i, "ok": True} for i in ids]}
    # network-touching actions go one by one; a failure on one is reported and the rest carry on
    results = []
    for cid in ids:
        try:
            r = moderate(core, caller, cid, action, scope)
            results.append({"id": cid, "ok": True, "network": r["network"], "note": r["note"]})
        except Unsupported as e:
            results.append({"id": cid, "ok": False, "error": e.note, "code": "moderation_unsupported"})
        except (ConnectorError, NotFound) as e:
            results.append({"id": cid, "ok": False, "error": getattr(e, "message", None) or str(e).strip("'")})
    ok = sum(r["ok"] for r in results)
    return {"action": action, "ok": ok, "failed": len(results) - ok, "remaining": remaining, "results": results}


# ---------------------------------------------------------------------------------------------- saved views
def _views_key(caller: Caller) -> str:
    return f"inbox:views:{caller.key}"


def views(core, caller: Caller) -> list[dict]:
    with core.db.session() as s:
        row = s.get(KV, _views_key(caller))
        return list((row.value or {}).get("items", [])) if row else []


def view_save(core, caller: Caller, payload: dict) -> dict:
    if not isinstance(payload, dict):
        raise BadInput("Send a JSON object")
    name = _str(payload.get("name"), "name", 60)
    if not name:
        raise BadInput("Give the view a name")
    f = filter_to_json(clean_filter(payload.get("filter") if payload.get("filter") is not None else {}))
    vid = payload.get("id")
    if vid is not None and not isinstance(vid, str):
        raise BadInput("'id' must be a string")
    with core.db.session() as s:
        row = s.get(KV, _views_key(caller))
        if not row:
            row = KV(key=_views_key(caller), value={"items": []})
            s.add(row)
        items = list((row.value or {}).get("items", []))
        if vid:
            hit = next((v for v in items if v["id"] == vid), None)
            if not hit:
                raise NotFound("Saved view not found")
            hit.update(name=name, filter=f)
            out = hit
        else:
            if len(items) >= MAX_VIEWS:
                raise BadInput(f"You can keep up to {MAX_VIEWS} saved views - delete one first")
            out = {"id": "vw_" + secrets.token_hex(4), "name": name, "filter": f}
            items.append(out)
        row.value = {"items": items}
        return out


def view_delete(core, caller: Caller, vid: str) -> dict:
    with core.db.session() as s:
        row = s.get(KV, _views_key(caller))
        items = list((row.value or {}).get("items", [])) if row else []
        if not any(v["id"] == vid for v in items):
            raise NotFound("Saved view not found")
        row.value = {"items": [v for v in items if v["id"] != vid]}
    return {"ok": True, "id": vid}


def capabilities(core, caller: Caller) -> list[dict]:
    with core.db.session() as s:
        out = []
        for ch in s.scalars(select(Channel).order_by(Channel.provider, Channel.username)):
            if not caller.sees(ch.id):
                continue
            conn = core.connectors.get(ch.provider)
            out.append({"channel_id": ch.id, "provider": ch.provider, "username": ch.username,
                        "comments": bool(conn and conn.capabilities.get("comments")),
                        "comments_note": (conn.capabilities.get("comments_note") if conn else "") or "",
                        **moderation_for(core, ch)})
        return out
