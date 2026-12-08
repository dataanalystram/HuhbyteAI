"""Notification centre: summary, mark one / some / all read, kinds + links, per-teammate preferences, scoping."""
import pytest

from huhqueue import actions as reg
from huhqueue import teams
from huhqueue.models import Event
from huhqueue.services.events import record

from .test_teams import draft, member


def add(core, msg, kind="failed", **kw):
    with core.db.session() as s:
        e = record(core, s, msg, kind=kind, notify=True, level="error" if kind == "failed" else "info", **kw)
        s.flush()
        return e.id


def summary(cli):
    return cli.get("/api/notifications/summary").json()


def test_summary_mark_one_some_all(api, core, channel):
    pt = draft(api, channel)["id"]   # a real target: events.target_id is a foreign key (migration 0020)
    a = add(core, "Failed: caption too long", channel_id=channel["id"], target_id=pt)
    b = add(core, "Sent", kind="sent", channel_id=channel["id"])
    c = add(core, "Weekly report ready", kind="report")
    s = summary(api)
    assert s["unread"] == 3 and s["by_kind"] == {"failed": 1, "sent": 1, "report": 1} and s["latest_id"] == c
    items = {n["id"]: n for n in api.get("/api/notifications").json()}
    assert items[a]["title"] == "Post failed" and items[a]["link"] == f"#/queue?post={pt}" and "caption too long" in items[a]["message"]
    assert items[c]["link"] == "#/insights?view=reports"
    r = api.post(f"/api/notifications/{a}/read")
    assert r.status_code == 200 and r.json()["read"] is True
    assert summary(api)["unread"] == 2
    r = api.post("/api/notifications/read", {"ids": [b, 999999]}).json()   # an id you can't see matches nothing
    assert r["marked"] == 1 and r["unread"] == 1
    assert api.post("/api/notifications/read", {"kind": "report"}).json()["unread"] == 0
    add(core, "Failed again")
    assert api.post("/api/notifications/read").json()["unread"] == 0
    assert api.get("/api/notifications?unread=true").json() == []


def test_list_filters_and_paging(api, core):
    ids = [add(core, f"n{i}", kind="failed" if i % 2 else "sent") for i in range(6)]
    assert [n["kind"] for n in api.get("/api/notifications?kind=sent").json()] == ["sent"] * 3
    page = api.get("/api/notifications?limit=2").json()
    assert [n["id"] for n in page] == ids[::-1][:2]
    nxt = api.get(f"/api/notifications?limit=2&before={page[-1]['id']}").json()
    assert [n["id"] for n in nxt] == ids[::-1][2:4]
    assert len(api.get("/api/notifications?limit=1000").json()) == 6   # capped at 100, never an error


@pytest.mark.parametrize("body", [{"ids": "1"}, {"ids": [1, "2"]}, {"ids": []}, {"ids": [True]}, {"ids": list(range(501))},
                                  {"kind": 3}])
def test_bad_read_bodies_are_400(api, body):
    assert api.post("/api/notifications/read", body).status_code == 400


def test_read_one_bad_and_missing_ids(api):
    assert api.post("/api/notifications/abc/read").status_code == 400
    assert api.post("/api/notifications/424242/read").status_code == 404


def test_broadcast_single_read_is_per_teammate(app, api, core, channel):
    ed = member(app, api, "editor")
    e = add(core, "broadcast failure", channel_id=channel["id"])
    assert ed.post(f"/api/notifications/{e}/read").status_code == 200
    assert [n["read"] for n in ed.get("/api/notifications").json() if n["id"] == e] == [True]
    assert "failed" not in summary(ed)["by_kind"]
    assert any(n["id"] == e and not n["read"] for n in api.get("/api/notifications").json())


def test_hidden_channel_notifications_are_404(app, api, core, channel):
    other = api.post("/api/connect/fake/token", {"access_token": "tok-5678", "username": "hidden_chan"}).json()
    e = add(core, "Failed on hidden", channel_id=other["id"])
    ed = member(app, api, "editor", access={other["id"]: "none"})
    assert all(n["id"] != e for n in ed.get("/api/notifications").json())
    assert ed.post(f"/api/notifications/{e}/read").status_code == 404
    assert ed.post("/api/notifications/read", {"ids": [e]}).json()["marked"] == 0
    # a personal notification for someone else (the owner, a real user: events.user_id is a foreign key) is just as invisible
    owner_id = api.get("/api/auth/status").json()["user"]["id"]
    with core.db.session() as s:
        s.add(Event(kind="mention", message="for the owner", notify=True, user_id=owner_id))
        s.flush()
        pid = s.query(Event).order_by(Event.id.desc()).first().id
    assert ed.post(f"/api/notifications/{pid}/read").status_code == 404


