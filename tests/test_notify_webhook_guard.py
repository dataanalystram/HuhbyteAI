"""The notification webhook (Settings › Notifications › webhook URL, ntfy / Slack style) goes through netguard.

On main it posted with the shared client (redirects followed) to whatever the URL resolved to at send time, so a name
that resolved to the cloud metadata service, or a redirect there, was contacted from the server. Now it is vetted and
sent to the vetted address (netguard.post: pinned, no proxy, no redirects)."""
import httpx
import pytest
import respx

from huhqueue import netguard
from huhqueue.services import events


def _mock():
    m = respx.mock(assert_all_called=False)
    m.post("https://hooks.example/push").mock(return_value=httpx.Response(302, headers={"location": "http://169.254.169.254/latest/meta-data/"}))
    m.route(host="169.254.169.254").mock(return_value=httpx.Response(200))
    m.route().mock(return_value=httpx.Response(200))
    return m


def _seen(m):
    return [str(c.request.url) for c in m.calls]   # call inside the `with` block: respx resets calls on exit


def test_metadata_by_dns_is_never_contacted(core, monkeypatch):
    monkeypatch.setattr(netguard, "RESOLVER", lambda h, p: ["169.254.169.254"] if h == "push.evil.example" else ["93.184.215.14"])
    core.update_prefs({"notify_webhook_url": "https://push.evil.example/x"})
    with _mock() as m:
        events.webhook(core, {"level": "info", "kind": "log", "message": "hi"})
        seen = _seen(m)
    assert seen == []


def test_redirects_are_not_followed(core):
    core.update_prefs({"notify_webhook_url": "https://hooks.example/push"})
    with _mock() as m:
        events.webhook(core, {"level": "info", "kind": "log", "message": "hi"})
        seen, assm = _seen(m), m.calls[0].request
    assert seen == ["https://hooks.example/push"]
    assert assm.headers["content-type"] == "application/json" and b'"text":"hi"' in assm.content.replace(b" ", b"")


def test_lan_ntfy_still_works(core):
    core.update_prefs({"notify_webhook_url": "http://192.168.1.20:8080/ntfy-topic"})
    with _mock() as m:
        events.webhook(core, {"level": "warning", "kind": "log", "message": "hi"})
        seen, req = _seen(m), m.calls[0].request
    assert seen == ["http://192.168.1.20:8080/ntfy-topic"]
    assert req.headers["content-type"] == "application/json" and b'"level": "warning"' in req.content


def test_sends_to_the_vetted_address(core, monkeypatch):
    """No DNS rebinding between the check and the send: the connection goes to the address that was vetted."""
    answers = iter([["93.184.215.14"], ["169.254.169.254"]])
    monkeypatch.setattr(netguard, "RESOLVER", lambda h, p: next(answers))
    seen = []
    real = netguard._client
    monkeypatch.setattr(netguard, "_client", lambda ip, timeout: (seen.append(ip), real(ip, timeout))[1])
    core.update_prefs({"notify_webhook_url": "https://hooks2.example/push"})
    with _mock():
        events.webhook(core, {"level": "info", "kind": "log", "message": "hi"})
    assert seen == ["93.184.215.14"]   # resolved once, pinned; the second (metadata) answer is never asked for


def test_proxy_env_is_ignored(core, monkeypatch):
    monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:9")   # would fail the send if the client used it
    core.update_prefs({"notify_webhook_url": "https://hooks3.example/push"})
    with _mock() as m:
        events.webhook(core, {"level": "info", "kind": "log", "message": "hi"})
        seen = _seen(m)
    assert seen == ["https://hooks3.example/push"]


# --- allow_private: owner-set webhooks may reach loopback / LAN, never cloud metadata --------------------------------
METADATA_URLS = ["http://169.254.169.254/latest/meta-data/", "http://[fd00:ec2::254]/", "http://100.100.100.200/",
                 "http://192.0.0.192/", "http://169.254.170.2/v2/credentials", "http://0.0.0.0:8080/"]


