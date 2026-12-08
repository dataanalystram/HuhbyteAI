"""Settings end to end (API -> DB -> reload) and the Team review: validation, permissions per role, last owner,
invite links, ownership transfer, account export / delete and every bulk endpoint."""
import pyotp
import pytest
from fastapi.testclient import TestClient

from huhqueue import teams
from huhqueue.models import User

from .conftest import PASSWORD, Api
from .test_teams import TEAM_PW, invite, join, login, member


def second_channel(api, name="huhbyte_two"):
    r = api.post("/api/connect/fake/token", {"access_token": f"tok-{name}", "username": name})
    assert r.status_code == 200, r.text
    return r.json()


def err(r):
    d = r.json().get("detail")
    return d.get("message") if isinstance(d, dict) else str(d)


# ------------------------------------------------------------------------------------------------ preferences
def test_preferences_validate_and_persist(api):
    for bad in ({"default_when": "sometime"}, {"cta_default": "banner"}, {"theme": "neon"}, {"hashtag_limit": "lots"},
                {"default_daily_limit": 2.5}, {"hashtag_limit": True}, {"cta_handle": ["@x"]}, {"notify_paused": "yes"},
                {"cta_text": "x" * 501}, {"timezone": "Mars/Base"}, {"public_base_url": "http://plain.example"},
                {"notify_webhook_url": "ftp://x.example"}, {"notify_webhook_url": "http://169.254.169.254/latest"},
                {"recap_time": "25:00"}, {"notify_email_to": "not-an-email"}):
        r = api.put("/api/settings", bad)
        assert r.status_code == 400, (bad, r.text)
    ok = api.put("/api/settings", {"timezone": "Asia/Kolkata", "default_when": "prioritize", "theme": "dark", "hashtag_limit": 12,
                                   "default_daily_limit": 99, "cta_handle": "  @huhbyte  ", "notify_webhook_url": "https://ntfy.sh/topic-x"})
    assert ok.status_code == 200, ok.text
    s = api.get("/api/settings").json()   # a fresh read = what a reload shows
    assert (s["timezone"], s["default_when"], s["theme"], s["hashtag_limit"]) == ("Asia/Kolkata", "prioritize", "dark", 12)
    assert s["default_daily_limit"] == 50 and s["cta_handle"] == "@huhbyte" and s["notify_webhook_url"] == "https://ntfy.sh/topic-x"


def test_library_validation(api):
    assert api.put("/api/library/tags", {"items": "nope"}).status_code == 400
    assert api.put("/api/library/tags", {"items": [{"name": "A", "color": "red"}]}).status_code == 400
    assert api.put("/api/library/templates", {"items": [{"name": "", "text": "x"}]}).status_code == 400
    assert api.put("/api/library/templates", {"items": [{"name": "A", "text": 5}]}).status_code == 400
    assert api.put("/api/library/templates", {"items": [{"name": "n", "text": "t"}] * 501}).status_code == 400
    r = api.put("/api/library/tags", {"items": [{"name": " Launch ", "color": "#C9ACFA", "junk": "x"}]})
    assert r.status_code == 200 and r.json()[0]["name"] == "Launch" and "junk" not in r.json()[0]


def test_slots_put_bad_types(api, channel):
    assert api.put(f"/api/channels/{channel['id']}/slots", {"slots": "mon"}).status_code == 400
    assert api.put(f"/api/channels/{channel['id']}/slots", {"slots": [5]}).status_code == 400


# ------------------------------------------------------------------------------------------------ password / account
def test_password_change_validation(app, api):
    assert api.post("/api/auth/password", {"current": PASSWORD, "new": ["x"]}).status_code == 400
    assert api.post("/api/auth/password", {"current": PASSWORD, "new": "short"}).status_code == 400
    assert api.post("/api/auth/password", {"current": PASSWORD, "new": PASSWORD}).status_code == 400
    assert api.post("/api/auth/password", {"current": "wrong-one-x", "new": "brand-new-pass"}).status_code == 401
    assert api.post("/api/auth/password", {"current": PASSWORD, "new": "x" * 2000}).status_code == 400
    assert api.post("/api/auth/password", {"current": PASSWORD, "new": "brand-new-pass"}).status_code == 200
    c = TestClient(app)
    assert c.post("/api/auth/login", json={"password": "brand-new-pass"}).status_code == 200
    assert TestClient(app).post("/api/auth/login", json={"password": PASSWORD}).status_code == 401


