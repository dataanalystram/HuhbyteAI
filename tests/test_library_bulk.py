"""Library bulk actions: POST /api/media/bulk, GET /api/media/bulk-usage, GET /api/media/bulk-download."""
import io
import zipfile
from datetime import timedelta

import pytest

from huhqueue import actions as reg
from huhqueue.core import utcnow
from huhqueue.models import Media
from huhqueue.services.media_trash import UNDO_SECONDS, purge_due

from .conftest import future, make_image, upload
from .test_teams import member

COLORS = [(201, 172, 250), (20, 120, 200), (240, 200, 40), (10, 200, 90)]


@pytest.fixture
def files(api, tmp_path):
    out = []
    for i, c in enumerate(COLORS):
        out += upload(api, make_image(tmp_path / f"pic{i}.png", color=c), name="same.png" if i < 2 else None)
    return out


def bulk(cli, **body):
    return cli.post("/api/media/bulk", body)


def ids(items):
    return [m["id"] for m in items]


def schedule_with(api, channel, mid):
    r = api.post("/api/posts", {"caption": "uses a file", "channel_ids": [channel["id"]], "media_ids": [mid],
                                "when": "custom", "scheduled_at": future(240)})
    assert r.status_code == 200, r.text
    return r.json()["targets"][0]


@pytest.mark.parametrize("body", [
    {"action": "tag", "ids": "md_1", "tags": ["x"]},          # ids not a list
    {"action": "tag", "ids": [1, 2], "tags": ["x"]},          # ids not strings
    {"action": "tag", "ids": [], "tags": ["x"]},              # empty
    {"action": "tag", "ids": [f"md_{i}" for i in range(501)], "tags": ["x"]},   # over the cap
    {"action": "explode", "ids": ["md_1"]},                   # unknown action
    {"action": "delete", "ids": ["md_1"], "force": "yes"},    # force not a bool
    {"action": "tag", "ids": ["md_1"], "tags": "x"},          # tags not a list (a string is fine; see below) -> ok shape
    {"action": "tag", "ids": ["md_1"], "tags": [1]},          # tags not strings
    {"action": "tag", "ids": ["md_1"]},                       # tag without tags
    {"action": "move", "ids": ["md_1"]},                      # move without folder
    {"action": "move", "ids": ["md_1"], "folder": 7},         # folder not a string
])
def test_bad_input_is_400(api, body):
    r = bulk(api, **body)
    if body.get("tags") == "x":   # a comma string is accepted (CLI style); the id just isn't found
        assert r.status_code == 200 and r.json()["results"][0]["error"] == "not_found"
    else:
        assert r.status_code == 400, r.text


def test_tag_untag_set_and_move(api, files):
    a, b = ids(files)[:2]
    r = bulk(api, action="tag", ids=[a, b, "md_nope"], tags=["Launch", "q4"]).json()
    assert r["count"] == 2 and r["failed"] == 1
    assert r["results"][2] == {"id": "md_nope", "ok": False, "error": "not_found"}
    assert bulk(api, action="untag", ids=[a], tags=["q4"]).json()["results"][0]["tags"] == ["launch"]
    assert bulk(api, action="set_tags", ids=[b], tags=["only"]).json()["results"][0]["tags"] == ["only"]
    assert bulk(api, action="move", ids=[a, b], folder=" launches / 2026 ").json()["count"] == 2
    listed = {m["id"]: m for m in api.get("/api/media?folder=launches/2026").json()}
    assert set(listed) == {a, b} and listed[a]["tags"] == ["launch"]
    assert bulk(api, action="move", ids=[a], folder="").json()["results"][0]["folder"] == ""


def test_delete_goes_to_trash_with_undo_then_purge(api, app, core, files):
    a, b = ids(files)[:2]
    r = bulk(api, action="delete", ids=[a, b]).json()
    assert r["count"] == 2 and r["undo"] == {"action": "restore", "ids": [a, b], "seconds": UNDO_SECONDS}
    assert a not in ids(api.get("/api/media").json())
    # trashed = gone everywhere: drawer edits, usage, the file itself and the public edge link
    assert api.patch(f"/api/media/{a}", {"title": "x"}).status_code == 404
    assert api.get(f"/api/media/{a}/usage").status_code == 404
    assert api.get(f"/files/{a}").status_code == 404
    assert bulk(api, action="tag", ids=[a], tags=["x"]).json()["results"][0]["error"] == "not_found"
    # undo
    assert bulk(api, action="restore", ids=[a, "md_nope"]).json()["count"] == 1
    assert a in ids(api.get("/api/media").json())
    # b stays trashed; after the undo window the worker purges row + file
    with core.db.session() as s:
        stored = core.settings.media_dir / s.get(Media, b).stored_name
    assert stored.exists()
    assert purge_due(core, utcnow()) == 0                       # still undoable
    assert purge_due(core, utcnow() + timedelta(seconds=UNDO_SECONDS + 1)) == 1
    with core.db.session() as s:
        assert s.get(Media, b) is None
    assert not stored.exists()
    assert bulk(api, action="restore", ids=[b]).json()["results"][0]["error"] == "not_found"


def test_public_edge_link_404_when_trashed(api, core, edge, files):
    a = files[0]["id"]
    with core.db.session() as s:
        m = s.get(Media, a)
        path = f"/m/{m.public_token}/{m.stored_name}"
    assert edge.get(path).status_code == 200
    bulk(api, action="delete", ids=[a])
    assert edge.get(path).status_code == 404