def test_approval_kinds_titles_and_links(app, api, core, channel):
    con = member(app, api, "contributor", name="Cory")
    t = draft(con, channel, "needs a look")
    assert con.post(f"/api/targets/{t['id']}/request-approval", {"when": "queue", "note": "please"}).status_code == 200
    mine = [n for n in api.get("/api/notifications").json() if n["kind"] == "approval"]
    assert mine and mine[0]["sub"] == "requested" and mine[0]["title"] == "Approval requested"
    assert mine[0]["link"] == f"#/queue?post={t['id']}"
    api.post(f"/api/targets/{t['id']}/reject", {"note": "swap the logo"})
    got = [n for n in con.get("/api/notifications").json() if n["kind"] == "approval"]
    assert got[0]["sub"] == "rejected" and got[0]["title"] == "Changes requested" and "swap the logo" in got[0]["message"]


def test_reconnect_and_team_links(api, core, channel):
    r = add(core, "Reconnect huhbyte_demo", kind="reconnect", channel_id=channel["id"])
    t = add(core, "Ana accepted your invite", kind="team")
    items = {n["id"]: n for n in api.get("/api/notifications").json()}
    assert items[r]["link"] == f"#/channel/{channel['id']}?tab=overview" and items[r]["title"] == "Channel needs reconnecting"
    assert items[t]["link"] == "#/settings?section=team"


def test_prefs_get_set_and_effect(api, core):
    p = api.get("/api/notifications/prefs").json()
    assert p["prefs"]["sent"] == {"in_app": True, "email": False} and p["prefs"]["mention"]["email"] is True
    assert "failed" in p["kinds"]
    r = api.put("/api/notifications/prefs", {"prefs": {"sent": {"in_app": False}}})
    assert r.status_code == 200 and r.json()["prefs"]["sent"] == {"in_app": False, "email": False}
    add(core, "Sent", kind="sent")
    add(core, "Failed: x")
    assert [n["kind"] for n in api.get("/api/notifications").json()] == ["failed"]
    assert summary(api)["by_kind"] == {"failed": 1}


@pytest.mark.parametrize("body", [{}, {"prefs": []}, {"prefs": {"nope": {"in_app": True}}}, {"prefs": {"sent": {"in_app": "no"}}},
                                  {"prefs": {"sent": {"push": True}}}, {"prefs": {"sent": True}}])
def test_prefs_bad_bodies_are_400(api, body):
    assert api.put("/api/notifications/prefs", body).status_code == 400


def test_email_pref_respected_by_notify_user(app, api, core, monkeypatch):
    ed = member(app, api, "editor", name="Eddie")
    uid = ed.get("/api/me").json()["user"]["id"]
    sent = []
    monkeypatch.setattr(teams, "email_later", lambda to, subj, body: sent.append(to))
    with core.db.session() as s:
        teams.notify_user(s, uid, "you were mentioned", kind="mention")
    assert len(sent) == 1
    assert ed.put("/api/notifications/prefs", {"prefs": {"mention": {"email": False}}}).status_code == 200
    with core.db.session() as s:
        teams.notify_user(s, uid, "you were mentioned again", kind="mention")
    assert len(sent) == 1
    # preferences are per teammate: the owner's are untouched
    assert api.get("/api/notifications/prefs").json()["prefs"]["mention"]["email"] is True


def test_registry_parity():
    for aid, path in [("notifications.summary", "/api/notifications/summary"), ("notifications.read", "/api/notifications/{id}/read"),
                      ("notifications.prefs_get", "/api/notifications/prefs"), ("notifications.prefs_set", "/api/notifications/prefs"),
                      ("notifications.read_all", "/api/notifications/read"), ("notifications.list", "/api/notifications")]:
        a = reg.BY_ID[aid]
        assert a.path == path and a.mcp and a.agent_visible()
        assert a.tool in reg.mcp_tool_names()
    assert len([a for a in reg.ACTIONS if a.id == "notifications.list"]) == 1
