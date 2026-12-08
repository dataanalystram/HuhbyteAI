"""Browser tests: Library bulk actions, the notification centre, tabs (keyboard, URL + Back, 390 px), cross-tab sync.

Run:  CHROMIUM_PATH=/usr/lib/chromium/chromium pytest tests/e2e/test_ui_library_notify_tabs.py
Set HQ_SHOTS_DIR to also save screenshots (1280 and 390 px).
"""
import os
from datetime import datetime, timedelta

from huhqueue.services.events import record

from .conftest import PASSWORD, T, api, ask_ok, goto, make_image, toast

SHOTS = os.environ.get("HQ_SHOTS_DIR")


def shot(page, name):
    if SHOTS:
        os.makedirs(SHOTS, exist_ok=True)
        page.screenshot(path=os.path.join(SHOTS, f"{name}.png"), full_page=False)


def count(page, sel):
    return page.evaluate(f"document.querySelectorAll('{sel}').length")


def test_00_login_seed_and_console(page, server):
    page.console_errors = []
    page.on("console", lambda m: m.type == "error" and page.console_errors.append(m.text))
    goto(page, server, "/home")
    T(page, "login-password").fill(PASSWORD)
    T(page, "login-password2").fill(PASSWORD)
    T(page, "login-submit").click()
    T(page, "page-home").wait_for()
    server["ch"] = api(page, "POST", "/api/connect/fake/token", {"access_token": "tok-lnt", "username": "huhbyte_demo"})


def test_01_library_select_range_all_and_bulk_tag_move(page, server):
    d = server["dir"]
    paths = [str(make_image(d / f"lib{i}.png", color=(20 * i, 120, 200))) for i in range(4)]
    goto(page, server, "/library")
    T(page, "page-library").wait_for()
    T(page, "library-file-input").set_input_files(paths)
    page.wait_for_function("document.querySelectorAll('[data-testid=library-item]').length === 4")
    boxes = T(page, "library-item-select")
    boxes.nth(0).click()
    T(page, "library-bulk-bar").wait_for()
    boxes.nth(2).click(modifiers=["Shift"])          # range 0..2
    assert T(page, "library-bulk-count").inner_text() == "3 selected"
    T(page, "library-select-all").check()
    assert T(page, "library-bulk-count").inner_text() == "4 selected"
    T(page, "library-select-none").click()
    T(page, "library-bulk-bar").wait_for(state="hidden")
    # select two, tag them, move them
    boxes.nth(0).click(); boxes.nth(1).click()
    T(page, "library-bulk-tag").click()
    ask_ok(page, "launch, q4")
    toast(page, "Tagged 2 file")
    page.get_by_test_id("library-tag-chip").filter(has_text="#launch · 2").wait_for()
    boxes.nth(0).click(); boxes.nth(1).click()
    T(page, "library-bulk-move").click()
    ask_ok(page, "launches/2026")
    toast(page, "Moved 2 file")
    T(page, "library-folder").filter(has_text="2026").first.wait_for()
    shot(page, "library-1280")


def test_02_library_delete_warns_and_undo(page, server):
    items = api(page, "GET", "/api/media")
    used = items[0]["id"]
    r = api(page, "POST", "/api/posts", {"caption": "uses a file", "channel_ids": [server["ch"]["id"]], "media_ids": [used],
                                        "when": "custom", "scheduled_at": (datetime.utcnow() + timedelta(hours=5)).strftime("%Y-%m-%dT%H:%M") + "+00:00"})
    assert r["targets"][0]["status"] == "scheduled"
    goto(page, server, "/library")
    page.reload()
    page.wait_for_function("document.querySelectorAll('[data-testid=library-item]').length === 4")
    T(page, "library-select-all").check()
    T(page, "library-bulk-delete").click()
    dlg = T(page, "library-delete-dialog")
    dlg.wait_for()
    assert "Delete 4 files?" in dlg.inner_text()
    T(page, "library-delete-warning").wait_for()
    assert "1 scheduled" in T(page, "library-delete-warning").inner_text()
    shot(page, "library-delete-dialog")
    T(page, "library-delete-confirm").click()
    toast(page, r"Deleted 3 file\(s\) · 1 kept")
    page.wait_for_function("document.querySelectorAll('[data-testid=library-item]').length === 1")
    page.get_by_test_id("toast-action").first.click()      # Undo
    toast(page, r"Restored 3 file")
    page.wait_for_function("document.querySelectorAll('[data-testid=library-item]').length === 4")