def test_account_profile_validation(api):
    assert api.patch("/api/account", {"name": "   "}).status_code == 400
    assert api.patch("/api/account", {"name": 7}).status_code == 400
    assert api.patch("/api/account", {"email": "a@b"}).status_code == 400
    assert api.patch("/api/account", {"email": "x" * 250 + "@ex.com"}).status_code == 400
    r = api.patch("/api/account", {"name": "Ram S", "email": "Ram@Example.com"})
    assert r.status_code == 200
    a = api.get("/api/account").json()
    assert a["name"] == "Ram S" and a["email"] == "ram@example.com" and a["handle"] == "rams"


def test_two_factor_flow(app, api, core):
    assert api.post("/api/account/2fa/disable", {"password": PASSWORD}).status_code == 409   # already off
    setup = api.post("/api/account/2fa/setup").json()
    assert api.post("/api/account/2fa/enable", {"code": "000000"}).status_code == 400
    codes = api.post("/api/account/2fa/enable", {"code": pyotp.TOTP(setup["secret"]).now()}).json()["recovery_codes"]
    assert len(codes) == 10 and api.get("/api/account").json()["totp_enabled"]
    c = TestClient(app)
    assert c.post("/api/auth/login", json={"password": PASSWORD}).json()["detail"]["needs_2fa"]
    assert c.post("/api/auth/login", json={"password": PASSWORD, "code": codes[0]}).status_code == 200
    assert TestClient(app).post("/api/auth/login", json={"password": PASSWORD, "code": codes[0]}).status_code == 401   # one use
    assert api.post("/api/account/2fa/disable", {"password": "nope-nope"}).status_code == 403   # signed in: not a 401
    assert api.post("/api/account/2fa/disable", {"password": ["x"]}).status_code == 400
    assert api.post("/api/account/2fa/disable", {"password": PASSWORD}).status_code == 200
    assert not api.get("/api/account").json()["totp_enabled"]


# ------------------------------------------------------------------------------------------------ API tokens
def test_token_validation_and_404s(api):
    for bad in ({"name": ""}, {"name": 5}, {"scopes": "read"}, {"scopes": ["read", "root"]}, {"scopes": []},
                {"rate_per_min": "fast"}, {"rate_per_min": 0}, {"rate_per_min": 10001}, {"require_approval": "yes"},
                {"tools": "post_create"}):
        r = api.post("/api/tokens", {"name": "t", **bad})
        assert r.status_code == 400, (bad, r.text)
    t = api.post("/api/tokens", {"name": "agent", "scopes": ["read"], "rate_per_min": 30}).json()
    assert api.patch(f"/api/tokens/{t['id']}", {"rate_per_min": "x"}).status_code == 400
    assert api.patch(f"/api/tokens/{t['id']}", {"scopes": ["read", "write"], "name": "renamed"}).status_code == 200
    row = next(x for x in api.get("/api/tokens").json()["tokens"] if x["id"] == t["id"])
    assert row["scopes"] == ["read", "write"] and row["name"] == "renamed"
    assert api.patch("/api/tokens/tok_missing", {"require_approval": True}).status_code == 404
    assert api.delete("/api/tokens/tok_missing").status_code == 404
    assert api.delete(f"/api/tokens/{t['id']}").status_code == 200
    assert api.delete(f"/api/tokens/{t['id']}").status_code == 404


def test_token_bulk_revoke(app, api):
    toks = [api.post("/api/tokens", {"name": f"t{i}", "scopes": ["read"]}).json() for i in range(3)]
    assert api.post("/api/tokens/bulk-revoke", {"ids": "all"}).status_code == 400
    assert api.post("/api/tokens/bulk-revoke", {"ids": [1, 2]}).status_code == 400
    assert api.post("/api/tokens/bulk-revoke", {"ids": [f"x{i}" for i in range(501)]}).status_code == 400
    r = api.post("/api/tokens/bulk-revoke", {"ids": [toks[0]["id"], "tok_foreign"]})
    assert r.status_code == 404
    assert len(api.get("/api/tokens").json()["tokens"]) == 3   # nothing revoked on a 404
    r = api.post("/api/tokens/bulk-revoke", {"ids": [toks[0]["id"], toks[1]["id"]]})
    assert r.status_code == 200 and r.json()["count"] == 2
    c = TestClient(app)
    assert c.get("/api/channels", headers={"Authorization": f"Bearer {toks[0]['token']}"}).status_code == 401
    assert c.get("/api/channels", headers={"Authorization": f"Bearer {toks[2]['token']}"}).status_code == 200


