"""netguard: user-supplied URLs never reach private, loopback, link-local or metadata addresses."""
import httpx
import httpcore
import pytest
import respx

from huhqueue import netguard
from huhqueue.netguard import FetchError


@pytest.mark.parametrize("ip", ["127.0.0.1", "10.0.0.5", "192.168.1.1", "172.16.0.1", "169.254.169.254", "100.64.0.1",
                                "100.100.100.200", "192.0.0.192", "0.0.0.0", "::1", "fd00:ec2::254", "fe80::1",
                                "::ffff:127.0.0.1", "224.0.0.1", "198.18.0.1"])
def test_private_and_metadata_addresses_are_not_public(ip):
    assert not netguard.is_public(ip)


def test_public_address_is_public():
    assert netguard.is_public("93.184.215.14") and netguard.is_public("2606:4700::6810:84e5")


@pytest.mark.parametrize("url", ["ftp://ex.com/a", "file:///etc/passwd", "https://user:pw@ex.com/", "https://ex.com:8443/",
                                 "http://ex.com:22/", "https://ex.com:abc/", "", "javascript:alert(1)", "https:///nohost"])
def test_bad_urls_are_refused(url):
    with pytest.raises(FetchError):
        netguard.vet(url)


def test_standard_ports_are_fine():
    assert netguard.vet("https://ex.com:443/a")[1] == 443 and netguard.vet("http://ex.com/a")[1] == 80


def test_literal_private_ip_and_localhost_refused():
    for u in ("http://127.0.0.1/", "http://[::1]/", "http://169.254.169.254/latest/meta-data/", "http://localhost/",
              "http://printer.local/"):
        with pytest.raises(FetchError):
            netguard.fetch(u)


def test_every_dns_answer_must_be_public(monkeypatch):
    monkeypatch.setattr(netguard, "RESOLVER", lambda h, p: ["93.184.215.14", "10.0.0.7"])
    with pytest.raises(FetchError, match="private"):
        netguard.fetch("https://rebind.example/")


def test_dns_failure_is_a_clean_error(monkeypatch):
    def boom(h, p):
        raise OSError("nope")
    monkeypatch.setattr(netguard, "RESOLVER", boom)
    with pytest.raises(FetchError, match="could not be found"):
        netguard.fetch("https://nowhere.example/")


@respx.mock
def test_redirect_to_internal_address_is_refused(monkeypatch):
    monkeypatch.setattr(netguard, "RESOLVER", lambda h, p: ["10.1.1.1"] if h == "internal.example" else ["93.184.215.14"])
    respx.get("https://ex.com/r").respond(302, headers={"location": "http://internal.example/admin"})
    with pytest.raises(FetchError, match="private"):
        netguard.fetch("https://ex.com/r")


@respx.mock
def test_redirect_to_metadata_literal_is_refused():
    respx.get("https://ex.com/r").respond(301, headers={"location": "http://169.254.169.254/latest/"})
    with pytest.raises(FetchError):
        netguard.fetch("https://ex.com/r")


@respx.mock
def test_redirect_to_odd_port_fails_closed():
    respx.get("https://ex.com/r").respond(302, headers={"location": "https://ex.com:8080/x"})
    with pytest.raises(FetchError, match="ports"):
        netguard.fetch("https://ex.com/r")


@respx.mock
def test_redirect_loop_is_capped():
    respx.get("https://ex.com/loop").respond(302, headers={"location": "/loop"})
    with pytest.raises(FetchError, match="redirects"):
        netguard.fetch("https://ex.com/loop")


@respx.mock
def test_public_redirect_is_followed_and_body_capped():
    respx.get("https://ex.com/a").respond(302, headers={"location": "/b"})
    respx.get("https://ex.com/b").respond(200, content=b"x" * 5000, headers={"content-type": "text/html; charset=utf-8"})
    r = netguard.fetch("https://ex.com/a", max_bytes=1000)
    assert r.url == "https://ex.com/b" and len(r.body) == 1000 and r.truncated and r.content_type == "text/html"


@respx.mock
def test_over_cap_download_raises_when_not_truncating(tmp_path):
    respx.get("https://ex.com/big.bin").respond(200, content=b"x" * 5000)
    with open(tmp_path / "f", "wb") as fh, pytest.raises(FetchError, match="larger"):
        netguard.stream_to("https://ex.com/big.bin", fh, max_bytes=1000)


@respx.mock
def test_transport_errors_become_fetch_errors():
    respx.get("https://ex.com/x").mock(side_effect=httpcore.ConnectError("refused"))
    with pytest.raises(FetchError, match="reach"):
        netguard.fetch("https://ex.com/x")


def test_pinned_backend_connects_to_vetted_ip_not_the_url_host():
    seen = {}

    class Inner(httpcore.NetworkBackend):
        def connect_tcp(self, host, port, timeout=None, local_address=None, socket_options=None):
            seen["host"], seen["port"] = host, port
            raise httpcore.ConnectError("stop")
    b = netguard._PinnedBackend("93.184.215.14", Inner())
    with pytest.raises(httpcore.ConnectError):
        b.connect_tcp("rebind.example", 443)
    assert seen == {"host": "93.184.215.14", "port": 443}


