"""Fixes from the MCP + API audit (docs/AUDIT_MCP_API_2026-12.md). Each request below answered 500 on main."""
import pytest


@pytest.mark.parametrize("method,path,body", [
    ("post", "/api/utm/preview", {"url": 9}),
    ("post", "/api/links", {"url": 9}),
    ("post", "/api/rss/check", {"url": 9}),
    ("post", "/api/oauth/complete", {"url": 9}),
    ("post", "/api/threads/split", {"text": 7}),
    ("post", "/api/threads/split", {"text": "hello", "limit": "abc"}),
    ("put", "/api/views", {"items": "x"}),
    ("put", "/api/views", {"items": ["a", "b"]}),
    ("put", "/api/idea-columns", {"items": "x"}),
    ("put", "/api/idea-columns", {"columns": [{"id": 1}]}),
])
def test_wrong_types_answer_400(api, method, path, body):
    r = getattr(api, method)(path, body)
    assert r.status_code == 400, (path, r.status_code, r.text)


def test_comment_reply_wrong_type_is_400(api):
    assert api.post("/api/comments/cm_missing/reply", {"text": 7}).status_code == 400


@pytest.mark.parametrize("method,path", [("delete", "/api/channels/ch_missing"), ("post", "/api/channels/ch_missing/refresh-profile")])
def test_missing_channel_is_404(api, method, path):
    r = getattr(api, method)(path)
    assert r.status_code == 404, r.text


def test_safety_net_turns_type_errors_into_400(app, api):
    from fastapi import Body

    @app.post("/api/_audit_probe")
    def probe(payload: dict = Body(...)):
        return {"n": payload["x"].strip()}   # an int here raises AttributeError
    r = api.post("/api/_audit_probe", {"x": 5})
    assert r.status_code == 400 and r.json()["detail"]["code"] == "bad_input"


def test_best_times_recommend_terminates_when_the_spread_cell_is_taken(core):
    """recommend() looped forever (100% CPU, request never answered) when the evenly-spread fallback hit a picked cell."""
    import threading
    from huhqueue.api import pro_content
    from huhqueue.models import Channel
    with core.db.session() as s:
        ch = Channel(provider="fake", external_id="x1", username="u", display_name="u", timezone="UTC")
        s.add(ch)
        s.flush()
        out = {}
        orig = pro_content.RESEARCH
        pro_content.RESEARCH = {"fake": [(1, 9)], "instagram": [(1, 9)]}   # len(picks)=1 -> (1, 9): already taken
        try:
            t = threading.Thread(target=lambda: out.update(pro_content.recommend(s, ch, 5)), daemon=True)
            t.start()
            t.join(5)
        finally:
            pro_content.RESEARCH = orig
        assert not t.is_alive(), "recommend() did not finish"
        assert len(out["times"]) == 5


def test_mcp_destructive_actions_need_preview_and_confirm(app, api, channel):
    """Over MCP, deleting a post or disconnecting a channel ran at once on main (only public actions asked first)."""
    from .test_mcp_cli import call, mcp_for
    raw = api.post("/api/tokens", {"name": "claude", "scopes": ["read", "write", "publish", "comments", "admin"]}).json()["token"]
    srv = mcp_for(app, raw)
    tid = api.post("/api/posts", {"caption": "draft", "channel_ids": [channel["id"]], "when": "draft"}).json()["targets"][0]["id"]
    _, pre = call(srv, "post_delete", {"id": tid})
    assert pre["status"] == "needs_confirmation" and pre["preview"]["risk"] == "destructive"
    assert "cannot be undone" in pre["message"]
    assert api.get(f"/api/targets/{tid}").status_code == 200            # still there
    _, done = call(srv, "post_delete", {"id": tid, "confirm_token": pre["confirm_token"]})
    assert done["status"] == "done"
    assert api.get(f"/api/targets/{tid}").status_code == 404
    _, pre2 = call(srv, "channel_disconnect", {"id": channel["id"]})
    assert pre2["status"] == "needs_confirmation"
    assert api.get(f"/api/channels/{channel['id']}").status_code == 200
    # plain REST with the same token (a script, not an MCP tool call) is unchanged
    from fastapi.testclient import TestClient
    c = TestClient(app, headers={"Authorization": f"Bearer {raw}"})
    tid2 = api.post("/api/posts", {"caption": "d2", "channel_ids": [channel["id"]], "when": "draft"}).json()["targets"][0]["id"]
    assert c.delete(f"/api/targets/{tid2}").status_code == 200