# ------------------------------------------------------------------------------------------------ permissions per role
MANAGER_ONLY = [("GET", "/api/team", None), ("POST", "/api/team/invites/bulk", {"emails": "a@example.com"}),
                ("POST", "/api/team/members/bulk", {"ids": ["u_x"], "action": "remove"}),
                ("POST", "/api/team/access/bulk", {"cells": []}),
                ("POST", "/api/team/transfer-ownership", {"user_id": "u_x"}),
                ("PUT", "/api/settings", {"hashtag_limit": 5}), ("POST", "/api/tokens", {"name": "x"}),
                ("POST", "/api/tokens/bulk-revoke", {"ids": ["x"]}), ("GET", "/api/tokens", None),
                ("POST", "/api/channels/bulk-settings", {"channel_ids": ["all"], "paused": True}),
                ("PUT", "/api/library/tags", {"items": []})]


def call(cli, method, path, body):
    if method == "GET":
        return cli.get(path)
    return {"POST": cli.post, "PUT": cli.put, "PATCH": cli.patch}[method](path, body)


@pytest.mark.parametrize("role", ["editor", "contributor", "client", "viewer"])
def test_non_managers_are_refused_on_the_server(app, api, channel, role):
    cli = member(app, api, role)
    for method, path, body in MANAGER_ONLY:
        r = call(cli, method, path, body)
        assert r.status_code == 403, (role, method, path, r.status_code, r.text)
    assert cli.get("/api/channels").status_code == 200   # but they can still read
    assert cli.get("/api/account").status_code == 200    # and manage their own account
    assert cli.patch("/api/account", {"name": f"Me {role}"}).status_code == 200


def test_admin_limits(app, api, channel):
    admin = member(app, api, "admin")
    assert admin.get("/api/team").status_code == 200
    assert admin.post("/api/team/invites", {"role": "owner", "email": "o@example.com"}).status_code == 403
    assert admin.post("/api/team/invites/bulk", {"emails": "o1@example.com", "role": "admin"}).status_code == 403
    owner_id = api.get("/api/account").json()["id"]
    r = admin.post("/api/team/members/bulk", {"ids": [owner_id], "action": "remove"})
    assert r.status_code == 200 and not r.json()["results"][0]["ok"]
    assert admin.post("/api/team/transfer-ownership", {"user_id": owner_id, "password": TEAM_PW}).status_code == 403


def test_last_owner_cannot_be_removed_or_demoted(app, api, core):
    owner_id = api.get("/api/account").json()["id"]
    assert api.delete(f"/api/team/members/{owner_id}").status_code == 403    # not yourself
    assert api.patch(f"/api/team/members/{owner_id}", {"role": "admin"}).status_code == 403
    r = api.post("/api/team/members/bulk", {"ids": [owner_id], "action": "role", "role": "viewer"})
    assert not r.json()["results"][0]["ok"]
    assert api.post("/api/account/delete", {"password": PASSWORD}).status_code == 409   # transfer first
    with core.db.session() as s:   # a second owner who tries to demote the only other owner when they're alone
        assert len([u for u in s.query(User).filter_by(role="owner")]) == 1


def test_role_change_takes_effect_immediately(app, api, channel):
    inv = invite(api, "viewer", email="vee@example.com")
    cli = join(app, inv)
    body = {"caption": "hi", "channel_ids": [channel["id"]], "when": "draft"}
    assert cli.post("/api/posts", body).status_code == 403
    assert api.patch(f"/api/team/members/{inv['member']['id']}", {"role": "editor"}).status_code == 200
    assert cli.post("/api/posts", body).status_code == 200          # same session, next request
    tok = TestClient(app)
    assert api.post("/api/team/members/bulk", {"ids": [inv["member"]["id"]], "action": "disable"}).json()["count"] == 1
    assert cli.get("/api/channels").status_code == 401               # disabled = signed out at once
    assert tok.post("/api/auth/login", json={"email": "vee@example.com", "password": TEAM_PW}).status_code == 401


