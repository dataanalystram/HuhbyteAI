"""Composer v2 in a real browser at 1280 px and 390 px: counters + pre-flight fixes in the shared view, emoji picker,
hashtag manager, link card, alt text, autosave + recovery, discard confirm, shortcuts overlay, several times, repeat,
mobile Edit/Preview tabs. Zero page errors and zero console errors."""
import json
import os

from .conftest import PASSWORD, T, api, ask_ok, close_composer, goto, make_image, toast

SHOTS = os.environ.get("HQ_SHOTS_DIR")


def shot(page, name):
    if SHOTS:
        os.makedirs(SHOTS, exist_ok=True)
        page.screenshot(path=os.path.join(SHOTS, f"composer-v2-{name}.png"), full_page=False)


def open_new(page, server, extra=""):
    goto(page, server, f"/home?compose=new&channels={server['ch']['id']}{extra}")
    T(page, "composer").wait_for()


def wait_ready(page):
    page.wait_for_function("!!document.querySelector('[data-testid=composer-preflight-chip]')")


def test_00_login_and_seed(page, server):
    page.console_errors = []
    page.on("console", lambda m: m.type == "error" and page.console_errors.append(m.text))
    page.set_viewport_size({"width": 1280, "height": 800})
    goto(page, server, "/home")
    T(page, "login-password").fill(PASSWORD)
    T(page, "login-password2").fill(PASSWORD)
    T(page, "login-submit").click()
    T(page, "page-home").wait_for()
    server["ch"] = api(page, "POST", "/api/connect/fake/token", {"access_token": "tok-v2", "username": "huhbyte_v2"})
    server["ch2"] = api(page, "POST", "/api/connect/fake/token", {"access_token": "tok-v2b", "username": "second_v2"})
    page.reload()
    T(page, "page-home").wait_for()


def test_01_counters_and_one_click_trim(page, server):
    open_new(page, server)
    T(page, "composer-caption").fill("word " * 130)            # 650 > the demo network's 500
    counter = T(page, "composer-counter-fake")
    page.wait_for_function("document.querySelector('[data-testid=composer-counter-fake]').dataset.over === 'true'")
    assert "650/500" in counter.inner_text()
    T(page, "composer-preflight").wait_for()
    assert T(page, "composer-submit").is_disabled()
    shot(page, "1280-issue")
    T(page, "composer-fix").filter(has_text="Trim").first.click()
    page.wait_for_function("!document.querySelector('[data-testid=composer-counter-fake]').dataset.over")
    assert len(T(page, "composer-caption").input_value()) <= 500
    page.wait_for_function("!document.querySelector('[data-testid=composer-submit]').disabled")


def test_02_hashtag_warning_fix_and_emoji(page, server):
    T(page, "composer-caption").fill("Launch day " + " ".join(f"#tag{i}" for i in range(8)))
    T(page, "composer-fix").filter(has_text="Keep the first 5").first.click()
    page.wait_for_function("document.querySelector('[data-testid=composer-caption]').value.split('#').length === 6")
    T(page, "composer-caption").focus()
    page.keyboard.press("End")
    page.keyboard.press("Control+Shift+E")
    T(page, "emoji-picker").wait_for()
    T(page, "emoji-search").fill("rocket")
    page.keyboard.press("Enter")
    T(page, "emoji-picker").wait_for(state="hidden")
    assert "🚀" in T(page, "composer-caption").input_value()


def test_03_save_hashtags_as_a_group(page, server):
    T(page, "composer-hashtags").click()
    T(page, "hashtag-save-name").fill("Launch set")
    T(page, "hashtag-save-group").click()
    toast(page, "Saved")
    groups = api(page, "GET", "/api/library/hashtag_groups")
    items = groups["items"] if isinstance(groups, dict) else groups
    assert any(g["name"] == "Launch set" and "#tag0" in g["text"] for g in items)


