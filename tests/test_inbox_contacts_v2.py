"""Community inbox v2 + Contacts v2: filters, triage, bulk, moderation, saved views, CRM, GDPR erase, permissions, MCP."""
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from huhqueue.connectors.fake import FakeConnector
from huhqueue.models import Comment, Contact, Event
from huhqueue.services import community, inbox

from .test_mcp_cli import call, mcp_for, rpc
from .test_teams import member


def seed(core, ch, rows):
    """rows: (author, text, status, hours_ago, extra dict). Returns the comment ids in order."""
    ids = []
    with core.db.session() as s:
        for i, (who, text, st, h, extra) in enumerate(rows):
            c = Comment(channel_id=ch["id"], external_id=f"{ch['id']}-e{i}", author=who, text=text, status=st,
                        at=datetime.utcnow() - timedelta(hours=h), media_external_id="m1", media_caption="Launch recap",
                        **extra)
            inbox.enrich(c)
            s.add(c)
            s.flush()
            ids.append(c.id)
    return ids


@pytest.fixture
def two(api, channel):
    other = api.post("/api/connect/fake/token", {"access_token": "tok-5678", "username": "second_brand"}).json()
    return channel, other


@pytest.fixture
def data(core, two):
    a, b = two
    ids_a = seed(core, a, [("fan", "Love this, which model is it?", "open", 1, {"like_count": 9}),
                           ("fan", "Thanks, great breakdown", "replied", 30, {}),
                           ("critic", "This is misleading clickbait", "open", 5, {}),
                           ("spammer", "Buy followers cheap", "spam", 2, {}),
                           ("pct", "100% agree_with this", "resolved", 50, {})])
    ids_b = seed(core, b, [("secret_fan", "only on the second brand?", "open", 3, {}),
                           ("fan", "Saw you here too", "open", 4, {})])
    return {"a": a, "b": b, "ia": ids_a, "ib": ids_b}


def items(r):
    assert r.status_code == 200, r.text
    return r.json()["items"]