def test_invite_links_expire_and_are_single_use(app, api, core):
    inv = invite(api, "editor", email="once@example.com")
    join(app, inv)
    r = TestClient(app).post(f"/api/invites/{inv['token']}/accept", json={"password": TEAM_PW})
    assert r.status_code == 404
    inv2 = invite(api, "editor", email="late@example.com")
    with core.db.session() as s:
        s.get(User, inv2["member"]["id"]).invite_expires_at = teams.utcnow().replace(year=2000)
    assert TestClient(app).post(f"/api/invites/{inv2['token']}/accept", json={"password": TEAM_PW}).status_code == 410
    inv3 = invite(api, "editor", email="types@example.com")
    assert TestClient(app).post(f"/api/invites/{inv3['token']}/accept", json={"password": ["x"]}).status_code == 400
    assert TestClient(app).post(f"/api/invites/{inv3['token']}/accept", json={"password": TEAM_PW, "name": 5}).status_code == 400


def test_member_update_types_and_404(api, channel):
    inv = invite(api, "editor", email="t@example.com")
    uid = inv["member"]["id"]
    assert api.patch(f"/api/team/members/{uid}", {"role": ["admin"]}).status_code == 400
    assert api.patch(f"/api/team/members/{uid}", {"disabled": "yes"}).status_code == 400
    assert api.patch(f"/api/team/members/{uid}", {"channel_access": "all"}).status_code == 400
    assert api.patch(f"/api/team/members/{uid}", {"channel_access": {channel["id"]: "god"}}).status_code == 400
    assert api.patch(f"/api/team/members/{uid}", {"channel_access": {"ch_foreign": "none"}}).status_code == 404
    assert api.patch(f"/api/team/members/{uid}", {"name": ""}).status_code == 400
    assert api.patch("/api/team/members/u_missing", {"role": "viewer"}).status_code == 404
    assert api.delete("/api/team/members/u_missing").status_code == 404
    assert api.post("/api/team/invites", {"email": 5}).status_code == 400
    assert api.post("/api/team/invites", {"email": "x@example.com", "role": 3}).status_code == 400


# ------------------------------------------------------------------------------------------------ bulk team ops
def test_bulk_invite(api, channel):
    invite(api, "editor", email="taken@example.com")
    r = api.post("/api/team/invites/bulk", {"emails": "a1@example.com, a2@example.com\nbad-address; a1@example.com",
                                            "role": "contributor", "channel_access": {channel["id"]: "viewer"}})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["count"] == 2 and d["failed"] == 1 and all(x["invite_url"] for x in d["results"] if x["ok"])
    team = {m["email"]: m for m in api.get("/api/team").json()["members"]}
    assert team["a1@example.com"]["role"] == "contributor" and team["a1@example.com"]["channel_access"] == {channel["id"]: "viewer"}
    assert api.post("/api/team/invites/bulk", {"emails": 5}).status_code == 400
    assert api.post("/api/team/invites/bulk", {"emails": [1]}).status_code == 400
    assert api.post("/api/team/invites/bulk", {"emails": "x@example.com", "role": "god"}).status_code == 400
    assert api.post("/api/team/invites/bulk", {"emails": "x@example.com", "channel_access": {"ch_nope": "none"}}).status_code == 404
    many = " ".join(f"p{i}@example.com" for i in range(501))
    assert api.post("/api/team/invites/bulk", {"emails": many}).status_code == 400


