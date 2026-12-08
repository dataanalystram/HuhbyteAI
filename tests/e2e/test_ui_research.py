"""End-to-end: the Research screen at 1280 px and 390 px (Monid mocked behind netguard): no key -> Settings › Integrations,
search Reddit / YouTube, untrusted text shown as text, transcript, save as idea, use in composer, the free-call badge.
Zero page errors and zero console errors."""
import json
import os

import httpx
import pytest

from .conftest import PASSWORD, T, api, close_composer, goto, toast

SHOTS = os.environ.get("HQ_SHOTS_DIR")
KEY = "dummy-" + "monid-e2e-0000"          # not a real key
EVIL = '<img src=x onerror="window.__pwned=1"> Claude Code tips'
REDDIT = [{"id": "r1", "url": "https://www.reddit.com/r/ClaudeAI/comments/r1/tips/", "author": {"handle": "ada"}, "title": EVIL,
           "subreddit": "ClaudeAI", "text": "How I use it every day", "likes": 1473, "comments": 47, "postedAt": "2026-12-08T01:11:00Z"},
          {"id": "r2", "url": "javascript:alert(1)", "author": {"handle": "eve"}, "title": "Second post", "likes": 12, "comments": 3,
           "postedAt": "2026-12-07T10:00:00Z"}]
YOUTUBE = [{"id": "jNQXAC9IVRw", "url": "https://www.youtube.com/watch?v=jNQXAC9IVRw", "title": "Me at the zoo",
            "channel": {"name": "jawed"}, "views": 380000000, "comments": 10, "postedAt": "2005-04-24T03:31:52Z"}]
TRANSCRIPT = {"videoId": "jNQXAC9IVRw", "language": "en", "text": "All right, so here we are in front of the elephants.",
              "segments": [{"startMs": 0, "durationMs": 2000, "text": "All right, so here we are"}]}
CALLS = []


def ok(output):
    return {"runId": "01M9AQNVSRKC9MW5W896K9V3AC", "status": "COMPLETED", "output": output, "providerResponse": {"httpStatus": 200},
            "price": {"type": "PER_CALL", "amount": {"value": 0, "currency": "USD"}}}


def handler(request):
    body = json.loads(request.content or b"{}")
    CALLS.append({"url": str(request.url), "body": body, "auth": request.headers.get("authorization")})
    ep = body.get("endpoint")
    out = {"/free/reddit/search": {"posts": REDDIT}, "/free/youtube/search": {"videos": YOUTUBE},
           "/free/tiktok/search": {"videos": []}, "/free/youtube/transcript": TRANSCRIPT}.get(ep)
    return httpx.Response(200, json=ok(out)) if out is not None else httpx.Response(404, json={"code": "NOT_FOUND"})


@pytest.fixture(scope="module", autouse=True)
def _monid_behind_netguard():
    from huhqueue import netguard
    saved = netguard.RESOLVER, netguard._client
    netguard.RESOLVER = lambda host, port: ["93.184.215.14"]
    netguard._client = lambda ip, timeout: httpx.Client(transport=httpx.MockTransport(handler), trust_env=False,
                                                        follow_redirects=False, timeout=timeout)
    yield
    netguard.RESOLVER, netguard._client = saved


def shot(page, name):
    if SHOTS:
        os.makedirs(SHOTS, exist_ok=True)
        page.screenshot(path=os.path.join(SHOTS, f"research-{name}.png"), full_page=True)


def no_sideways_scroll(page):
    over = page.evaluate("() => Math.max(document.documentElement.scrollWidth, document.querySelector('#main')?.scrollWidth || 0) - window.innerWidth")
    assert over <= 1, f"page scrolls sideways by {over}px"


def test_00_login(page, server):
    page.console_errors = []
    page.on("console", lambda m: m.type == "error" and page.console_errors.append(m.text))
    page.set_viewport_size({"width": 1280, "height": 860})
    page.goto(server["base"] + "/")
    T(page, "login-password").fill(PASSWORD)
    T(page, "login-password2").fill(PASSWORD)
    T(page, "login-submit").click()
    T(page, "page-home").wait_for()
    api(page, "POST", "/api/connect/fake/token", {"access_token": "tok-aaaa", "username": "huhbyte_demo"})


def test_01_no_key_points_to_settings_integrations(page, server):
    T(page, "nav-research").click()
    T(page, "page-research").wait_for()
    T(page, "research-no-key").wait_for()
    shot(page, "1280-no-key")
    T(page, "research-keys-link").click()
    T(page, "settings-integrations").wait_for()
    T(page, "appkeys-monid_api_key").fill(KEY)
    T(page, "appkeys-monid-save").click()
    toast(page, "Monid key saved")
    keys = api(page, "GET", "/api/app-keys")
    assert keys["monid"]["configured"] and KEY not in json.dumps(keys)
    assert not CALLS                                     # saving a key calls nothing