def _notify(server, msg, kind="failed", **kw):
    core = server["core"]
    with core.db.session() as s:
        record(core, s, msg, kind=kind, notify=True, level="error" if kind == "failed" else "success", **kw)


def test_03_notification_centre_badge_group_read(page, server):
    api(page, "POST", "/api/notifications/read")
    ch = server["ch"]["id"]
    _notify(server, "Failed: the caption is too long for X", channel_id=ch)
    _notify(server, "Published to @huhbyte_demo", kind="sent", channel_id=ch)
    _notify(server, "Failed: token expired", channel_id=ch)
    goto(page, server, "/home")
    page.reload()
    T(page, "notifications-badge").wait_for()
    assert T(page, "notifications-badge").inner_text() == "3"
    T(page, "notifications-button").click()
    T(page, "notifications-panel").wait_for()
    page.wait_for_function("document.querySelectorAll('[data-testid=notification-item]').length >= 3")
    assert page.get_by_test_id("notification-item").first.get_attribute("data-read") == "0"
    T(page, "notifications-group-type").click()
    page.wait_for_function("document.querySelectorAll('[data-testid=notifications-group-section]').length >= 2")
    shot(page, "notifications-1280")
    T(page, "notification-mark-read").first.click()
    page.wait_for_function("document.querySelector('[data-testid=notifications-badge]')?.innerText === '2'")
    T(page, "notifications-show-unread").click()
    page.wait_for_function("document.querySelectorAll('[data-testid=notification-item]').length === 2")
    T(page, "notifications-read-all").click()
    T(page, "notifications-empty").wait_for()
    T(page, "notifications-badge").wait_for(state="detached")
    # Escape closes and gives focus back to the bell
    page.keyboard.press("Escape")
    T(page, "notifications-panel").wait_for(state="hidden")
    assert page.evaluate("document.activeElement?.dataset.testid") == "notifications-button"


def test_04_notification_prefs_hide_a_kind(page, server):
    T(page, "notifications-button").click()
    T(page, "notifications-prefs-toggle").click()
    T(page, "notifications-prefs").wait_for()
    sw = T(page, "notification-pref-sent-in_app")
    assert sw.get_attribute("aria-checked") == "true"
    sw.click()
    page.wait_for_function("document.querySelector('[data-testid=notification-pref-sent-in_app]').getAttribute('aria-checked') === 'false'")
    assert api(page, "GET", "/api/notifications/prefs")["prefs"]["sent"]["in_app"] is False
    T(page, "notifications-prefs-toggle").click()
    T(page, "notifications-list").wait_for()
    assert "Published to @huhbyte_demo" not in T(page, "notifications-list").inner_text()
    page.keyboard.press("Escape")
    api(page, "PUT", "/api/notifications/prefs", {"prefs": {"sent": {"in_app": True}}})


def test_05_notification_link_opens_post(page, server):
    t = api(page, "POST", "/api/posts", {"caption": "draft for link", "channel_ids": [server["ch"]["id"]], "when": "draft"})["targets"][0]
    _notify(server, "Failed: link test", target_id=t["id"], channel_id=server["ch"]["id"])
    page.reload()
    T(page, "notifications-badge").wait_for()
    T(page, "notifications-button").click()
    page.get_by_test_id("notification-item").filter(has_text="link test").first.click()
    page.wait_for_function(f"location.hash.includes('post={t['id']}')")
    T(page, "page-queue").wait_for()