def test_mcp_server_info_uses_the_brand(app, api):
    from .test_mcp_cli import mcp_for, rpc
    raw = api.post("/api/tokens", {"name": "c", "scopes": ["read"]}).json()["token"]
    info = rpc(mcp_for(app, raw), "initialize", {"protocolVersion": "2025-06-18"})["result"]["serverInfo"]
    assert info["title"] == "HuhbyteAI" and info["name"] == "huhqueue"


def test_mcp_tool_names_match_tools_list():
    """/llms.txt and the token tool picker list only names tools/list really offers (no channel_list next to list_channels)."""
    from huhqueue import actions as reg
    names = reg.mcp_tool_names()
    assert len(names) == len(set(names))
    for classic, aid in reg.LEGACY_TOOLS.items():
        assert classic in names and reg.BY_ID[aid].tool not in names, aid
    assert "channel_list" not in names and "list_channels" in names


def test_llms_txt_lists_no_aliases(api):
    txt = api.get("/llms.txt").text
    assert "`list_channels`" in txt and "`channel_list`" not in txt


def test_token_tools_accept_old_alias_names(api):
    r = api.post("/api/tokens", {"name": "t", "scopes": ["read"], "tools": ["channel_list"]})
    assert r.status_code == 200 and r.json()["tools"] == ["list_channels"]
    assert api.post("/api/tokens", {"name": "t", "scopes": ["read"], "tools": "channel_list"}).status_code == 400


def test_delete_missing_token_is_404(api):
    assert api.delete("/api/tokens/tok_missing").status_code == 404


def test_expired_network_login_says_reconnect(app, api):
    from huhqueue.connectors import AuthError

    @app.get("/api/_audit_auth_probe")
    def probe():
        raise AuthError("Error validating access token: Session has expired", code="190")
    r = api.get("/api/_audit_auth_probe")
    d = r.json()["detail"]
    assert r.status_code == 409 and d["code"] == "reconnect_channel" and d["network_code"] == "190"
    assert "Reconnect this channel" in d["message"] and d["reconnect"] == "#/channels"


def test_action_ids_are_unique_after_feature_modules_register(app):
    from huhqueue import actions as reg
    ids = [a.id for a in reg.ACTIONS]
    assert len(ids) == len(set(ids)), sorted({i for i in ids if ids.count(i) > 1})
    assert all(reg.BY_ID[a.id] is a for a in reg.ACTIONS)


def test_tools_list_has_no_duplicates(api):
    tools = [a["tool"] for a in api.get("/api/actions").json()["actions"] if a.get("mcp")]
    assert len(tools) == len(set(tools))


def test_mentions_sync_with_a_dead_token_says_reconnect(api, core, monkeypatch):
    """Audit 2026-12: an Instagram 190 (invalid token) on mentions sync answered a bare 502."""
    from huhqueue.connectors import AuthError
    from huhqueue.models import Channel
    from huhqueue.services import community as community_svc
    ch = api.post("/api/connect/fake/token", {"access_token": "tok-dead", "username": "dead"}).json()

    def boom(core_, cid):
        raise AuthError("Instagram error 190: Invalid OAuth access token", code="190")
    monkeypatch.setattr(community_svc, "sync_mentions", boom)
    r = api.post(f"/api/channels/{ch['id']}/mentions/sync")
    assert r.status_code == 409 and r.json()["detail"]["code"] == "reconnect_channel", r.text
    with core.db.session() as s:
        assert s.get(Channel, ch["id"]).status == "needs_reconnect"
    assert api.post("/api/channels/ch_missing/mentions/sync").status_code == 404


@pytest.mark.parametrize("method,path", [
    ("delete", "/api/channel-groups/grp_missing"), ("delete", "/api/ideas/idea_missing"), ("delete", "/api/media/med_missing"),
    ("get", "/api/posts/post_missing/notes"), ("get", "/api/posts/post_missing/revisions"), ("get", "/api/targets/tgt_missing/events"),
])
def test_more_missing_ids_are_404(api, method, path):
    """Audit 2026-12: these answered 200 for an id that does not exist."""
    r = getattr(api, method)(path)
    assert r.status_code == 404, (path, r.status_code, r.text)
