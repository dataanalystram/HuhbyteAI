"""Composer v2: preflight counters and one-click fixes, link unfurl (netguard), several times, input validation,
media EXIF stripping and channel scoping for teammates."""
import io

import pytest
import respx
from PIL import Image

from huhqueue import netguard
from huhqueue.services import composer as comp
from huhqueue.services import unfurl as unfurl_svc


def _channel(api, provider="fake", username="demo"):
    r = api.post(f"/api/connect/{provider}/token", {"access_token": f"tok-{username}", "username": username})
    assert r.status_code == 200, r.text
    return r.json()["id"]


@pytest.fixture
def cid(api):
    return _channel(api)


def test_preflight_counts_and_offers_a_trim_fix(api, cid):
    cap = "word " * 150      # 750 chars > fake limit 500
    r = api.post("/api/compose/preflight", {"caption": cap, "channel_ids": [cid]})
    assert r.status_code == 200, r.text
    ch = r.json()["channels"][cid]
    assert ch["counters"]["over"] and ch["counters"]["limit"] == 500 and ch["counters"]["chars"] == 750
    issue = next(i for i in ch["issues"] if i["code"] == "caption_too_long")
    trim = next(f for f in issue["fixes"] if f["kind"] == "caption")
    assert len(trim["caption"]) <= 500 and trim["caption"].endswith("\u2026") and trim["channel_id"] == cid
    # the fixed caption passes
    r2 = api.post("/api/compose/preflight", {"caption": trim["caption"], "channel_ids": [cid]}).json()
    assert not [i for i in r2["channels"][cid]["issues"] if i["code"] == "caption_too_long"]
    assert r.json()["ok"] is False and r2["ok"] is True


def test_thread_split_fix_for_thread_networks(api, cid):
    cap = ("This is a sentence that goes on. " * 30).strip()
    ch = api.post("/api/compose/preflight", {"caption": cap, "channel_ids": [cid]}).json()["channels"][cid]
    fixes = [f for i in ch["issues"] for f in i["fixes"]]
    th = next(f for f in fixes if f["kind"] == "thread")
    assert len(th["thread"]) >= 1 and th["caption"]


def test_hashtag_fix_keeps_house_limit(api, cid):
    cap = "Big news " + " ".join(f"#t{i}" for i in range(9))
    ch = api.post("/api/compose/preflight", {"caption": cap, "channel_ids": [cid]}).json()["channels"][cid]
    assert ch["counters"]["hashtags"] == 9 and ch["counters"]["house_hashtag_limit"] == 5
    fix = next(f for i in ch["issues"] if i["code"] == "brand_hashtags" for f in i["fixes"])
    assert fix["caption"] == "Big news #t0 #t1 #t2 #t3 #t4"


def test_preflight_per_network_caption_wins(api, cid):
    r = api.post("/api/compose/preflight", {"caption": "x" * 900, "channel_ids": [cid],
                                            "channels": [{"channel_id": cid, "caption": "short"}]}).json()
    assert r["channels"][cid]["counters"]["chars"] == 5 and r["channels"][cid]["custom_caption"]


def test_preflight_reports_first_link(api, cid):
    r = api.post("/api/compose/preflight", {"caption": "read https://ex.com/post. now", "channel_ids": [cid]}).json()
    assert r["link"] == "https://ex.com/post"


@pytest.mark.parametrize("body", [
    {"channel_ids": "abc"}, {"channel_ids": [1, 2]}, {"channel_ids": ["a"] * 51}, {"media_ids": "m"},
    {"caption": 5}, {"options": []}, {"channels": {"a": 1}}, {"channels": [{"caption": "x"}]},
    {"channels": [{"channel_id": "a", "options": "x"}]}, {"tags": [None]},
])
def test_preflight_bad_types_are_400(api, body):
    assert api.post("/api/compose/preflight", body).status_code == 400


def test_preflight_unknown_channel_is_400_not_500(api):
    assert api.post("/api/compose/preflight", {"channel_ids": ["ch_nope"]}).status_code == 400