def test_04_link_card_is_editable_preview(page, server):
    page.route("**/api/compose/unfurl", lambda route: route.fulfill(status=200, content_type="application/json", body=json.dumps(
        {"url": "https://example.com/news", "title": "Example headline", "description": "What happened", "image": "",
         "site_name": "Example", "domain": "example.com", "ok": True})))
    T(page, "composer-caption").fill("Read this https://example.com/news")
    T(page, "composer-link-card").wait_for()
    T(page, "composer-link-title").filter(has_text="Example headline").wait_for()
    T(page, "preview-link-card").first.wait_for()
    page.unroute("**/api/compose/unfurl")


def test_05_alt_text_for_any_image(page, server, tmp_path):
    img = make_image(tmp_path / "alt.png", size=(600, 600))
    T(page, "composer-file-input").set_input_files(str(img))
    T(page, "composer-alt-text").wait_for()
    assert "0 of 1" in T(page, "composer-alt-count").inner_text()
    T(page, "composer-alt-input").fill("A lavender square")
    T(page, "composer-caption").click()
    page.wait_for_function("document.querySelector('[data-testid=composer-alt-count]').innerText.startsWith('1 of 1')")


def test_06_shortcuts_overlay(page, server):
    page.locator("[data-testid=composer] h2").click()
    page.keyboard.press("?")
    T(page, "composer-shortcuts").wait_for()
    shot(page, "1280-shortcuts")
    page.keyboard.press("Escape")
    T(page, "composer-shortcuts").wait_for(state="hidden")
    assert T(page, "composer").is_visible()


def test_07_discard_asks_first_and_clears(page, server):
    T(page, "composer-discard").click()
    ask_ok(page)
    T(page, "composer").wait_for(state="hidden")
    open_new(page, server)
    assert T(page, "composer-recover").count() == 0
    T(page, "composer-close").click()
    T(page, "composer").wait_for(state="hidden")      # nothing typed: closes without asking


def test_08_autosave_and_recovery(page, server):
    open_new(page, server)
    T(page, "composer-caption").fill("Draft I do not want to lose")
    page.wait_for_function("document.querySelector('[data-testid=composer-autosave]').innerText.includes('Saved on this device')")
    goto(page, server, "/queue")                    # leave without closing (tab closed, navigation, crash)
    open_new(page, server)
    T(page, "composer-recover").wait_for()
    T(page, "composer-recover-restore").click()
    assert T(page, "composer-caption").input_value() == "Draft I do not want to lose"
    T(page, "composer-close").click()
    ask_ok(page)
    T(page, "composer").wait_for(state="hidden")


def test_09_schedule_at_several_times(page, server):
    open_new(page, server)
    T(page, "composer-caption").fill("Same text, three times")
    T(page, "when-custom").click()
    T(page, "composer-datetime").fill("2031-05-01T09:00")
    T(page, "composer-add-time").click()
    T(page, "composer-extra-time").first.fill("2031-05-02T09:00")
    T(page, "composer-add-time").click()
    T(page, "composer-extra-time").nth(1).fill("2031-05-03T09:00")
    page.wait_for_function("document.querySelector('[data-testid=composer-submit]').innerText.includes('Schedule 3 times')")
    T(page, "composer-submit").click()
    toast(page, "Scheduled at 3 of 3 times")
    posts = api(page, "GET", f"/api/posts?channel_id={server['ch']['id']}&status=scheduled")
    assert len([p for p in posts if p["caption"] == "Same text, three times"]) == 3


def test_10_repeat_creates_a_recurring_post(page, server):
    open_new(page, server)
    T(page, "composer-caption").fill("Weekly tip")
    T(page, "composer-repeat").click()
    T(page, "composer-repeat-options").wait_for()
    page.wait_for_function("document.querySelector('[data-testid=composer-submit]').innerText.includes('Start repeating')")
    T(page, "composer-submit").click()
    toast(page, "Repeating post set up")
    autos = api(page, "GET", "/api/automations?kind=recurring")
    assert any(a["config"]["caption"] == "Weekly tip" for a in autos)


