"""Settings › Team (members, roles, the per-channel access matrix, invites) and Settings › Security (2FA, sessions).

Every route is in the action registry; all of them are `secret` (UI only - never MCP, the palette or the LLM),
except the read-only teammate directory used for @mentions.
"""
from __future__ import annotations

import json
import re
from datetime import datetime

from fastapi import Body, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, Response
from sqlalchemy import select

from .. import actions as reg
from .. import teams
from ..actions import B, O, S, SA, Action
from ..models import Channel, User, UserSession
from ..security import CSRF_COOKIE, SESSION_COOKIE, verify_password

MAX_EXPORT_ROWS = 20000
EMAIL_SPLIT = re.compile(r"[\s,;]+")


def _err(status: int, message: str, **extra) -> JSONResponse:
    return JSONResponse({"detail": {"message": message, **extra}}, status_code=status)


def add_team_routes(app: FastAPI, core, auth, set_session) -> None:
    def me(request: Request) -> teams.Who:
        who = getattr(request.state, "user", None)
        if not who or getattr(request.state, "via", None) != "session":
            raise HTTPException(403, "Team and security settings can only be changed by a person in the web UI")
        return who

    def _base(request: Request) -> str:
        origin = request.headers.get("origin") or ""
        return origin.rstrip("/") if origin.startswith("http") else str(request.base_url).rstrip("/")

    @app.exception_handler(teams.TeamError)
    async def _team_error(_, e: teams.TeamError):
        return _err(e.status, str(e))

    # ------------------------------------------------------------------ team (owners + admins)
    @app.get("/api/team", tags=["team"])
    def team_get(request: Request):
        who = me(request)
        with core.db.session() as s:
            members = [teams.member_dict(u) for u in s.scalars(select(User).order_by(User.created_at))]
            chans = [{"id": c.id, "provider": c.provider, "username": c.username, "avatar_url": c.avatar_url}
                     for c in s.scalars(select(Channel).order_by(Channel.created_at))]
        return {"members": members, "channels": chans,
                "roles": [{"id": r, "label": teams.ROLE_LABELS[r], "can": teams.ROLE_CAN[r]} for r in teams.ROLES],
                "cells": list(teams.CELL_VALUES), "me": who.to_dict(), "smtp": bool(teams.smtp_config())}

    @app.post("/api/team/invites", tags=["team"])
    def team_invite(request: Request, payload: dict = Body(...)):
        who = me(request)
        with core.db.session() as s:
            u, raw = teams.invite(s, who, payload.get("email", ""), payload.get("name", ""), payload.get("role", "contributor"),
                                  payload.get("channel_access") or {})
            out = teams.member_dict(u)
        link = f"{_base(request)}/#/invite/{raw}"
        sent, err = (False, "")
        if payload.get("send_email", True) and out["email"]:
            sent, err = teams.send_invite_email(out["email"], link, who.name, out["role"])
        return {"member": out, "invite_url": link, "token": raw, "emailed": sent, "email_error": err,
                "note": "Emailed." if sent else "Copy the link and send it yourself - it works once and expires in 7 days."}

    @app.post("/api/team/invites/{uid}/resend", tags=["team"])
    def team_invite_resend(uid: str, request: Request):
        who = me(request)
        with core.db.session() as s:
            u = s.get(User, uid)
            if not u or u.accepted_at:
                raise teams.TeamError("No pending invite for that person", 404)
            live = {c for (c,) in s.execute(select(Channel.id))}   # a channel removed since the invite is dropped
            access = {k: v for k, v in (u.channel_access or {}).items() if k in live}
            u2, raw = teams.invite(s, who, u.email, u.name, u.role, access)
            out = teams.member_dict(u2)
        link = f"{_base(request)}/#/invite/{raw}"
        sent, err = teams.send_invite_email(out["email"], link, who.name, out["role"]) if out["email"] else (False, "")
        return {"member": out, "invite_url": link, "token": raw, "emailed": sent, "email_error": err}

    @app.patch("/api/team/members/{uid}", tags=["team"])
    def team_member_update(uid: str, request: Request, payload: dict = Body(...)):
        who = me(request)
        with core.db.session() as s:
            return teams.member_dict(teams.update_member(s, who, uid, payload))

    @app.delete("/api/team/members/{uid}", tags=["team"])
    def team_member_remove(uid: str, request: Request):
        who = me(request)
        with core.db.session() as s:
            teams.remove_member(s, who, uid)
        return {"ok": True}

    @app.post("/api/team/members/{uid}/reset-2fa", tags=["team"])
    def team_member_reset_2fa(uid: str, request: Request):
        who = me(request)
        with core.db.session() as s:
            u = s.get(User, uid)
            if not u:
                raise teams.TeamError("Member not found", 404)
            teams._may_touch(who, u)
            teams.totp_disable(s, uid)
            teams.revoke_sessions(s, uid)
            teams.notify_user(s, uid, f"{who.name} turned off two-factor sign-in for you - set it up again in Settings › Security",
                              kind="security", level="warning")
        return {"ok": True}

    @app.post("/api/team/invites/bulk", tags=["team"])
    def team_invite_bulk(request: Request, payload: dict = Body(...)):
        """Invite several people at once: 'emails' as a list or pasted text (commas, spaces or new lines)."""
        who = me(request)
        raw = payload.get("emails")
        if isinstance(raw, str):
            raw = [x for x in EMAIL_SPLIT.split(raw) if x]
        if not isinstance(raw, list) or not raw or any(not isinstance(x, str) for x in raw):
            raise teams.TeamError("Send 'emails' as a list of addresses (or pasted text)")
        emails = list(dict.fromkeys(x.strip().lower() for x in raw if x.strip()))
        if len(emails) > teams.MAX_BULK:
            raise teams.TeamError(f"At most {teams.MAX_BULK} addresses per request")
        role = payload.get("role", "contributor")
        if not isinstance(role, str) or role not in teams.ROLES:
            raise teams.TeamError("'role' must be one of: " + ", ".join(teams.ROLES))
        send = payload.get("send_email", True)
        if not isinstance(send, bool):
            raise teams.TeamError("'send_email' must be true or false")
        with core.db.session() as s:
            teams._may_assign(who, role)
            access = teams.clean_access(s, payload.get("channel_access"))
        results = []
        for email in emails:
            row = {"email": email, "ok": True}
            if not teams.valid_email(email):
                row.update(ok=False, error="Not a valid email address")
                results.append(row)
                continue
            try:
                with core.db.session() as s:
                    u, tok = teams.invite(s, who, email, "", role, access)
                    row["member"] = teams.member_dict(u)
                row["invite_url"] = f"{_base(request)}/#/invite/{tok}"
                if send:
                    teams.email_later(email, f"{who.name} invited you to HuhbyteAI",
                                      f"{who.name} invited you to join HuhbyteAI as {role}.\n\nAccept the invite (valid 7 days):\n{row['invite_url']}\n")
            except teams.TeamError as e:
                row.update(ok=False, error=str(e))
            results.append(row)
        ok = sum(1 for r in results if r["ok"])
        return {"ok": ok == len(results), "count": ok, "failed": len(results) - ok, "results": results,
                "emailed": bool(send and teams.smtp_config())}

    @app.post("/api/team/members/bulk", tags=["team"])
    def team_members_bulk(request: Request, payload: dict = Body(...)):
        """One change for many teammates: action = role (with 'role'), remove, disable or enable."""
        who = me(request)
        ids = teams.ids_arg(payload.get("ids"))
        action = payload.get("action")
        if action not in ("role", "remove", "disable", "enable"):
            raise teams.TeamError("'action' must be one of: role, remove, disable, enable")
        role = payload.get("role")
        if action == "role" and (not isinstance(role, str) or role not in teams.ROLES):
            raise teams.TeamError("'role' must be one of: " + ", ".join(teams.ROLES))
        with core.db.session() as s:
            found = {u for (u,) in s.execute(select(User.id).where(User.id.in_(ids)))}
        if len(found) != len(ids):
            raise teams.TeamError("Member not found", 404)
        results = []
        for uid in ids:
            row = {"id": uid, "ok": True}
            try:
                with core.db.session() as s:
                    if action == "remove":
                        teams.remove_member(s, who, uid)
                    elif action == "role":
                        teams.update_member(s, who, uid, {"role": role})
                    else:
                        teams.update_member(s, who, uid, {"disabled": action == "disable"})
            except teams.TeamError as e:
                row.update(ok=False, error=str(e))
            results.append(row)
        ok = sum(1 for r in results if r["ok"])
        return {"ok": ok == len(results), "count": ok, "failed": len(results) - ok, "results": results}

    @app.post("/api/team/access/bulk", tags=["team"])
    def team_access_bulk(request: Request, payload: dict = Body(...)):
        """Bulk edit the per-channel access matrix (a selected row, column or block of cells)."""
        who = me(request)
        with core.db.session() as s:
            results = teams.set_cells(s, who, payload.get("cells"))
        ok = sum(1 for r in results if r["ok"])
        return {"ok": ok == len(results), "count": ok, "failed": len(results) - ok, "results": results}

    @app.post("/api/team/transfer-ownership", tags=["team"])
    def team_transfer(request: Request, payload: dict = Body(...)):
        """Hand the workspace to another teammate: they become an owner, you become an admin. Needs your password or 2FA code."""
        who = me(request)
        uid = payload.get("user_id")
        if not isinstance(uid, str) or not uid:
            raise teams.TeamError("Send the new owner as 'user_id'")
        with core.db.session() as s:
            _reauth(s, who, payload)
            u = teams.transfer_ownership(s, who, uid)
            teams.notify_user(s, u.id, f"{who.name} made you the owner of this HuhbyteAI workspace", kind="team", level="success")
            return {"ok": True, "member": teams.member_dict(u), "you": "admin"}

    @app.get("/api/team/directory", tags=["team"])
    def team_directory():
        """Teammates you can @mention (any signed-in role)."""
        with core.db.session() as s:
            return [{"id": u.id, "name": u.name, "handle": u.handle, "role": u.role}
                    for u in s.scalars(select(User).where(User.disabled.is_(False)).order_by(User.name)) if u.accepted_at]

    # ------------------------------------------------------------------ invites (public: the token is the credential)
    @app.get("/api/invites/{token}", tags=["team"])
    def invite_get(token: str):
        with core.db.session() as s:
            u = teams.find_invite(s, token)
            return {"email": teams.public_email(u.email), "needs_email": not teams.public_email(u.email), "name": u.name,
                    "role": u.role, "role_label": teams.ROLE_LABELS.get(u.role, ""), "invited_by": u.invited_by,
                    "expires_at": teams._iso(u.invite_expires_at)}

    @app.post("/api/invites/{token}/accept", tags=["team"])
    def invite_accept(token: str, request: Request, payload: dict = Body(...)):
        with core.db.session() as s:
            u = teams.accept_invite(s, token, payload.get("password", ""), payload.get("name", ""), payload.get("email", ""))
            if u.invited_by_id:
                teams.notify_user(s, u.invited_by_id, f"{u.name} accepted your invite and joined as {u.role}", kind="team", level="success",
                                  sub="accepted")
            uid, out = u.id, teams.member_dict(u)
        return set_session(JSONResponse({"ok": True, "member": out}), uid, request)

    # ------------------------------------------------------------------ my account: profile, 2FA, sessions
    @app.get("/api/account", tags=["account"])
    def account_get(request: Request):
        who = me(request)
        with core.db.session() as s:
            u = s.get(User, who.id)
            return {**teams.member_dict(u), "recovery_codes_left": len(u.recovery_hashes or []) if u.totp_enabled else 0}

    @app.patch("/api/account", tags=["account"])
    def account_update(request: Request, payload: dict = Body(...)):
        who = me(request)
        with core.db.session() as s:
            u = s.get(User, who.id)
            if "name" in payload:
                name = teams.text_arg(payload["name"], "name", 80)
                if not name:
                    raise teams.TeamError("Name can't be empty")
                u.name = name
                u.handle = teams.make_handle(s, u.name, u.email, exclude_id=u.id)
            if "email" in payload:
                email = teams.text_arg(payload["email"], "email", 254).lower()
                if not teams.valid_email(email):
                    raise teams.TeamError("Enter a valid email address, like you@example.com")
                other = s.scalar(select(User).where(User.email == email))
                if other and other.id != u.id:
                    raise teams.TeamError("Someone on the team already uses that email", 409)
                u.email = email
            return teams.member_dict(u)

    @app.post("/api/account/2fa/setup", tags=["account"])
    def twofa_setup(request: Request):
        who = me(request)
        with core.db.session() as s:
            return teams.totp_begin(core, s, who.id)

    @app.post("/api/account/2fa/enable", tags=["account"])
    def twofa_enable(request: Request, payload: dict = Body(...)):
        who = me(request)
        with core.db.session() as s:
            codes = teams.totp_enable(core, s, who.id, str(payload.get("code") or ""))
        return {"ok": True, "recovery_codes": codes, "note": "Save these recovery codes now - each works once and they are shown only once."}

    def _reauth(s, who, payload) -> None:
        u = s.get(User, who.id)
        pw, code = payload.get("password") or "", payload.get("code") or ""
        if not isinstance(pw, str) or not isinstance(code, str) or len(pw) > teams.MAX_PASSWORD or len(code) > 64:
            raise teams.TeamError("'password' and 'code' must be text")
        if pw and verify_password(pw, u.password_hash or ""):
            return
        if code and teams.verify_totp(core, s, u, code):
            return
        # 403, not 401: you are signed in; a 401 would make the app sign you out over a typo
        raise teams.TeamError("That password or code didn't match - confirm with your password or a current 2FA code", 403)

    @app.post("/api/account/2fa/disable", tags=["account"])
    def twofa_disable(request: Request, payload: dict = Body(...)):
        who = me(request)
        with core.db.session() as s:
            if not s.get(User, who.id).totp_enabled:
                raise teams.TeamError("Two-factor is already off", 409)
            _reauth(s, who, payload)
            teams.totp_disable(s, who.id)
        return {"ok": True}

    @app.post("/api/account/2fa/recovery-codes", tags=["account"])
    def twofa_recovery(request: Request, payload: dict = Body(...)):
        who = me(request)
        with core.db.session() as s:
            u = s.get(User, who.id)
            if not u.totp_enabled:
                raise teams.TeamError("Turn on two-factor first")
            _reauth(s, who, payload)
            codes, hashes = teams.new_recovery_codes(core)
            u.recovery_hashes = hashes
        return {"ok": True, "recovery_codes": codes}

    @app.get("/api/account/sessions", tags=["account"])
    def sessions_list(request: Request):
        who = me(request)
        with core.db.session() as s:
            rows = s.scalars(select(UserSession).where(UserSession.user_id == who.id, UserSession.revoked_at.is_(None))
                             .order_by(UserSession.last_seen_at.desc()))
            return [{"id": r.id, "current": r.id == who.session_id, "ip": r.ip, "user_agent": r.user_agent,
                     "created_at": teams._iso(r.created_at), "last_seen_at": teams._iso(r.last_seen_at)} for r in rows]

    @app.delete("/api/account/sessions/{sid}", tags=["account"])
    def session_revoke(sid: str, request: Request):
        who = me(request)
        with core.db.session() as s:
            row = s.get(UserSession, sid)
            if not row or row.user_id != who.id:
                raise teams.TeamError("Session not found", 404)
            row.revoked_at = teams.utcnow()
        return {"ok": True, "was_current": sid == who.session_id}

    @app.post("/api/account/sessions/revoke-others", tags=["account"])
    def sessions_revoke_others(request: Request):
        who = me(request)
        with core.db.session() as s:
            n = teams.revoke_sessions(s, who.id, keep=who.session_id)
        return {"ok": True, "revoked": n}

    @app.get("/api/account/export", tags=["account"])
    def account_export(request: Request):
        """Download your data as JSON. Owners and admins also get the workspace: settings, libraries, channels
        (never their tokens), posts and ideas. No password hashes, tokens, app keys or 2FA secrets are included."""
        from ..models import KV, Idea, Post
        who = me(request)
        out = {"kind": "huhqueue.export", "version": 1, "exported_at": datetime.utcnow().isoformat() + "Z"}
        with core.db.session() as s:
            u = s.get(User, who.id)
            out["account"] = teams.member_dict(u)
            out["account"]["sessions"] = len(list(s.scalars(select(UserSession.id).where(
                UserSession.user_id == u.id, UserSession.revoked_at.is_(None)))))
            if who.manager:
                secretish = ("ai", "app_keys", "auth")
                prefs = core.prefs()
                out["settings"] = {k: v for k, v in prefs.items() if not any(x in k for x in ("secret", "key", "webhook"))}
                out["libraries"] = {r.key[4:]: (r.value or {}).get("items", []) for r in s.scalars(select(KV).where(KV.key.like("lib:%")))
                                    if r.key not in secretish}
                out["channels"] = [{"id": c.id, "provider": c.provider, "username": c.username, "timezone": c.timezone,
                                    "daily_limit": c.daily_limit, "paused": c.paused,
                                    "slots": [{"weekday": x.weekday, "time": x.time} for x in c.slots]}
                                   for c in s.scalars(select(Channel).order_by(Channel.created_at))]
                out["posts"] = [{"id": p.id, "caption": p.caption, "tags": p.tags or [], "created_at": teams._iso(p.created_at),
                                 "targets": [{"id": t.id, "channel_id": t.channel_id, "status": t.status,
                                              "scheduled_at": teams._iso(t.scheduled_at), "published_at": teams._iso(t.published_at),
                                              "permalink": t.permalink} for t in p.targets]}
                                for p in s.scalars(select(Post).order_by(Post.created_at.desc()).limit(MAX_EXPORT_ROWS))]
                out["ideas"] = [{"id": i.id, "title": i.title, "body": i.body, "column": i.column, "tags": i.tags or []} for i in s.scalars(select(Idea).limit(MAX_EXPORT_ROWS))]
        body = json.dumps(out, indent=2, default=str)
        name = f"huhqueue-export-{datetime.utcnow():%Y%m%d}.json"
        return Response(body, media_type="application/json", headers={"Content-Disposition": f'attachment; filename="{name}"'})

    @app.post("/api/account/delete", tags=["account"])
    def account_delete(request: Request, payload: dict = Body(...)):
        """Delete your own account, sessions and tokens (needs your password or a 2FA code). The last owner can't."""
        who = me(request)
        with core.db.session() as s:
            _reauth(s, who, payload)
            teams.delete_self(s, who)
        r = JSONResponse({"ok": True})
        r.delete_cookie(SESSION_COOKIE)
        r.delete_cookie(CSRF_COOKIE)
        return r


