"""Unsplash picker: needs a key, searches, imports with credit + download tracking, key lives in App keys."""
import io

import httpx
import respx
from PIL import Image

PHOTO = {"id": "abc123", "width": 4000, "height": 3000, "color": "#333", "alt_description": "a rack of servers",
         "urls": {"raw": "https://images.unsplash.com/photo-1?ixid=x", "small": "https://images.unsplash.com/photo-1?w=400"},
         "links": {"html": "https://unsplash.com/photos/abc123", "download_location": "https://api.unsplash.com/photos/abc123/download"},
         "user": {"name": "Ada Lens", "links": {"html": "https://unsplash.com/@ada"}}}


def _jpeg():
    b = io.BytesIO()
    Image.new("RGB", (64, 48), (10, 20, 30)).save(b, "JPEG")
    return b.getvalue()


def test_needs_a_key(api):
    r = api.get("/api/media/unsplash/search?q=servers")
    assert r.status_code == 400 and "App keys" in r.json()["detail"]["message"]
    keys = api.get("/api/app-keys").json()
    assert keys["unsplash"]["integration"] and not keys["unsplash"]["configured"] and keys["unsplash"]["redirect_uri"] is None


def test_search_and_import(api, core):
    out = api.put("/api/app-keys/unsplash", {"unsplash_access_key": "unsplash-key-123456"}).json()
    assert out["configured"]
    with respx.mock:
        s = respx.get("https://api.unsplash.com/search/photos").mock(return_value=httpx.Response(200, json={"total": 1, "total_pages": 1, "results": [PHOTO]}))
        r = api.get("/api/media/unsplash/search?q=servers&orientation=landscape").json()
        assert s.calls[0].request.headers["Authorization"] == "Client-ID unsplash-key-123456"
        assert s.calls[0].request.url.params["orientation"] == "landscape"
        assert r["results"][0]["credit"] == "Photo by Ada Lens on Unsplash" and "utm_source=huhqueue" in r["results"][0]["photographer_url"]
        respx.get("https://api.unsplash.com/photos/abc123").mock(return_value=httpx.Response(200, json=PHOTO))
        dl = respx.get("https://api.unsplash.com/photos/abc123/download").mock(return_value=httpx.Response(200, json={}))
        img = respx.get(url__startswith="https://images.unsplash.com/photo-1").mock(
            return_value=httpx.Response(200, content=_jpeg(), headers={"content-type": "image/jpeg"}))
        res = api.post("/api/media/unsplash/import", {"id": "abc123"}).json()
        assert dl.called and "w=2160" in str(img.calls[0].request.url)
    m = res["media"]
    assert m["filename"] == "unsplash-abc123.jpg" and m["alt_text"] == "a rack of servers"
    assert m["title"] == "Photo by Ada Lens on Unsplash" and "unsplash" in m["tags"]


def test_rate_limit_message(api):
    api.put("/api/app-keys/unsplash", {"unsplash_access_key": "unsplash-key-123456"})
    with respx.mock:
        respx.get("https://api.unsplash.com/search/photos").mock(return_value=httpx.Response(403))
        r = api.get("/api/media/unsplash/search?q=x")
    assert r.status_code == 400 and "rate limit" in r.json()["detail"]["message"]


def _import_with(api, download_location, resolver=None, monkeypatch=None, extra=None, dl_response=None):
    """Import PHOTO whose links.download_location is replaced; returns (response, download route, extra routes)."""
    photo = {**PHOTO, "links": {**PHOTO["links"], "download_location": download_location}}
    api.put("/api/app-keys/unsplash", {"unsplash_access_key": "unsplash-key-123456"})
    if resolver:
        from huhqueue import netguard
        monkeypatch.setattr(netguard, "RESOLVER", resolver)
    with respx.mock(assert_all_called=False) as rx:
        rx.get("https://api.unsplash.com/photos/abc123").mock(return_value=httpx.Response(200, json=photo))
        dl = rx.get(url__startswith=download_location.split("?")[0]).mock(
            return_value=dl_response or httpx.Response(200, json={}))
        routes = {k: rx.get(k).mock(return_value=v) for k, v in (extra or {}).items()}
        rx.get(url__startswith="https://images.unsplash.com/photo-1").mock(
            return_value=httpx.Response(200, content=_jpeg(), headers={"content-type": "image/jpeg"}))
        r = api.post("/api/media/unsplash/import", {"id": "abc123"})
        # snapshot inside the block (the router resets on exit), so "not called" really means not called
        dl = type("Seen", (), {"called": dl.called, "calls": list(dl.calls)})
        routes = {k: type("Seen", (), {"called": v.called, "calls": list(v.calls)}) for k, v in routes.items()}
        assert rx.calls, "nothing went through the mock"
    return r, dl, routes


def test_download_ping_goes_through_netguard(api, monkeypatch):
    """The ping URL comes from Unsplash's answer: it is vetted like any outside URL (a private address is refused)."""
    seen = []

    def resolver(host, port):
        seen.append(host)
        return ["169.254.169.254"] if host == "api.unsplash.com" else ["93.184.215.14"]
    r, dl, _ = _import_with(api, "https://api.unsplash.com/photos/abc123/download", resolver, monkeypatch)
    assert r.status_code == 200 and r.json()["media"]["filename"] == "unsplash-abc123.jpg"   # the import still works
    assert "api.unsplash.com" in seen and not dl.called                                       # vetted, refused


def test_download_ping_only_to_api_unsplash_and_key_never_leaves(api):
    for loc in ("https://evil.example/photos/abc123/download", "http://api.unsplash.com/photos/abc123/download",
                "https://api.unsplash.com.evil.example/x", "https://api.unsplash.com:8443/photos/abc123/download"):
        r, dl, _ = _import_with(api, loc)
        assert r.status_code == 200 and not dl.called, loc


def test_download_ping_follows_no_redirect(api):
    r, dl, routes = _import_with(api, "https://api.unsplash.com/photos/abc123/download",
                                 extra={"https://evil.example/steal": httpx.Response(200)},
                                 dl_response=httpx.Response(302, headers={"location": "https://evil.example/steal"}))
    assert r.status_code == 200 and dl.called and not routes["https://evil.example/steal"].called
    assert dl.calls[0].request.headers["Authorization"] == "Client-ID unsplash-key-123456"


def test_netguard_drops_authorization_on_cross_host_redirect():
    from huhqueue import netguard
    with respx.mock:
        respx.get("https://a.example/start").mock(return_value=httpx.Response(302, headers={"location": "https://b.example/end"}))
        end = respx.get("https://b.example/end").mock(return_value=httpx.Response(200, text="ok"))
        out = netguard.fetch("https://a.example/start", headers={"Authorization": "Client-ID k", "X-Keep": "1"})
    assert out.status == 200 and "authorization" not in end.calls[0].request.headers
    assert end.calls[0].request.headers["x-keep"] == "1"