def test_client_ignores_proxy_env(monkeypatch):
    monkeypatch.setenv("HTTPS_PROXY", "http://10.0.0.1:3128")
    c = netguard._client("93.184.215.14", 5)
    assert c._trust_env is False
    c.close()


# ---- merged from hba/docs-mcp-audit (media downloads, RSS feeds, webhooks), adapted to the pinned guard
@pytest.fixture
def dns(monkeypatch):
    table = {}
    monkeypatch.setattr(netguard, "RESOLVER", lambda host, port: table.get(host, ["93.184.215.14"]))
    return table


@pytest.mark.parametrize("url", ["http://169.254.169.254/latest/meta-data/", "http://[fd00:ec2::254]/", "http://100.100.100.200/",
                                 "http://192.0.0.192/", "http://[::ffff:169.254.169.254]/", "http://127.0.0.1:8787/api/settings",
                                 "http://10.0.0.5/", "http://[::1]/", "http://100.64.1.1/", "http://0.0.0.0/"])
def test_vet_blocks_metadata_and_private(url):
    with pytest.raises(netguard.FetchError):
        netguard.vet(url)


def test_vet_rules(dns):
    assert netguard.vet("https://cdn.example/a.png")
    assert netguard.vet("http://10.0.0.5/hook", allow_private=True)            # LAN n8n is fine for webhooks
    with pytest.raises(netguard.FetchError):
        netguard.vet("http://169.254.169.254/", allow_private=True)            # metadata never is
    dns["evil.example"] = ["169.254.169.254"]
    with pytest.raises(netguard.FetchError, match="metadata"):
        netguard.vet("https://evil.example/x.png", allow_private=True)         # a name that resolves there
    for bad in ("ftp://x.example/a", "https://x.example:99999/", "https://user:pw@x.example/", "javascript:alert(1)", ""):
        with pytest.raises(netguard.FetchError):
            netguard.vet(bad)


def test_media_from_url_refuses_internal_targets(api, dns):
    for url in ("http://169.254.169.254/latest/meta-data/iam", "http://127.0.0.1:8787/api/settings"):
        r = api.post("/api/media/from-url", {"url": url})
        assert r.status_code == 400, r.text
    dns["sneaky.example"] = ["127.0.0.1"]
    assert api.post("/api/media/from-url", {"url": "https://sneaky.example/a.png"}).status_code == 400


def test_media_from_url_rechecks_every_redirect(api, dns):
    dns["meta.example"] = ["169.254.169.254"]
    with respx.mock:
        respx.get("https://cdn.example/a.png").mock(return_value=httpx.Response(302, headers={"location": "https://meta.example/x"}))
        hit = respx.get("https://meta.example/x").mock(return_value=httpx.Response(200, content=b"secret"))
        r = api.post("/api/media/from-url", {"url": "https://cdn.example/a.png"})
    assert r.status_code == 400 and not hit.called


def test_media_from_url_follows_a_safe_redirect(api, image_file):
    png = image_file.read_bytes()
    with respx.mock:
        respx.get("https://cdn.example/a").mock(return_value=httpx.Response(302, headers={"location": "/b.png"}))
        respx.get("https://cdn.example/b.png").mock(return_value=httpx.Response(200, content=png, headers={"content-type": "image/png"}))
        r = api.post("/api/media/from-url", {"url": "https://cdn.example/a"})
    assert r.status_code == 200, r.text


def test_media_from_url_bad_type_is_400(api):
    assert api.post("/api/media/from-url", {"url": 9}).status_code == 400


def test_private_fetch_can_be_allowed_by_the_owner(monkeypatch):
    monkeypatch.setenv("HUHQ_ALLOW_PRIVATE_FETCH", "1")
    with respx.mock:
        respx.get("http://10.0.0.5/feed").mock(return_value=httpx.Response(200, text="ok"))
        r = netguard.fetch("http://10.0.0.5/feed")
    assert r.body == b"ok"
    with pytest.raises(netguard.FetchError):   # ...but never metadata
        netguard.fetch("http://169.254.169.254/")


def test_feed_body_is_capped(core):
    from huhqueue.services import growth
    with respx.mock:
        respx.get("https://big.example/rss").mock(return_value=httpx.Response(200, content=b"x" * 6_000_001))
        with pytest.raises(growth.GrowthError, match="larger"):
            growth.fetch_feed(core, "https://big.example/rss")


def test_feed_refuses_metadata(core):
    from huhqueue.services import growth
    with pytest.raises(growth.GrowthError):
        growth.fetch_feed(core, "http://169.254.169.254/latest/meta-data/")


def test_webhook_url_resolving_to_metadata_is_refused(api, dns):
    dns["hooks.evil.example"] = ["169.254.169.254"]
    r = api.post("/api/webhooks", {"url": "https://hooks.evil.example/x", "events": ["post.sent"]})
    assert r.status_code == 400, r.text
    ok = api.post("/api/webhooks", {"url": "http://192.168.1.20:5678/webhook/abc", "events": ["post.sent"]})
    assert ok.status_code in (200, 201), ok.text   # a local n8n stays allowed