def test_02_search_reddit_shows_untrusted_text_as_text(page, server):
    goto(page, server, "/research")
    T(page, "research-quota").wait_for()
    assert T(page, "research-quota-hour").inner_text() == "50"
    assert not CALLS                                     # opening the page spends no call
    T(page, "research-q").fill("claude code")
    T(page, "research-search").click()
    T(page, "research-results").wait_for()
    assert T(page, "research-result").count() == 2
    first = T(page, "research-result").first
    assert EVIL in first.inner_text()                    # the markup is shown as text...
    assert first.locator("img").count() == 0 and not page.evaluate("() => window.__pwned")   # ...and never parsed
    assert "1,473 upvotes" in T(page, "research-result-metric").first.inner_text()
    links = T(page, "research-result-link")
    assert links.count() == 1 and links.first.get_attribute("href").startswith("https://www.reddit.com/")   # javascript: dropped
    assert "noopener" in links.first.get_attribute("rel")
    assert T(page, "research-quota-hour").inner_text() == "49"
    assert CALLS[-1]["url"] == "https://api.monid.ai/v1/run" and CALLS[-1]["body"]["maxCost"] == 0
    assert CALLS[-1]["auth"] == f"Bearer {KEY}"
    shot(page, "1280-reddit")


def test_03_switching_tabs_spends_nothing_then_youtube_transcript_to_composer(page, server):
    n = len(CALLS)
    T(page, "research-net-youtube").click()
    page.wait_for_function("() => location.hash.includes('net=youtube')")
    assert T(page, "research-results").count() == 0 and len(CALLS) == n
    T(page, "research-q").fill("me at the zoo")
    T(page, "research-search").click()
    T(page, "research-result").first.wait_for()
    assert "jawed" in T(page, "research-result-creator").first.inner_text()
    T(page, "research-transcript").first.click()
    T(page, "research-transcript-text").wait_for()
    assert "elephants" in T(page, "research-transcript-text").inner_text()
    shot(page, "1280-transcript")
    T(page, "research-transcript-compose").click()
    T(page, "composer").wait_for()
    cap = T(page, "composer-caption").input_value()
    assert cap.startswith("Me at the zoo") and "elephants" in cap and "https://www.youtube.com/watch?v=jNQXAC9IVRw" in cap
    close_composer(page)
    page.go_back()   # Back returns to Reddit without searching again
    assert len(CALLS) == n + 2


def test_04_save_as_idea(page, server):
    goto(page, server, "/research?net=reddit")
    T(page, "research-q").fill("claude code")
    T(page, "research-search").click()
    T(page, "research-save-idea").first.click()
    toast(page, "Saved to Ideas")
    ideas = api(page, "GET", "/api/ideas")["ideas"]
    i = next(x for x in ideas if "research" in x["tags"])
    assert i["title"].startswith("<img") and "https://www.reddit.com/r/ClaudeAI/comments/r1/tips/" in i["body"]
    goto(page, server, "/ideas")
    T(page, "idea-card").first.wait_for()
    assert page.locator("[data-testid=idea-card] img").count() == 0


def test_05_phone_390(page, server):
    page.set_viewport_size({"width": 390, "height": 844})
    goto(page, server, "/research?net=reddit")
    T(page, "page-research").wait_for()
    T(page, "research-quota").wait_for()
    no_sideways_scroll(page)
    T(page, "research-q").fill("claude code")
    T(page, "research-search").click()
    T(page, "research-result").first.wait_for()
    no_sideways_scroll(page)
    box = T(page, "research-search").bounding_box()
    assert box and box["x"] + box["width"] <= 390
    shot(page, "390-reddit")
    T(page, "research-net-tiktok").click()
    T(page, "research-q").fill("nothing here")
    T(page, "research-search").click()
    T(page, "research-empty").wait_for()                 # empty results: nothing counted
    no_sideways_scroll(page)
    shot(page, "390-empty")
    page.set_viewport_size({"width": 1280, "height": 860})


def test_06_palette_has_research(page, server):
    goto(page, server, "/home")
    T(page, "open-command-palette").click()
    page.keyboard.type("Go to Research")
    page.get_by_text("Go to Research").first.wait_for()
    page.keyboard.press("Escape")


def test_99_no_javascript_or_console_errors(page):
    assert not page.errors, page.errors
    assert not page.console_errors, page.console_errors