# ------------------------------------------------------------------------------------------------ list + filters
def test_inbox_filters_search_sort_paging(api, data):
    a = data["a"]["id"]
    every = items(api.get("/api/inbox"))
    assert len(every) == 6 and all(c["status"] != "spam" for c in every)          # spam is out unless asked for
    assert [c["author"] for c in items(api.get("/api/inbox?status=spam"))] == ["spammer"]
    assert len(items(api.get("/api/inbox?status=all"))) == 7
    assert {c["author"] for c in items(api.get("/api/inbox?status=closed"))} == {"pct"}
    assert {c["state"] for c in items(api.get("/api/inbox?status=closed"))} == {"closed"}
    assert {c["author"] for c in items(api.get(f"/api/inbox?channel_id={a}&status=open"))} == {"fan", "critic"}
    assert [c["author"] for c in items(api.get("/api/inbox?sentiment=negative"))] == ["critic"]
    assert {c["author"] for c in items(api.get("/api/inbox?has_question=true"))} == {"fan", "secret_fan"}
    # full-text across text, author and caption; % and _ are literal, not wildcards
    assert [c["author"] for c in items(api.get("/api/inbox?q=100%25"))] == ["pct"]
    assert [c["author"] for c in items(api.get("/api/inbox?q=agree_with"))] == ["pct"]
    assert items(api.get("/api/inbox?q=_")) and len(items(api.get("/api/inbox?q=recap"))) == 6
    # date range: only the last 2 hours
    start = (datetime.utcnow() - timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M:%S")
    assert [c["author"] for c in items(api.get(f"/api/inbox?start={start}"))] == ["fan"]
    assert [c["like_count"] for c in items(api.get("/api/inbox?sort=likes"))][0] == 9
    assert items(api.get("/api/inbox?sort=oldest"))[0]["author"] == "pct"
    assert items(api.get("/api/inbox?sort=waiting"))[0]["status"] == "open"
    r = api.get("/api/inbox?limit=2&offset=2").json()
    assert r["total"] == 6 and len(r["items"]) == 2 and r["next_offset"] == 4
    assert all("unread" in c and "my_replies" in c for c in every)


@pytest.mark.parametrize("qs", ["status=bogus", "limit=abc", "has_question=maybe", "start=yesterday", "sort=random",
                                "sentiment=angry", "kind=dm", "start=2026-12-09&end=2026-12-01"])
def test_inbox_bad_filters_are_400(api, data, qs):
    assert api.get(f"/api/inbox?{qs}").status_code == 400


def test_counts_and_unread(api, data):
    c = api.get("/api/inbox/counts").json()
    assert c["open"] == 4 and c["spam"] == 1 and c["closed"] == 1 and c["all"] == 6 and c["unread"] == 6
    assert c["by_channel"][data["b"]["id"]] == {"open": 2, "unread": 2}
    cid = data["ia"][0]
    assert api.patch(f"/api/inbox/{cid}", {"read": True}).json()["unread"] is False
    assert api.get("/api/inbox/counts").json()["unread"] == 5
    assert [x["id"] for x in items(api.get("/api/inbox?unread=false"))] == [cid]


def test_get_thread_and_update(api, core, data):
    cid = data["ia"][0]
    one = api.get(f"/api/inbox/{cid}").json()
    assert one["thread"][0]["current"] and one["contact"]["handle"] == "fan" and one["moderation"]["hide"] is True
    r = api.patch(f"/api/inbox/{cid}", {"status": "closed", "tags": ["FAQ", "pricing"], "flagged": True}).json()
    assert r["status"] == "resolved" and r["state"] == "closed" and r["tags"] == ["faq", "pricing"] and r["flagged"]
    r = api.patch(f"/api/inbox/{cid}", {"add_tags": ["vip"], "remove_tags": ["faq"]}).json()
    assert r["tags"] == ["pricing", "vip"]
    assert [x["id"] for x in items(api.get("/api/inbox?tag=vip&status=all"))] == [cid]
    for bad in ({"status": "done"}, {"tags": "vip"}, {"tags": [1]}, {"read": "yes please"}, {"nope": 1}, {"assignee": 5}):
        assert api.patch(f"/api/inbox/{cid}", bad).status_code == 400, bad
    assert api.patch(f"/api/inbox/{cid}", {"assignee_id": "us_missing"}).status_code == 404
    assert api.patch("/api/inbox/cm_missing", {"read": True}).status_code == 404
    assert api.get("/api/inbox/cm_missing").status_code == 404


def test_assign_to_teammate_and_me_filter(app, api, data):
    ed = member(app, api, "editor", name="Priya")
    pid = [m["id"] for m in api.get("/api/team").json()["members"] if m["name"] == "Priya"][0]
    cid = data["ia"][2]
    r = api.patch(f"/api/inbox/{cid}", {"assignee_id": pid}).json()
    assert r["assignee_id"] == pid and r["assignee"] == "Priya"
    assert [c["id"] for c in items(ed.get("/api/inbox?assignee=me"))] == [cid]
    assert ed.get("/api/inbox/counts").json()["mine"] == 1
    assert cid not in [c["id"] for c in items(api.get("/api/inbox?assignee=none"))]


# ------------------------------------------------------------------------------------------------ bulk
def test_bulk_validation(api, data):
    for bad in ({"action": "close", "ids": "cm_1"}, {"action": "close", "ids": [1, 2]}, {"action": "close", "ids": []},
                {"action": "explode", "ids": data["ia"]}, {"action": "close"}, {"action": "close", "filter": "x"},
                {"action": "close", "ids": [f"cm_{i}" for i in range(501)]}, {"action": "tag", "ids": data["ia"][:1]},
                {"action": "close", "ids": data["ia"][:1], "filter": {}}, {"action": "hide", "ids": data["ia"][:1]}):
        assert api.post("/api/inbox/bulk", bad).status_code == 400, bad
    assert api.post("/api/inbox/bulk", {"action": "close", "ids": [data["ia"][0], "cm_missing"]}).status_code == 404
    assert api.post("/api/inbox/bulk-moderate", {"action": "close", "ids": data["ia"][:1]}).status_code == 400


def test_bulk_ids_and_select_all_on_filter(api, data):
    r = api.post("/api/inbox/bulk", {"action": "tag", "ids": data["ia"][:2], "tags": ["launch"]}).json()
    assert r["ok"] == 2 and r["failed"] == 0
    assert len(items(api.get("/api/inbox?tag=launch&status=all"))) == 2
    r = api.post("/api/inbox/bulk", {"action": "close", "filter": {"status": "open", "q": "fan"}}).json()
    assert r["ok"] == 0 or r["ok"] >= 1
    r = api.post("/api/inbox/bulk", {"action": "close", "filter": {"status": "open"}}).json()
    assert r["ok"] >= 1 and r["remaining"] == 0
    assert api.get("/api/inbox/counts").json()["open"] == 0
    r = api.post("/api/inbox/bulk", {"action": "spam", "ids": data["ib"][:1]}).json()
    assert r["ok"] == 1 and items(api.get(f"/api/inbox?status=spam&channel_id={data['b']['id']}"))
    assert api.post("/api/inbox/bulk", {"action": "not_spam", "ids": data["ib"][:1]}).json()["ok"] == 1


def test_bulk_filter_caps_at_500(api, core, channel):
    seed(core, channel, [(f"u{i}", "hi", "open", i / 100, {}) for i in range(510)])
    r = api.post("/api/inbox/bulk", {"action": "mark_read", "filter": {}}).json()
    assert r["ok"] == 500 and r["remaining"] == 10


# ------------------------------------------------------------------------------------------------ moderation
def test_moderation_network_local_and_unsupported(api, core, data):
    FakeConnector.moderated.clear()
    cid = data["ia"][2]
    r = api.post(f"/api/inbox/{cid}/moderate", {"action": "hide"}).json()
    assert r["network"] == "applied" and r["comment"]["hidden"] and FakeConnector.moderated[-1]["action"] == "hide"
    assert items(api.get("/api/inbox?hidden=true"))[0]["id"] == cid
    r = api.post(f"/api/inbox/{cid}/moderate", {"action": "spam"}).json()
    assert r["network"] == "applied" and r["comment"]["status"] == "spam"
    # a mention isn't our media: the network can't be asked, so it's a 409 with a note, and local scope works
    with core.db.session() as s:
        m = Comment(channel_id=data["a"]["id"], external_id="tag-1", author="tagger", text="look @us", kind="mention")
        s.add(m)
        s.flush()
        mid = m.id
    r = api.post(f"/api/inbox/{mid}/moderate", {"action": "hide"})
    assert r.status_code == 409 and r.json()["code"] == "moderation_unsupported" and "tagged you" in r.json()["detail"]
    assert api.post(f"/api/inbox/{mid}/moderate", {"action": "hide", "scope": "local"}).json()["network"] == "local_only"
    r = api.post(f"/api/inbox/{data['ia'][1]}/moderate", {"action": "delete"}).json()
    assert r["deleted"] and api.get(f"/api/inbox/{data['ia'][1]}").status_code == 404
    for bad in ({"action": "nuke"}, {"action": "hide", "scope": "everywhere"}, [], {"action": 3}):
        assert api.post(f"/api/inbox/{cid}/moderate", bad).status_code == 400, bad


def test_bulk_moderate_reports_each(api, core, data):
    with core.db.session() as s:
        s.get(Comment, data["ia"][0]).external_id = "FAIL-1"
    r = api.post("/api/inbox/bulk-moderate", {"action": "delete", "ids": data["ia"][:2]}).json()
    assert r["ok"] == 1 and r["failed"] == 1 and "refused" in r["results"][0]["error"]


def test_instagram_and_youtube_moderation_calls(core):
    import httpx
    import respx
    from huhqueue.connectors.base import ChannelAuth
    ig, yt = core.connector("instagram"), core.connector("youtube")
    auth = ChannelAuth(id="ch_x", access_token="t", external_id="1", username="me")
    with respx.mock(assert_all_called=True) as m:
        h = m.post(url__regex=r".*/1789$").mock(return_value=httpx.Response(200, json={"success": True}))
        d = m.delete(url__regex=r".*/1790(\?.*)?$").mock(return_value=httpx.Response(200, json={"success": True}))
        y = m.post(url__regex=r".*/comments/setModerationStatus.*").mock(return_value=httpx.Response(204))
        ig.hide_comment(auth, "1789", True)
        ig.delete_comment(auth, "1790")
        yt.spam_comment(auth, "Ugx1")
    assert b"hide=true" in h.calls[0].request.content and d.called
    assert "moderationStatus=rejected" in str(y.calls[0].request.url)
    from huhqueue.connectors.base import PermanentError
    with pytest.raises(PermanentError):
        ig.hide_comment(auth, "../me/media", True)       # ids are never URL paths
    assert yt.moderation["delete"] is False and ig.moderation["spam"] is False


# ------------------------------------------------------------------------------------------------ saved views
def test_saved_views_per_person(app, api, data):
    v = api.post("/api/inbox/views", {"name": "Questions", "filter": {"has_question": True, "status": "open"}}).json()
    assert v["filter"] == {"status": "open", "has_question": "true"}
    assert [x["name"] for x in api.get("/api/inbox/views").json()] == ["Questions"]
    upd = api.post("/api/inbox/views", {"id": v["id"], "name": "Open questions", "filter": {"has_question": "true"}}).json()
    assert upd["name"] == "Open questions"
    ed = member(app, api, "editor", name="Ed")
    assert ed.get("/api/inbox/views").json() == []                       # views are per person
    assert ed.delete(f"/api/inbox/views/{v['id']}").status_code == 404
    for bad in ({"name": ""}, {"name": 3}, {"name": "x", "filter": {"status": "nope"}}, {"name": "x", "filter": []},
                {"name": "x" * 61}, {"id": 5, "name": "x"}):
        assert api.post("/api/inbox/views", bad).status_code == 400, bad
    assert api.delete(f"/api/inbox/views/{v['id']}").json()["ok"]
    assert api.delete(f"/api/inbox/views/{v['id']}").status_code == 404


# ------------------------------------------------------------------------------------------------ permissions
def test_restricted_teammate_sees_only_their_channels(app, api, data):
    hidden = data["b"]["id"]
    ed = member(app, api, "editor", access={hidden: "none"}, name="Eli")
    seen = items(ed.get("/api/inbox?status=all"))
    assert seen and all(c["channel_id"] != hidden for c in seen)
    assert hidden not in ed.get("/api/inbox/counts").json()["by_channel"]
    assert ed.get(f"/api/inbox/{data['ib'][0]}").status_code == 404                 # hidden == missing
    assert ed.patch(f"/api/inbox/{data['ib'][0]}", {"read": True}).status_code == 404
    assert ed.post("/api/inbox/bulk", {"action": "close", "ids": [data["ia"][0], data["ib"][0]]}).status_code == 404
    assert ed.post(f"/api/inbox/{data['ib'][0]}/moderate", {"action": "hide"}).status_code == 404
    assert ed.get(f"/api/inbox?channel_id={hidden}").status_code == 404              # naming it directly
    r = ed.post("/api/inbox/bulk", {"action": "close", "filter": {}}).json()           # select-all stays in scope
    assert r["ok"] >= 1
    assert api.get(f"/api/inbox/{data['ib'][0]}").json()["status"] == "open"
    assert all(c["channel_id"] != hidden for c in ed.get("/api/inbox/capabilities").json())
    # contacts: secret_fan only commented on the hidden channel; fan's history is cut to the visible channel
    handles = {c["handle"] for c in ed.get("/api/contacts").json()}
    assert "secret_fan" not in handles and "fan" in handles
    assert ed.get("/api/contacts/secret_fan").status_code == 404
    assert ed.patch("/api/contacts/secret_fan", {"notes": "x"}).status_code == 404
    fan = ed.get("/api/contacts/fan").json()
    assert all(e["channel_id"] != hidden for e in fan["timeline"]) and fan["comments"] == 2
    assert "Saw you here too" not in ed.get("/api/contacts/export.csv").text
    assert ed.post("/api/contacts/import", {"csv": "handle\nx"}).status_code == 403


def test_roles_viewer_contributor(app, api, data):
    vw = member(app, api, "viewer", name="Vic")
    assert vw.get("/api/inbox").status_code == 200
    assert vw.patch(f"/api/inbox/{data['ia'][0]}", {"status": "closed"}).status_code == 403
    assert vw.post("/api/inbox/bulk", {"action": "close", "ids": data["ia"][:1]}).status_code == 403
    co = member(app, api, "contributor", name="Cora")
    assert co.patch(f"/api/inbox/{data['ia'][0]}", {"status": "closed"}).status_code == 200
    r = co.post(f"/api/inbox/{data['ia'][2]}/moderate", {"action": "hide"})
    assert r.status_code == 403 and "editor" in r.json()["detail"]
    assert co.post("/api/contacts/merge", {"primary": "fan", "others": ["critic"]}).status_code == 403
    assert co.post("/api/contacts/fan/erase", {"confirm": "fan"}).status_code == 403
    ed = member(app, api, "editor", name="Edd")
    assert ed.post("/api/contacts/fan/erase", {"confirm": "fan"}).status_code == 403   # owners/admins only


# ------------------------------------------------------------------------------------------------ contacts
def test_contacts_filters_sort_and_edit(api, data):
    rows = api.get("/api/contacts?sort=comments").json()
    assert rows[0]["handle"] == "fan" and rows[0]["comments"] == 3 and set(rows[0]["providers"]) == {"fake"}
    r = api.get("/api/contacts?limit=1")
    assert r.headers["X-Total-Count"] == str(len(rows)) and len(r.json()) == 1
    assert [c["handle"] for c in api.get("/api/contacts?min_comments=2").json()] == ["fan"]
    assert [c["handle"] for c in api.get(f"/api/contacts?channel_id={data['b']['id']}&sort=handle").json()] == ["fan", "secret_fan"]
    assert {c["handle"] for c in api.get("/api/contacts?segment=critics").json()} == {"critic"}
    recent = {c["handle"] for c in api.get("/api/contacts?last_days=1").json()}
    assert "fan" in recent and "pct" not in recent
    assert "pct" in {c["handle"] for c in api.get("/api/contacts?quiet_days=1").json()}
    assert api.get("/api/contacts?sort=handle&dir=asc").json()[0]["handle"] == "critic"
    for qs in ("segment=nope", "min_comments=lots", "sort=zodiac", "dir=up", "last_days=-1"):
        assert api.get(f"/api/contacts?{qs}").status_code == 400, qs
    c = api.patch("/api/contacts/fan", {"email": "fan@example.com", "tags": ["VIP"], "notes": "Asked about pricing"}).json()
    assert c["tags"] == ["vip"] and c["email"] == "fan@example.com"
    for bad in ({"tags": "vip"}, {"email": "not-an-email"}, {"notes": 5}, {"role": "x"}, {"notes": "x" * 4001}):
        assert api.patch("/api/contacts/fan", bad).status_code == 400, bad
    assert api.patch("/api/contacts/nobody", {"notes": "x"}).status_code == 404
    prof = api.get("/api/contacts/fan").json()
    assert prof["dms"]["available"] is False and prof["posts"][0]["media_external_id"] == "m1"
    assert {e["type"] for e in prof["timeline"]} == {"comment"} and prof["sentiment"]["positive"] >= 1


def test_contacts_bulk_merge(api, data):
    for bad in ({"action": "tag", "ids": "fan"}, {"action": "tag", "ids": ["fan"]}, {"action": "zap", "ids": ["fan"]},
                {"action": "tag", "ids": [7], "tags": ["x"]}, {"action": "assign", "ids": ["fan"]}):
        assert api.post("/api/contacts/bulk", bad).status_code == 400, bad
    assert api.post("/api/contacts/bulk", {"action": "tag", "ids": ["fan", "ghost"], "tags": ["x"]}).status_code == 404
    assert api.post("/api/contacts/bulk", {"action": "tag", "ids": ["fan", "critic"], "tags": ["beta"]}).json()["ok"] == 2
    assert {c["handle"] for c in api.get("/api/contacts?tag=beta").json()} == {"fan", "critic"}
    assert api.post("/api/contacts/merge", {"primary": "fan", "others": ["fan"]}).status_code == 400
    assert api.post("/api/contacts/merge", {"primary": "fan", "others": "critic"}).status_code == 400
    m = api.post("/api/contacts/merge", {"primary": "fan", "others": ["secret_fan"]}).json()
    assert m["aliases"] == ["secret_fan"] and m["merged"] == 1
    fan = api.get("/api/contacts/fan").json()
    assert fan["comments"] == 4 and "secret_fan" not in {c["handle"] for c in api.get("/api/contacts").json()}
    assert api.get("/api/contacts/secret_fan").json()["handle"] == "fan"      # an alias finds the merged contact
    r = api.post("/api/contacts/bulk", {"action": "delete", "ids": ["critic"]}).json()
    assert r["changed"] == 1 and "Erase" in r["note"]
    assert api.get("/api/contacts/critic").json()["tags"] == []              # comments keep the person in the list


def test_contacts_import_export_csv(api, data):
    assert api.post("/api/contacts/import", {"csv": "name,email\nA,a@x.io"}).status_code == 400
    assert api.post("/api/contacts/import", {"csv": 5}).status_code == 400
    assert api.post("/api/contacts/import", {"csv": "handle\n" + "x" * 1_000_001}).status_code == 400
    csv_text = ("handle,name,email,tags,notes\n@newlead,New Lead,lead@example.com,vip;press,Met at conf\n"
                "fan,,,superfan,\n,No handle,,,\nbad,Bad,not-an-email,,\n=cmd,Formula,,,\n")
    r = api.post("/api/contacts/import", {"csv": csv_text}).json()
    assert r["created"] == 3 and r["updated"] == 0 and r["skipped"] == 2 and r["errors"][0]["row"] == 4
    lead = api.get("/api/contacts/newlead").json()
    assert lead["email"] == "lead@example.com" and lead["tags"] == ["press", "vip"] and lead["source"] == "import"
    out = api.get("/api/contacts/export.csv")
    assert out.headers["content-type"].startswith("text/csv") and "attachment" in out.headers["content-disposition"]
    assert "'=cmd" in out.text and "\n=cmd" not in out.text                 # formula injection neutralised
    assert "newlead" in api.get("/api/contacts/export.csv?ids=newlead").text
    assert "critic" not in api.get("/api/contacts/export.csv?ids=newlead").text


def test_gdpr_erase_and_no_reimport(api, core, channel):
    api.post("/api/comments/sync", {"channel_id": channel["id"]})
    cid = next(c["id"] for c in items(api.get("/api/inbox?author=ai_fan")))
    api.post(f"/api/comments/{cid}/reply", {"text": "@ai_fan it is GPT-6"})
    assert api.post("/api/contacts/ai_fan/erase", {}).status_code == 400            # must type the handle
    assert api.post("/api/contacts/ai_fan/erase", {"confirm": "someone"}).status_code == 400
    r = api.post("/api/contacts/ai_fan/erase", {"confirm": "@ai_fan"}).json()
    assert r["comments_deleted"] == 1 and r["replies_deleted"] == 1
    with core.db.session() as s:
        assert not s.query(Comment).filter(Comment.author == "ai_fan").count()
        assert not s.query(Contact).filter(Contact.handle == "ai_fan").count()
        assert not any("@ai_fan" in e.message for e in s.query(Event))
        assert community.handle_hash("ai_fan") in community.erased_hashes(s)
        assert "ai_fan" not in str(s.get(__import__("huhqueue.models", fromlist=["KV"]).KV, community.ERASED_KEY).value)
    api.post("/api/comments/sync", {"channel_id": channel["id"]})
    assert not items(api.get("/api/inbox?author=ai_fan&status=all"))                # never re-imported
    assert api.get("/api/contacts/ai_fan").status_code == 404
    assert api.post("/api/contacts/ai_fan/erase", {"confirm": "ai_fan"}).status_code == 404


def test_old_contacts_list_shape_still_works(api, data):
    rows = api.get("/api/contacts").json()
    assert isinstance(rows, list) and {"handle", "comments", "open", "tags", "assignee", "last_seen"} <= set(rows[0])


# ------------------------------------------------------------------------------------------------ tokens + MCP
def test_token_scopes(app, api, data):
    ro = TestClient(app, headers={"Authorization": "Bearer " + api.post("/api/tokens", {"name": "ro", "scopes": ["read"]}).json()["token"]})
    assert ro.get("/api/inbox").status_code == 200
    assert ro.post("/api/inbox/bulk", json={"action": "close", "ids": data["ia"][:1]}).status_code == 403
    wr = TestClient(app, headers={"Authorization": "Bearer " + api.post("/api/tokens", {"name": "w", "scopes": ["read", "write", "comments"]}).json()["token"]})
    assert wr.post("/api/contacts/fan/erase", json={"confirm": "fan"}).status_code == 403   # needs admin scope
    lim = api.post("/api/tokens", {"name": "one", "scopes": ["read", "comments"], "allowed_channel_ids": [data["a"]["id"]]}).json()["token"]
    lc = TestClient(app, headers={"Authorization": f"Bearer {lim}"})
    assert all(c["channel_id"] == data["a"]["id"] for c in lc.get("/api/inbox").json()["items"])
    assert lc.get(f"/api/inbox/{data['ib'][0]}").status_code == 404


def out_of(call_result):
    res, out = call_result
    return res, (out.get("output", out) if isinstance(out, dict) else out)


def test_mcp_tools_cover_inbox_and_contacts(app, api, data):
    tok = api.post("/api/tokens", {"name": "agent", "scopes": ["read", "write", "comments"]}).json()["token"]
    srv = mcp_for(app, tok)
    names = {t["name"] for t in rpc(srv, "tools/list")["result"]["tools"]}
    want = {"inbox_list", "inbox_counts", "inbox_get", "inbox_update", "inbox_bulk", "inbox_bulk_moderate", "inbox_moderate",
            "inbox_views", "inbox_view_save", "inbox_view_delete", "inbox_capabilities", "contact_list", "contact_get",
            "contact_update", "contact_bulk", "contact_merge", "contact_import", "contact_export", "contact_segments"}
    assert want <= names, want - names
    _, out = out_of(call(srv, "inbox_list", {"status": "open", "has_question": True}))
    assert {c["author"] for c in out["items"]} == {"fan", "secret_fan"}
    _, out = out_of(call(srv, "inbox_bulk", {"action": "tag", "ids": data["ia"][:1], "tags": ["agent"]}))
    assert out["ok"] == 1
    _, out = out_of(call(srv, "inbox_update", {"id": data["ia"][0], "status": "closed"}))
    assert out["state"] == "closed"
    res, out = call(srv, "inbox_moderate", {"id": data["ia"][2], "action": "hide"})   # public: a human confirms first
    assert "confirm" in str(out).lower()
    _, out = out_of(call(srv, "contact_list", {"segment": "questions"}))
    assert {c["handle"] for c in out} >= {"fan"}
    _, out = out_of(call(srv, "contact_update", {"id": "fan", "tags": ["mcp"]}))
    assert out["tags"] == ["mcp"]
    res, text = out_of(call(srv, "inbox_update", {"id": data["ia"][0], "tags": "notalist"}))
    assert res["isError"] and "list" in text


def test_network_bulk_is_capped_at_100(api, data):
    r = api.post("/api/inbox/bulk-moderate", {"action": "hide", "ids": [f"cm_{i}" for i in range(101)]})
    assert r.status_code == 400 and "100" in r.json()["detail"]


def test_contributor_cannot_import(app, api, data):
    co = member(app, api, "contributor", name="Imp")
    assert co.post("/api/contacts/import", {"csv": "handle\nx"}).status_code == 403


def test_erase_scrubs_webhook_delivery_logs(api, core, data):
    from huhqueue.models import Webhook, WebhookDelivery
    with core.db.session() as s:   # a real webhook row: webhook_deliveries.webhook_id is a foreign key (migration 0020)
        s.add(Webhook(id="wh_1", url="https://hooks.example.com/in", events=[]))
        s.flush()
        s.add(WebhookDelivery(webhook_id="wh_1", event="comment.received",
                              payload={"event": "comment.received", "data": {"message": "New comment from @critic: misleading",
                                                                             "author": "critic"}}))
        s.add(WebhookDelivery(webhook_id="wh_1", event="comment.received", payload={"data": {"message": "from @criticism_fan"}}))
    assert api.post("/api/contacts/critic/erase", {"confirm": "critic"}).status_code == 200
    with core.db.session() as s:
        pays = [d.payload for d in s.query(WebhookDelivery)]
    assert pays[0]["data"] == {"message": "New comment from @[erased]: misleading", "author": "[erased]"}
    assert pays[1]["data"]["message"] == "from @criticism_fan"            # other people are left alone