def _spy_client(monkeypatch):
    seen, real = [], netguard._client
    monkeypatch.setattr(netguard, "_client", lambda ip, timeout: (seen.append(ip), real(ip, timeout))[1])
    return seen


@pytest.mark.parametrize("url", ["http://127.0.0.1:8080/h", "http://10.0.0.5/h", "http://localhost:8080/h"])
def test_post_refuses_private_without_allow_private(url, monkeypatch):
    seen = _spy_client(monkeypatch)
    with _mock() as m:
        with pytest.raises(netguard.FetchError):
            netguard.post(url, content=b"{}")
        assert _seen(m) == []
    assert seen == []


def test_post_reaches_loopback_with_allow_private_pinned_no_redirects(monkeypatch):
    seen = _spy_client(monkeypatch)
    with respx.mock(assert_all_called=False) as m:
        m.post("http://127.0.0.1:8765/api/health").mock(return_value=httpx.Response(302, headers={"location": "http://169.254.169.254/"}))
        m.route().mock(return_value=httpx.Response(200))
        r = netguard.post("http://127.0.0.1:8765/api/health", content=b"{}", allow_private=True)
        calls = _seen(m)
    assert r.status == 302 and calls == ["http://127.0.0.1:8765/api/health"]   # the redirect is not followed
    assert seen == ["127.0.0.1"]                                                # pinned to the vetted address


def test_post_reaches_lan_with_owner_env_opt_in(monkeypatch):
    monkeypatch.setenv("HUHQ_ALLOW_PRIVATE_FETCH", "1")
    seen = _spy_client(monkeypatch)
    with respx.mock(assert_all_called=False) as m:
        m.route().mock(return_value=httpx.Response(200))
        assert netguard.post("http://192.168.1.20:8080/n8n", content=b"{}").status == 200
        assert _seen(m) == ["http://192.168.1.20:8080/n8n"]
    assert seen == ["192.168.1.20"]


@pytest.mark.parametrize("env", ["", "1"])
@pytest.mark.parametrize("url", METADATA_URLS)
def test_metadata_is_never_contacted_even_with_allow_private(url, env, monkeypatch):
    if env:
        monkeypatch.setenv("HUHQ_ALLOW_PRIVATE_FETCH", env)
    seen = _spy_client(monkeypatch)
    with _mock() as m:
        with pytest.raises(netguard.FetchError):
            netguard.post(url, content=b"{}", allow_private=True)
        assert _seen(m) == []
    assert seen == []


@pytest.mark.parametrize("ip", sorted(netguard.METADATA))
def test_metadata_by_dns_is_never_contacted_even_with_allow_private(ip, monkeypatch):
    monkeypatch.setenv("HUHQ_ALLOW_PRIVATE_FETCH", "1")
    monkeypatch.setattr(netguard, "RESOLVER", lambda h, p: ["10.0.0.7", ip])   # every answer must pass, not just the first
    seen = _spy_client(monkeypatch)
    with _mock() as m:
        with pytest.raises(netguard.FetchError):
            netguard.post("http://hook.lan.example:8080/x", content=b"{}", allow_private=True)
        assert _seen(m) == []
    assert seen == []


def test_notification_webhook_reaches_loopback_but_never_metadata(core, monkeypatch):
    monkeypatch.setenv("HUHQ_ALLOW_PRIVATE_FETCH", "1")
    core.update_prefs({"notify_webhook_url": "http://127.0.0.1:8765/api/health"})
    with _mock() as m:
        events.webhook(core, {"level": "info", "kind": "test", "message": "hi"})
        assert _seen(m) == ["http://127.0.0.1:8765/api/health"]
    for url in METADATA_URLS:
        core.update_prefs({"notify_webhook_url": url})
        with _mock() as m:
            events.webhook(core, {"level": "info", "kind": "test", "message": "hi"})
            assert _seen(m) == [], url