def test_trim_to_respects_weighted_length():
    from huhqueue.connectors.x import weighted_len
    t = comp.trim_to("hello world " * 40 + "https://example.com/" + "a" * 50, 280, weighted_len)
    assert weighted_len(t) <= 280


def test_keep_hashtags_tidies_spaces():
    assert comp.keep_hashtags("a #b #c #d\n\n#e", 2) == "a #b #c"


@respx.mock
def test_unfurl_reads_og_tags(api):
    unfurl_svc._cache.clear()
    respx.get("https://ex.com/article").respond(200, headers={"content-type": "text/html"}, html=(
        '<html><head><meta property="og:title" content="Big &amp; News"><meta property="og:description" content="D">'
        '<meta property="og:image" content="/i.jpg"><meta property="og:site_name" content="Ex"></head></html>'))
    r = api.post("/api/compose/unfurl", {"url": "https://ex.com/article"})
    assert r.status_code == 200, r.text
    assert r.json() | {} == {**r.json(), "title": "Big & News", "description": "D", "image": "https://ex.com/i.jpg",
                             "site_name": "Ex", "ok": True}


def test_unfurl_refuses_internal_addresses(api):
    for u in ("http://169.254.169.254/latest/meta-data/", "http://127.0.0.1:8787/api/me", "http://localhost/", "ftp://x.com"):
        r = api.post("/api/compose/unfurl", {"url": u})
        assert r.status_code == 400, u


def test_unfurl_private_dns_answer_is_refused(api, monkeypatch):
    unfurl_svc._cache.clear()
    monkeypatch.setattr(netguard, "RESOLVER", lambda h, p: ["10.0.0.9"])
    r = api.post("/api/compose/unfurl", {"url": "https://intranet.example/"})
    assert r.status_code == 400 and "private" in r.json()["detail"]


def test_read_meta_failure_gives_bare_card(monkeypatch):
    unfurl_svc._cache.clear()
    monkeypatch.setattr(netguard, "RESOLVER", lambda h, p: ["10.0.0.9"])
    r = unfurl_svc.read_meta("https://intranet.example/", use_cache=False)
    assert r["ok"] is False and r["title"] == "https://intranet.example/"


def test_unfurl_bad_body_is_400(api):
    assert api.post("/api/compose/unfurl", {"url": 5}).status_code == 400
    assert api.post("/api/compose/unfurl", {}).status_code == 400


def test_schedule_many_makes_one_post_per_time(api, cid):
    r = api.post("/api/compose/schedule-many", {"caption": "Hello there", "channel_ids": [cid],
                                                "times": ["2031-01-05T09:00", "2031-01-06T13:00", "2031-01-07T18:00"]})
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["scheduled"] == 3 and j["failed"] == 0
    posts = api.get(f"/api/posts?channel_id={cid}&status=scheduled").json()
    assert len(posts) == 3


def test_schedule_many_keeps_the_daily_rate_guard_per_time(api, cid):
    j = api.post("/api/compose/schedule-many", {"caption": "Same day", "channel_ids": [cid],
                                                "times": ["2031-03-05T09:00", "2031-03-05T13:00", "2031-03-05T18:00"]}).json()
    assert j["scheduled"] == 2 and j["failed"] == 1 and j["results"][2]["status"] == 409


def test_schedule_many_reports_duplicate_media_per_time(api, cid, image_file):
    from tests.conftest import upload
    mid = upload(api, image_file)[0]["id"]
    r = api.post("/api/compose/schedule-many", {"caption": "pic", "media_ids": [mid], "channel_ids": [cid],
                                                "times": ["2031-02-01T09:00", "2031-02-02T09:00"]}).json()
    assert r["scheduled"] == 1 and r["failed"] == 1 and "Repeat" in r["results"][1]["error"]


@pytest.mark.parametrize("times", [None, "2031-01-01T09:00", [], [5], ["2031-01-01T09:00"] * 2, [f"2031-01-{d:02d}T09:00" for d in range(1, 23)]])
def test_schedule_many_bad_times_are_400(api, cid, times):
    assert api.post("/api/compose/schedule-many", {"caption": "x", "channel_ids": [cid], "times": times}).status_code == 400


