"""Notification centre: the bell's list, unread summary, mark one / some / all read, and per-teammate preferences.

  GET  /api/notifications                 newest first; filters unread, kind, before (id cursor), limit (<= 100)
  GET  /api/notifications/summary         unread count, unread per kind, newest id (cheap; the bell polls it)
  POST /api/notifications/read            mark all read, or only `ids` (<= 500) / one `kind`
  POST /api/notifications/{id}/read       mark one read (404 when it isn't yours to see)
  GET  /api/notifications/prefs           per kind: show in the bell (in_app) and email me (email)
  PUT  /api/notifications/prefs           change them (only the kinds sent are changed)

Who sees what: broadcast events (user_id NULL) go to everyone who can see their channel; personal ones only to that
teammate. Broadcast read state is per teammate: a watermark set by "mark all" plus one row per single read.
"""
from __future__ import annotations

from fastapi import Body, FastAPI, HTTPException, Request
from sqlalchemy import func, or_, select

from .. import actions as reg
from ..actions import B, I, O, S, Action
from ..models import KV, Channel, Event, NotificationRead
from ..services import posts as posts_svc
from ..services.notify_prefs import kinds, load_prefs

MAX_IDS = 500
SCAN = 400                 # events scanned per request (newest first); the bell never needs more

TITLES = {
    ("approval", "requested"): "Approval requested", ("approval", "approved"): "Post approved",
    ("approval", "rejected"): "Changes requested", ("team", "accepted"): "Invite accepted",
    "sent": "Post published", "failed": "Post failed", "reconnect": "Channel needs reconnecting",
    "comment": "New comment", "mention": "You were mentioned", "approval": "Approval", "team": "Team",
    "report": "Report ready", "empty_queue": "Queue is empty", "daily_recap": "Daily recap", "security": "Security",
    "rate_guard": "Held by daily limit", "duplicate": "Duplicate blocked", "automation": "Automation", "notify": "Ready to finish",
}


def title_of(e: Event) -> str:
    return TITLES.get((e.kind, getattr(e, "sub", "") or "")) or TITLES.get(e.kind) or (e.kind or "Notice").replace("_", " ").capitalize()


def link_of(e: Event) -> str:
    """Where clicking the notification goes (a hash route of the SPA)."""
    k = e.kind
    if k == "team" or k == "security":
        return "#/settings?section=" + ("team" if k == "team" else "security")
    if k == "reconnect" and e.channel_id:
        return f"#/channel/{e.channel_id}?tab=overview"
    if e.target_id:
        return f"#/queue?post={e.target_id}"
    if k in ("comment", "mention") and e.channel_id:
        return f"#/channel/{e.channel_id}?tab=community"
    if k == "comment":
        return "#/community"
    if k == "empty_queue" and e.channel_id:
        return f"#/queue/{e.channel_id}"
    if k == "report":
        return "#/insights?view=reports"
    if e.channel_id:
        return f"#/channel/{e.channel_id}"
    return "#/home"


def user_key(who) -> str:
    return who.id if who else "_owner"


class Reader:
    """What one caller can see, and whether they have read it."""

    def __init__(self, s, who):
        self.s, self.who, self.key = s, who, user_key(who)
        self.vis = {c for (c,) in s.execute(select(Channel.id)) if who.channel_role(c) != "none"} if who and who.restricted() else None
        row = s.get(KV, f"notif_seen:{who.id}") if who else None
        self.seen = int((row.value or {}).get("id", 0)) if row else 0
        self.prefs = load_prefs(s, self.key)
        self._reads: set[int] | None = None

    def query(self):
        mine = or_(Event.user_id.is_(None), Event.user_id == (self.who.id if self.who else ""))
        return select(Event).where(Event.notify.is_(True), mine)

    def visible(self, e: Event) -> bool:
        if self.vis is not None and e.channel_id and e.channel_id not in self.vis:
            return False
        p = self.prefs.get(e.kind)
        return not (p and not p["in_app"])

    def reads(self) -> set[int]:
        if self._reads is None:
            self._reads = {i for (i,) in self.s.execute(select(NotificationRead.event_id).where(
                NotificationRead.user_key == self.key, NotificationRead.event_id > self.seen))}
        return self._reads

    def is_read(self, e: Event) -> bool:
        if e.user_id or not self.who:
            return bool(e.read)
        return e.id <= self.seen or e.id in self.reads()

    def mark(self, e: Event) -> None:
        if e.user_id or not self.who:
            e.read = True
        elif not self.is_read(e):
            self.s.add(NotificationRead(user_key=self.key, event_id=e.id))
            self.reads().add(e.id)

    def scan(self, limit: int = SCAN, before: int | None = None):
        q = self.query()
        if before:
            q = q.where(Event.id < before)
        for e in self.s.scalars(q.order_by(Event.id.desc()).limit(limit)):
            if self.visible(e):
                yield e