def test_bulk_members(app, api):
    ids = [member(app, api, "viewer", name=f"Bulk {i}") for i in range(3)]
    mids = [m["id"] for m in api.get("/api/team").json()["members"] if m["name"].startswith("Bulk")]
    assert len(mids) == 3 and ids
    assert api.post("/api/team/members/bulk", {"ids": mids, "action": "explode"}).status_code == 400
    assert api.post("/api/team/members/bulk", {"ids": mids, "action": "role", "role": "god"}).status_code == 400
    assert api.post("/api/team/members/bulk", {"ids": "all", "action": "remove"}).status_code == 400
    assert api.post("/api/team/members/bulk", {"ids": [*mids, "u_foreign"], "action": "remove"}).status_code == 404
    assert api.post("/api/team/members/bulk", {"ids": [f"u{i}" for i in range(501)], "action": "remove"}).status_code == 400
    r = api.post("/api/team/members/bulk", {"ids": mids, "action": "role", "role": "editor"}).json()
    assert r["count"] == 3
    assert {m["role"] for m in api.get("/api/team").json()["members"] if m["id"] in mids} == {"editor"}
    assert api.post("/api/team/members/bulk", {"ids": mids[:2], "action": "remove"}).json()["count"] == 2
    assert [m["id"] for m in api.get("/api/team").json()["members"] if m["id"] in mids] == [mids[2]]


def test_bulk_access_matrix(app, api, channel):
    ch2 = second_channel(api)
    cli = member(app, api, "editor", name="Matrix Ed")
    team = api.get("/api/team").json()
    ed = next(m for m in team["members"] if m["name"] == "Matrix Ed")
    me = team["me"]["id"]
    assert api.post("/api/team/access/bulk", {"cells": "x"}).status_code == 400
    assert api.post("/api/team/access/bulk", {"cells": [{"user_id": ed["id"], "channel_id": channel["id"], "value": "god"}]}).status_code == 400
    assert api.post("/api/team/access/bulk", {"cells": [{"user_id": ed["id"], "channel_id": "ch_x", "value": "none"}]}).status_code == 404
    assert api.post("/api/team/access/bulk", {"cells": [{"user_id": "u_x", "channel_id": channel["id"], "value": "none"}]}).status_code == 404
    assert api.post("/api/team/access/bulk", {"cells": [{"user_id": ed["id"], "channel_id": channel["id"], "value": "none"}] * 501}).status_code == 400
    cells = [{"user_id": ed["id"], "channel_id": c, "value": "none"} for c in (channel["id"], ch2["id"])] + \
            [{"user_id": me, "channel_id": channel["id"], "value": "none"}]
    r = api.post("/api/team/access/bulk", {"cells": cells}).json()
    assert r["count"] == 2 and r["failed"] == 1   # owners always keep full access
    assert cli.get("/api/channels").json() == []
    assert cli.get(f"/api/channels/{channel['id']}").status_code == 404
    api.post("/api/team/access/bulk", {"cells": [{"user_id": ed["id"], "channel_id": ch2["id"], "value": ""}]})
    assert [c["id"] for c in cli.get("/api/channels").json()] == [ch2["id"]]


def test_transfer_ownership(app, api):
    owner_id = api.get("/api/account").json()["id"]
    pending = invite(api, "editor", email="pending@example.com")
    cli = member(app, api, "editor", name="Heir")
    heir = next(m for m in api.get("/api/team").json()["members"] if m["name"] == "Heir")
    assert api.post("/api/team/transfer-ownership", {"user_id": heir["id"]}).status_code == 403              # needs password
    assert api.post("/api/team/transfer-ownership", {"user_id": heir["id"], "password": "wrong-pass"}).status_code == 403
    assert api.post("/api/team/transfer-ownership", {"user_id": 5, "password": PASSWORD}).status_code == 400
    assert api.post("/api/team/transfer-ownership", {"user_id": "u_x", "password": PASSWORD}).status_code == 404
    assert api.post("/api/team/transfer-ownership", {"user_id": owner_id, "password": PASSWORD}).status_code == 400
    assert api.post("/api/team/transfer-ownership", {"user_id": pending["member"]["id"], "password": PASSWORD}).status_code == 409
    assert cli.post("/api/team/transfer-ownership", {"user_id": owner_id, "password": TEAM_PW}).status_code == 403
    r = api.post("/api/team/transfer-ownership", {"user_id": heir["id"], "password": PASSWORD})
    assert r.status_code == 200, r.text
    assert api.get("/api/account").json()["role"] == "admin"
    assert cli.get("/api/account").json()["role"] == "owner"
    assert any(n["kind"] == "team" for n in cli.get("/api/notifications").json())
    assert api.patch(f"/api/team/members/{heir['id']}", {"role": "viewer"}).status_code == 403   # admins can't touch owners now