def test_11_mobile_390_edit_and_preview_tabs(page, server):
    page.set_viewport_size({"width": 390, "height": 844})
    open_new(page, server)
    T(page, "composer-caption").fill("On my phone")
    wait_ready(page)
    over = page.evaluate("() => { const d = document.querySelector('[data-testid=composer]'); return d.scrollWidth - d.clientWidth }")
    assert over <= 1, f"composer scrolls sideways by {over}px at 390"
    assert T(page, "composer-submit").is_visible() and T(page, "composer-save-draft").is_visible()
    shot(page, "390-edit")
    T(page, "composer-tab-preview").click()
    T(page, "preview-fake").first.wait_for()
    assert not T(page, "composer-caption").is_visible()
    shot(page, "390-preview")
    T(page, "composer-tab-edit").click()
    T(page, "composer-caption").wait_for()
    T(page, "composer-save-draft").click()
    toast(page, "Saved to drafts")
    page.set_viewport_size({"width": 1280, "height": 800})


def test_12_focus_stays_in_the_composer(page, server):
    open_new(page, server)
    prev = ""
    for i in range(80):
        page.keyboard.press("Tab")
        inside = page.evaluate("() => !!document.activeElement.closest('[data-testid=composer]') || !!document.activeElement.closest('[role=dialog]')")
        assert inside, (i, prev)
        prev = page.evaluate("() => document.activeElement.outerHTML.slice(0, 160)")
    T(page, "composer-close").click()
    T(page, "composer").wait_for(state="hidden")


def _youtube(server, username, status="active"):
    from datetime import datetime, timedelta

    from huhqueue.connectors import TokenBundle
    from huhqueue.models import Channel
    core = server["core"]
    with core.db.session() as s:
        ch = Channel(provider="youtube", external_id=f"yt-{username}", username=username, display_name=username, status=status)
        core.store_tokens(ch, TokenBundle(access_token="t", expires_at=datetime.utcnow() + timedelta(days=30)))
        s.add(ch)
        s.flush()
        return ch.id


def test_13_youtube_playlists_load_when_the_picker_opens(page, server, monkeypatch):
    """Ticking a YouTube channel fetched its playlists at once (YouTube quota on every open); a channel whose login had
    expired answered 502/409 in the console each time the composer opened (seen on the docs screenshots)."""
    conn = server["core"].connectors.get("youtube")
    calls = []
    monkeypatch.setattr(conn, "list_playlists", lambda auth: calls.append(1) or [{"id": "PL1", "title": "AI Shorts"}], raising=False)
    ok, stale = _youtube(server, "yt_ok"), _youtube(server, "yt_stale", status="needs_reconnect")
    seen = []
    page.on("request", lambda r: "/playlists" in r.url and seen.append(r.url))
    page.reload()
    T(page, "page-home").wait_for()
    goto(page, server, f"/home?compose=new&channels={ok}")
    T(page, "composer").wait_for()
    pick = T(page, "opt-youtube-yt_playlist_id")
    pick.wait_for()
    page.wait_for_timeout(400)
    assert seen == [] and calls == []
    pick.focus()
    page.wait_for_function("[...document.querySelectorAll('[data-testid=opt-youtube-yt_playlist_id] option')].some(o => o.textContent === 'AI Shorts')")
    assert len(seen) == 1
    close_composer(page)
    goto(page, server, f"/home?compose=new&channels={stale}")
    T(page, "composer").wait_for()
    T(page, "opt-youtube-yt_playlist_id").focus()
    page.wait_for_function("[...document.querySelectorAll('[data-testid=opt-youtube-yt_playlist_id] option')].some(o => o.textContent.startsWith('Reconnect YouTube'))")
    assert len(seen) == 1           # no request for a channel that needs reconnecting
    close_composer(page)


def test_99_no_javascript_or_console_errors(page):
    assert not page.errors, page.errors
    assert not page.console_errors, page.console_errors