def as_dict(e: Event, read: bool) -> dict:
    return {"id": e.id, "at": posts_svc.iso(e.at), "level": e.level, "kind": e.kind, "sub": getattr(e, "sub", "") or "",
            "title": title_of(e), "message": e.message, "target_id": e.target_id, "channel_id": e.channel_id,
            "link": link_of(e), "read": read, "personal": bool(e.user_id)}


def _int_ids(raw) -> list[int]:
    if not isinstance(raw, list) or not raw:
        raise HTTPException(400, "'ids' must be a non-empty list of notification ids")
    if any(isinstance(x, bool) or not isinstance(x, int) for x in raw):
        raise HTTPException(400, "Every notification id must be an integer")
    if len(raw) > MAX_IDS:
        raise HTTPException(400, f"At most {MAX_IDS} ids")
    return list(dict.fromkeys(raw))


def add_notification_routes(app: FastAPI, core) -> None:
    def who_of(request: Request):
        return getattr(request.state, "user", None)

    @app.get("/api/notifications", tags=["notifications"])
    def notifications(request: Request, unread: bool = False, kind: str = "", before: int | None = None, limit: int = 50):
        """The bell: broadcast events plus the ones addressed to you, newest first. Read state is per teammate."""
        limit = max(1, min(int(limit), 100))
        want = {k.strip() for k in kind.split(",") if k.strip()}
        with core.db.session() as s:
            r = Reader(s, who_of(request))
            out = []
            for e in r.scan(before=before):
                if want and e.kind not in want:
                    continue
                read = r.is_read(e)
                if unread and read:
                    continue
                out.append(as_dict(e, read))
                if len(out) >= limit:
                    break
            return out

    @app.get("/api/notifications/summary", tags=["notifications"])
    def notifications_summary(request: Request):
        with core.db.session() as s:
            r = Reader(s, who_of(request))
            by: dict[str, int] = {}
            latest = 0
            for e in r.scan():
                latest = max(latest, e.id)
                if not r.is_read(e):
                    by[e.kind] = by.get(e.kind, 0) + 1
            return {"unread": sum(by.values()), "by_kind": by, "latest_id": latest}

    @app.post("/api/notifications/read", tags=["notifications"])
    def notifications_read(request: Request, payload: dict | None = Body(default=None)):
        """Mark everything read (no body), only some `ids`, or one `kind`."""
        payload = payload if payload is not None else {}
        if not isinstance(payload, dict):
            raise HTTPException(400, "Send a JSON object")
        ids = _int_ids(payload["ids"]) if "ids" in payload else None
        kind = payload.get("kind", "")
        if not isinstance(kind, str):
            raise HTTPException(400, "'kind' must be a string")
        who = who_of(request)
        with core.db.session() as s:
            r = Reader(s, who)
            n = 0
            if ids is None and not kind:
                for e in s.scalars(r.query().where(Event.read.is_(False), Event.user_id.is_not(None) if who else Event.id > 0)):
                    if e.user_id or not who:
                        e.read = True
                        n += 1
                if who:
                    top = s.scalar(select(func.max(Event.id)).where(Event.notify.is_(True))) or 0
                    s.merge(KV(key=f"notif_seen:{who.id}", value={"id": int(top)}))
                    s.query(NotificationRead).filter(NotificationRead.user_key == r.key).delete()
            else:
                q = r.query()
                if ids is not None:
                    q = q.where(Event.id.in_(ids))   # ids you can't see simply match nothing
                if kind:
                    q = q.where(Event.kind == kind)
                for e in s.scalars(q.order_by(Event.id.desc()).limit(MAX_IDS if ids is not None else SCAN)):
                    if r.visible(e) and not r.is_read(e):
                        r.mark(e)
                        n += 1
            s.flush()
            r2 = Reader(s, who)
            unread = sum(1 for e in r2.scan() if not r2.is_read(e))
        return {"ok": True, "marked": n, "unread": unread}

    @app.post("/api/notifications/{nid}/read", tags=["notifications"])
    def notification_read_one(nid: str, request: Request):
        try:
            eid = int(nid)
        except ValueError:
            raise HTTPException(400, "Notification ids are integers") from None
        with core.db.session() as s:
            r = Reader(s, who_of(request))
            e = s.scalar(r.query().where(Event.id == eid))
            if not e or (r.vis is not None and e.channel_id and e.channel_id not in r.vis):
                raise HTTPException(404, "Notification not found")
            r.mark(e)
            s.flush()
            return as_dict(e, True)

    @app.get("/api/notifications/prefs", tags=["notifications"])
    def notification_prefs(request: Request):
        with core.db.session() as s:
            return {"kinds": kinds(), "prefs": load_prefs(s, user_key(who_of(request)))}

    @app.put("/api/notifications/prefs", tags=["notifications"])
    def notification_prefs_put(request: Request, payload: dict = Body(...)):
        prefs = payload.get("prefs") if isinstance(payload, dict) else None
        if not isinstance(prefs, dict) or not prefs:
            raise HTTPException(400, "Send {prefs: {kind: {in_app: bool, email: bool}}}")
        known = kinds()
        for k, v in prefs.items():
            if k not in known:
                raise HTTPException(400, f"Unknown notification kind '{k}'")
            if not isinstance(v, dict) or any(f not in ("in_app", "email") or not isinstance(x, bool) for f, x in v.items()):
                raise HTTPException(400, f"'{k}' must be {{in_app: bool, email: bool}}")
        key = user_key(who_of(request))
        with core.db.session() as s:
            cur = load_prefs(s, key)
            for k, v in prefs.items():
                cur[k] = {**cur[k], **v}
            s.merge(KV(key=f"notif_prefs:{key}", value=cur))
        return {"kinds": known, "prefs": cur}