# ------------------------------------------------------------------------------------------------ your data
def test_export_has_workspace_for_managers_and_no_secrets(app, api, channel):
    api.post("/api/tokens", {"name": "secret-holder", "scopes": ["read"]})
    api.put("/api/settings", {"notify_webhook_url": "https://ntfy.sh/private-topic"})
    r = api.get("/api/account/export")
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"]
    d = r.json()
    assert d["kind"] == "huhqueue.export" and d["channels"][0]["id"] == channel["id"] and "posts" in d and "settings" in d
    low = r.text.lower()
    for leak in ("password_hash", "token_hash", "access_token", "private-topic", "hq_", "totp_secret", "recovery"):
        assert leak not in low, leak
    cli = member(app, api, "viewer")
    mine = cli.get("/api/account/export").json()
    assert "account" in mine and "channels" not in mine and "settings" not in mine


def test_delete_my_account(app, api):
    inv = invite(api, "editor", email="leaver@example.com")
    cli = join(app, inv)
    t = cli.post("/api/tokens", {"name": "x"})   # editors can't mint tokens; just make sure delete still works
    assert t.status_code == 403
    assert cli.post("/api/account/delete", {"password": "wrong-pass"}).status_code == 403
    assert cli.post("/api/account/delete", {"password": TEAM_PW}).status_code == 200
    assert cli.get("/api/account").status_code == 401
    _, r = login(app, "leaver@example.com")
    assert r.status_code == 401
    assert all(m["email"] != "leaver@example.com" for m in api.get("/api/team").json()["members"])


# ------------------------------------------------------------------------------------------------ bulk channel settings
def test_bulk_channel_schedule(api, channel):
    ch2 = second_channel(api)
    ids = [channel["id"], ch2["id"]]
    assert api.post("/api/channels/bulk-settings", {"channel_ids": [channel["id"], "ch_foreign"], "paused": True}).status_code == 404
    assert api.post("/api/channels/bulk-settings", {"channel_ids": [1], "paused": True}).status_code == 400
    assert api.post("/api/channels/bulk-settings", {"channel_ids": [f"c{i}" for i in range(501)], "paused": True}).status_code == 400
    assert api.post("/api/channels/bulk-settings", {"channel_ids": ids, "settings": "x"}).status_code == 400
    assert api.post("/api/channels/bulk-settings", {"channel_ids": ids, "preset": "huhbyte", "copy_slots_from": channel["id"]}).status_code == 400
    assert api.post("/api/channels/bulk-settings", {"channel_ids": ids, "copy_slots_from": "ch_foreign"}).status_code == 404
    assert api.post("/api/channels/bulk-settings", {"channel_ids": ids, "slots": "mon 9"}).status_code == 400
    slots = [{"weekday": 0, "time": "09:15"}, {"weekday": 3, "time": "18:30"}]
    r = api.post("/api/channels/bulk-settings", {"channel_ids": ids, "slots": slots})
    assert r.status_code == 200 and r.json()["count"] == 2, r.text
    for cid in ids:
        got = sorted((s["weekday"], s["time"]) for s in api.get(f"/api/channels/{cid}/slots").json())
        assert got == [(0, "09:15"), (3, "18:30")]
    r = api.post("/api/channels/bulk-settings", {"channel_ids": ["all"], "preset": "huhbyte"})
    assert r.status_code == 200 and r.json()["count"] == 2
    assert len(api.get(f"/api/channels/{ch2['id']}/slots").json()) > 2


def test_bulk_channel_settings_hide_channels_from_restricted_editors(app, api, channel):
    ch2 = second_channel(api)
    admin = member(app, api, "admin", name="Adm")
    assert admin.post("/api/channels/bulk-settings", {"channel_ids": [channel["id"], ch2["id"]], "paused": True}).json()["count"] == 2
    tok = api.post("/api/tokens", {"name": "one-chan", "scopes": ["read", "admin", "write"], "allowed_channel_ids": [channel["id"]]}).json()
    c = TestClient(app)
    r = c.post("/api/channels/bulk-settings", json={"channel_ids": [channel["id"], ch2["id"]], "paused": False},
               headers={"Authorization": f"Bearer {tok['token']}"})
    assert r.status_code in (403, 404), r.text