def test_delete_blocks_media_in_scheduled_posts_unless_forced(api, channel, files):
    used, free = ids(files)[:2]
    schedule_with(api, channel, used)
    u = api.get(f"/api/media/bulk-usage?ids={used},{free},md_nope").json()
    assert (u["count"], u["not_found"], u["used"], u["in_scheduled_posts"], u["blocked"]) == (2, 1, 1, 1, 0)
    r = bulk(api, action="delete", ids=[used, free]).json()
    res = {x["id"]: x for x in r["results"]}
    assert res[free]["ok"] and not res[used]["ok"] and res[used]["error"] == "in_use" and res[used]["unsent"] == 1
    r = bulk(api, action="delete", ids=[used], force=True).json()
    assert r["count"] == 1 and r["results"][0]["was_used"] == 1


def test_bulk_usage_bad_ids(api):
    assert api.get("/api/media/bulk-usage").status_code == 400
    assert api.get("/api/media/bulk-usage?ids=" + ",".join(f"md_{i}" for i in range(501))).status_code == 400


def test_roles_viewer_refused_contributor_cannot_force(app, api, channel, files):
    used, free = ids(files)[:2]
    schedule_with(api, channel, used)
    viewer = member(app, api, "viewer")
    assert bulk(viewer, action="tag", ids=[free], tags=["x"]).status_code == 403
    con = member(app, api, "contributor")
    r = bulk(con, action="delete", ids=[used], force=True).json()
    assert r["results"][0]["error"] == "in_use" and "editors" in r["results"][0]["message"]
    assert bulk(con, action="delete", ids=[free]).json()["count"] == 1


def test_restricted_teammate_never_sees_or_breaks_hidden_channel_posts(app, api, channel, files):
    other = api.post("/api/connect/fake/token", {"access_token": "tok-5678", "username": "hidden_chan"}).json()
    used = files[0]["id"]
    t = schedule_with(api, other, used)
    ed = member(app, api, "editor", access={other["id"]: "none"})
    u = ed.get(f"/api/media/bulk-usage?ids={used}").json()
    assert u["items"][0]["uses"] == 0 and u["items"][0]["blocked"] is True
    assert t["id"] not in str(u)
    r = bulk(ed, action="delete", ids=[used], force=True).json()
    assert r["results"][0]["error"] == "in_use" and t["id"] not in str(r)
    assert used in ids(api.get("/api/media").json())


def test_bulk_download_zip(api, files):
    a, b, c = ids(files)[:3]
    r = api.get(f"/api/media/bulk-download?ids={a},{b},{c},md_nope")
    assert r.status_code == 200 and r.headers["content-type"] == "application/zip"
    names = zipfile.ZipFile(io.BytesIO(r.content)).namelist()
    assert len(names) == 3 and "same.png" in names and "same (2).png" in names
    assert api.get("/api/media/bulk-download?ids=md_nope").status_code == 404
    assert api.get("/api/media/bulk-download?ids=").status_code == 400


def test_worker_tick_purges_trash(api, app, core, files):
    a = files[0]["id"]
    bulk(api, action="delete", ids=[a])
    stats = app.state.worker.tick(utcnow() + timedelta(seconds=UNDO_SECONDS + 5)) if hasattr(app.state, "worker") else None
    if stats is None:
        from huhqueue.worker import Worker
        stats = Worker(core).tick(utcnow() + timedelta(seconds=UNDO_SECONDS + 5))
    assert stats["media_purged"] == 1


def test_registry_and_mcp(api):
    a = reg.BY_ID["media.bulk"]
    assert a.risk == "destructive" and a.path == "/api/media/bulk" and a.mcp
    assert "media_bulk" in reg.mcp_tool_names() and "media_bulk_usage" in reg.mcp_tool_names()
    assert not reg.BY_ID["media.bulk_download"].mcp   # binary download (MCP_EXEMPT)


def test_viewer_cannot_edit_or_delete_media_single_routes(app, api, files):
    """Regression: '/api/me' as a bare prefix matched '/api/media…', so teammates skipped the role check on the library."""
    from huhqueue.teams import self_service
    assert self_service("/api/me") and self_service("/api/notifications/3/read") and self_service("/api/account/2fa/setup")
    assert not self_service("/api/media/md_1") and not self_service("/api/media-folders") and not self_service("/api/mediabulk")
    viewer = member(app, api, "viewer")
    mid = files[0]["id"]
    assert viewer.get("/api/media").status_code == 200
    assert viewer.patch(f"/api/media/{mid}", {"title": "x"}).status_code == 403
    assert viewer.delete(f"/api/media/{mid}").status_code == 403
    assert mid in ids(api.get("/api/media").json())


def test_stale_download_zips_are_swept(core):
    import os
    from huhqueue.services.media_trash import sweep_zips
    old = core.settings.media_dir / ".zip-out-old.zip"
    new = core.settings.media_dir / ".zip-out-new.zip"
    old.write_bytes(b"x"); new.write_bytes(b"y")
    t = utcnow().timestamp() - 7200
    os.utime(old, (t, t))
    assert sweep_zips(core, utcnow()) == 1 and not old.exists() and new.exists()


def test_json_column_searches_raise_no_sqlalchemy_deprecation(api, tmp_path):
    """LIKE on a JSON-typed column is deprecated in SQLAlchemy and will raise InvalidRequestError: cast to text first."""
    import warnings

    from sqlalchemy.exc import SADeprecationWarning
    m = upload(api, make_image(tmp_path / "a.png"))[0]
    with warnings.catch_warnings():
        warnings.simplefilter("error", SADeprecationWarning)
        assert api.get(f"/api/media/{m['id']}/usage").status_code == 200    # Post/Idea.media_ids, PostTarget JSON
        assert api.get("/api/media", params={"q": "a", "tag": "x"}).status_code == 200    # Media.tags
        assert api.get("/api/posts", params={"tag": "x"}).status_code == 200    # Post.tags