def test_06_queue_tabs_keyboard_url_and_back(page, server):
    goto(page, server, "/queue")
    T(page, "queue-tabs").wait_for()
    tabs = T(page, "queue-tabs")
    assert tabs.get_attribute("role") == "tablist"
    first = T(page, "queue-tabs-queue")
    assert first.get_attribute("aria-selected") == "true" and first.get_attribute("tabindex") == "0"
    assert T(page, "queue-tabs-drafts").get_attribute("tabindex") == "-1"
    T(page, "queue-tabs-drafts-count").wait_for()
    first.focus()
    page.keyboard.press("ArrowRight")
    page.wait_for_function("location.hash.includes('tab=drafts')")
    assert page.evaluate("document.activeElement?.dataset.testid") == "queue-tabs-drafts"
    page.keyboard.press("End")
    page.wait_for_function("location.hash.includes('tab=failed')")
    page.keyboard.press("Home")
    page.wait_for_function("!location.hash.includes('tab=') || location.hash.includes('tab=queue')")
    T(page, "queue-tabs-sent").click()
    page.wait_for_function("location.hash.includes('tab=sent')")
    page.go_back()
    page.wait_for_function("!location.hash.includes('tab=sent')")
    page.wait_for_function("document.querySelector('[data-testid=queue-tabs-sent]').getAttribute('aria-selected') === 'false'")
    page.go_forward()
    page.wait_for_function("document.querySelector('[data-testid=queue-tabs-sent]').getAttribute('aria-selected') === 'true'")
    # a deep link opens straight on that tab
    goto(page, server, "/queue?tab=drafts")
    page.wait_for_function("document.querySelector('[data-testid=queue-tabs-drafts]')?.getAttribute('aria-selected') === 'true'")


def test_07_tabs_scroll_on_a_phone(page, server):
    page.set_viewport_size({"width": 390, "height": 844})
    try:
        goto(page, server, "/insights?view=overview")
        T(page, "insights-view").wait_for()
        m = page.evaluate("""() => { const el = document.querySelector('[data-testid=insights-view]');
            return {sw: el.scrollWidth, cw: el.clientWidth, ox: getComputedStyle(el).overflowX, w: el.getBoundingClientRect().width} }""")
        assert m["ox"] == "auto" and m["w"] <= 390
        last = page.evaluate("document.querySelectorAll('[data-testid=insights-view] [role=tab]').length")
        T(page, "insights-view").locator("[role=tab]").first.focus()
        page.keyboard.press("End")
        page.wait_for_timeout(300)
        vis = page.evaluate("""() => { const t = document.querySelector('[data-testid=insights-view] [aria-selected=true]');
            const r = t.getBoundingClientRect(), p = t.parentElement.getBoundingClientRect(); return r.right <= p.right + 1 && r.left >= p.left - 1 }""")
        assert last > 1 and vis
        # every tab row on the page scrolls inside itself instead of pushing the page wider
        wide = page.evaluate("""() => [...document.querySelectorAll('[role=tablist]')].filter(el => {
            const r = el.getBoundingClientRect(); return r.width > window.innerWidth || el.scrollWidth > el.clientWidth + 1 && getComputedStyle(el).overflowX !== 'auto'
          }).map(el => el.dataset.testid)""")
        assert wide == [], wide
        goto(page, server, "/queue")
        T(page, "queue-tabs").wait_for()
        shot(page, "queue-390")
        T(page, "notifications-button").click()
        T(page, "notifications-panel").wait_for()
        box = T(page, "notifications-panel").bounding_box()
        assert box["x"] >= 0 and box["x"] + box["width"] <= 390
        shot(page, "notifications-390")
        page.keyboard.press("Escape")
    finally:
        page.set_viewport_size({"width": 1440, "height": 900})


def test_08_cross_tab_sync_read_state_and_sign_out(page, server):
    _notify(server, "Failed: cross tab")
    other = page.context.new_page()
    other_errors = []
    other.on("pageerror", lambda e: other_errors.append(str(e)))
    try:
        other.goto(server["base"] + "/#/home")
        other.get_by_test_id("notifications-badge").wait_for()
        page.reload()
        T(page, "notifications-badge").wait_for()
        T(page, "notifications-button").click()
        T(page, "notifications-read-all").click()
        # the other tab hears about it at once (BroadcastChannel), well before its 15 s poll
        other.get_by_test_id("notifications-badge").wait_for(state="detached", timeout=4000)
        # signing out in one tab signs out the other
        page.keyboard.press("Escape")
        T(page, "logout").click()
        T(page, "login-password").wait_for()
        other.get_by_test_id("login-password").wait_for(timeout=4000)
        assert other_errors == []
    finally:
        other.close()
    T(page, "login-password").fill(PASSWORD)
    T(page, "login-submit").click()
    T(page, "page-home").wait_for()


def test_99_no_javascript_or_console_errors(page):
    assert page.errors == [], page.errors
    noise = [e for e in getattr(page, "console_errors", []) if "401" not in e]   # the sign-out step answers 401 once, by design
    assert noise == [], noise