# --------------------------------------------------------------------------------------------- registry entries
_SEC = dict(scope="admin", risk="secret")
for _a in (
    Action("team.get", "Team members, roles, channels and invites", "GET", "/api/team", ui="Settings › Team", **_SEC),
    Action("team.invite", "Invite a teammate or client (a link; emailed when an address is given and SMTP is set)", "POST",
           "/api/team/invites", {"email": S, "name": S, "role": S, "channel_access": O, "send_email": B}, ui="Settings › Team › Invite", **_SEC),
    Action("team.invite_resend", "Make a new invite link", "POST", "/api/team/invites/{id}/resend", {"id": S}, ("id",),
           ui="Settings › Team › Resend", **_SEC),
    Action("team.member_update", "Change a teammate's role, channel access or status", "PATCH", "/api/team/members/{id}",
           {"id": S, "role": S, "channel_access": O, "disabled": B, "name": S}, ("id",), ui="Settings › Team", **_SEC),
    Action("team.member_remove", "Remove a teammate", "DELETE", "/api/team/members/{id}", {"id": S}, ("id",),
           ui="Settings › Team › Remove", **_SEC),
    Action("team.member_reset_2fa", "Turn off a teammate's 2FA (lost phone)", "POST", "/api/team/members/{id}/reset-2fa", {"id": S}, ("id",),
           ui="Settings › Team", **_SEC),
    Action("team.invite_bulk", "Invite several people at once (pasted emails, one role)", "POST", "/api/team/invites/bulk",
           {"emails": {"type": ["array", "string"], "items": S, "description": f"addresses, at most {teams.MAX_BULK}"},
            "role": S, "channel_access": O, "send_email": B}, ("emails",), ui="Settings › Team › Invite › Several", **_SEC),
    Action("team.members_bulk", "Change the role of, disable, enable or remove many teammates", "POST", "/api/team/members/bulk",
           {"ids": {**SA, "description": f"member ids, at most {teams.MAX_BULK}"},
            "action": {"type": "string", "enum": ["role", "remove", "disable", "enable"]}, "role": S}, ("ids", "action"),
           ui="Settings › Team › select", **_SEC),
    Action("team.access_bulk", "Set many cells of the per-channel access matrix", "POST", "/api/team/access/bulk",
           {"cells": {"type": "array", "items": O, "description": "[{user_id, channel_id, value: ''|none|viewer|contributor|editor}]"}},
           ("cells",), ui="Settings › Team › Access matrix", **_SEC),
    Action("team.transfer_ownership", "Transfer ownership to a teammate (you become an admin)", "POST", "/api/team/transfer-ownership",
           {"user_id": S, "password": S, "code": S}, ("user_id",), ui="Settings › Team › Transfer ownership", **_SEC),
    Action("team.directory", "Teammates you can @mention", "GET", "/api/team/directory", ui="Composer › Notes"),
    Action("invite.get", "Look up an invite link", "GET", "/api/invites/{token}", {"token": S}, ("token",), ui="Invite page", **_SEC),
    Action("invite.accept", "Accept an invite (set your password)", "POST", "/api/invites/{token}/accept",
           {"token": S, "name": S, "password": S, "email": S}, ("token", "password"), ui="Invite page", **_SEC),
    Action("account.get", "My account", "GET", "/api/account", ui="Settings › Security", **_SEC),
    Action("account.update", "Edit my name / email", "PATCH", "/api/account", {"name": S, "email": S}, ui="Settings › Security", **_SEC),
    Action("account.2fa_setup", "Start two-factor setup (QR code)", "POST", "/api/account/2fa/setup", ui="Settings › Security", **_SEC),
    Action("account.2fa_enable", "Turn on two-factor with a code", "POST", "/api/account/2fa/enable", {"code": S}, ("code",),
           ui="Settings › Security", **_SEC),
    Action("account.2fa_disable", "Turn off two-factor", "POST", "/api/account/2fa/disable", {"password": S, "code": S},
           ui="Settings › Security", **_SEC),
    Action("account.2fa_recovery", "New recovery codes", "POST", "/api/account/2fa/recovery-codes", {"password": S, "code": S},
           ui="Settings › Security", **_SEC),
    Action("account.sessions", "My signed-in sessions", "GET", "/api/account/sessions", ui="Settings › Security", **_SEC),
    Action("account.session_revoke", "Sign out one session", "DELETE", "/api/account/sessions/{id}", {"id": S}, ("id",),
           ui="Settings › Security", **_SEC),
    Action("account.sessions_revoke_others", "Sign out everywhere else", "POST", "/api/account/sessions/revoke-others",
           ui="Settings › Security", **_SEC),
    Action("account.export", "Download my data (and the workspace, for owners/admins) as JSON", "GET", "/api/account/export",
           ui="Settings › Account › Your data", **_SEC),
    Action("account.delete", "Delete my account", "POST", "/api/account/delete", {"password": S, "code": S},
           ui="Settings › Account › Delete account", **_SEC),
    Action("nav.team", "Go to Team settings", nav="#/settings?section=team", mcp=False, ui="⌘K"),
):
    reg.register(_a)