def test_compose_actions_are_registered_with_mcp_tools(api):
    acts = {a["id"]: a for a in api.get("/api/actions").json()["actions"]}
    for k in ("compose.preflight", "compose.unfurl", "compose.schedule_many"):
        assert k in acts


def test_preflight_is_not_written_to_the_audit_log(api, cid):
    before = len(api.get("/api/audit?limit=500").json())
    api.post("/api/compose/preflight", {"caption": "hi", "channel_ids": [cid]})
    assert len(api.get("/api/audit?limit=500").json()) == before


def _jpeg_with_gps() -> bytes:
    im = Image.new("RGB", (40, 30), (200, 100, 50))
    ex = Image.Exif()
    ex[0x010F] = "SpyCam"            # Make
    ex[0x0112] = 6                   # Orientation: rotate 90
    gps = {1: "N", 2: (53.0, 20.0, 0.0), 3: "W", 4: (6.0, 15.0, 0.0)}
    ex[0x8825] = gps
    buf = io.BytesIO()
    im.save(buf, "JPEG", exif=ex)
    return buf.getvalue()


def test_uploaded_jpeg_loses_exif_and_gps_but_keeps_orientation(core, tmp_path):
    from huhqueue.services import media as media_svc
    p = tmp_path / "geo.jpg"
    p.write_bytes(_jpeg_with_gps())
    with Image.open(p) as im:
        assert im.getexif().get(0x8825) is not None
    m = media_svc.save_file(core, p, "geo.jpg")
    stored = core.settings.media_dir / m.stored_name
    with Image.open(stored) as im:
        assert not im.getexif() and "exif" not in im.info
        assert im.size == (30, 40)          # orientation was applied to the pixels
    assert m.sha256 == media_svc.file_sha256(stored)


def test_unstrippable_image_is_refused(core, tmp_path, monkeypatch):
    from huhqueue.services import media as media_svc
    p = tmp_path / "geo.jpg"
    p.write_bytes(_jpeg_with_gps())

    def fail(*a, **k):
        raise OSError("disk full")
    monkeypatch.setattr(Image.Image, "save", fail)
    with pytest.raises(media_svc.MediaError, match="location"):
        media_svc.save_file(core, p, "geo.jpg")


def test_media_from_url_refuses_internal_hosts(api):
    for u in ("http://127.0.0.1:8787/x.png", "http://169.254.169.254/latest/meta-data/x.png", "http://localhost/a.jpg"):
        r = api.post("/api/media/from-url", {"url": u})
        assert r.status_code == 400 and "Download failed" in str(r.json()["detail"]), (u, r.text)


def test_teammate_cannot_reach_a_hidden_channel_through_channels_variants(app, api, channel):
    """channels[] (per-network variants) names channels too: it is scoped like channel_ids (was skipped before)."""
    from tests.test_teams import member
    other = api.post("/api/connect/fake/token", {"access_token": "tok-hid", "username": "hidden_brand"}).json()
    ed = member(app, api, "editor", access={other["id"]: "none"}, name="Vee")
    r = ed.post("/api/posts", {"caption": "sneaky", "when": "draft", "channels": [{"channel_id": other["id"]}]})
    assert r.status_code == 403, r.text
    assert not [p for p in api.get(f"/api/posts?channel_id={other['id']}").json() if p["caption"] == "sneaky"]
    r = ed.post("/api/compose/preflight", {"caption": "x", "channel_ids": [other["id"]]})
    assert r.status_code == 403        # a channel the request names directly: 403, checked before anything else
    r = ed.post("/api/compose/schedule-many", {"caption": "x", "channel_ids": [other["id"]], "times": ["2031-01-01T09:00"]})
    assert r.status_code == 403
    ok = ed.post("/api/compose/preflight", {"caption": "fine", "channel_ids": [channel["id"]]})
    assert ok.status_code == 200 and channel["id"] in ok.json()["channels"]