for _a in (
    Action("notifications.list", "List notifications (newest first; filter unread, kind, page with before)", "GET",
           "/api/notifications", {"unread": B, "kind": {**S, "description": "comma-separated kinds, e.g. failed,approval"},
                                  "before": {**I, "description": "only ids below this (next page)"}, "limit": I},
           group="notifications", ui="Header bell"),
    Action("notifications.summary", "Unread notification count, per kind", "GET", "/api/notifications/summary",
           group="notifications", ui="Header bell badge"),
    Action("notifications.read_all", "Mark notifications read (all, some ids, or one kind)", "POST", "/api/notifications/read",
           {"ids": {"type": "array", "items": {"type": "integer"}, "description": f"at most {MAX_IDS}; omit for all"},
            "kind": {**S, "description": "only this kind"}}, scope="write", risk="write", group="notifications",
           ui="Header bell › Mark all read"),
    Action("notifications.read", "Mark one notification read", "POST", "/api/notifications/{id}/read", {"id": I}, ("id",),
           scope="write", risk="write", group="notifications", ui="Header bell › item"),
    Action("notifications.prefs_get", "My notification preferences (bell / email per kind)", "GET", "/api/notifications/prefs",
           group="notifications", ui="Header bell › Preferences"),
    Action("notifications.prefs_set", "Change my notification preferences", "PUT", "/api/notifications/prefs",
           {"prefs": {**O, "description": "{kind: {in_app: bool, email: bool}}, e.g. {sent: {in_app: false}}"}}, ("prefs",),
           scope="write", risk="write", group="notifications", ui="Header bell › Preferences"),
):
    reg.register(_a)
