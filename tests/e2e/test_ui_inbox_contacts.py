"""Browser tests for Community inbox v2 and Contacts v2: keyboard triage, bulk select (shift range, select all matching),
filters, saved views, moderation, AI reply, contacts table, merge, CSV import, erase, and the 390 px layout."""
from datetime import datetime, timedelta

from huhqueue.models import Comment
from huhqueue.services import inbox

from .conftest import PASSWORD, T, api, ask_ok, goto, toast


def wait_count(page, tid, n):
    page.wait_for_function(f"document.querySelectorAll('[data-testid={tid}]').length === {n}")


def test_00_login_and_seed(page, server):
    goto(page, server, "/home")
    T(page, "login-password").fill(PASSWORD)
    T(page, "login-password2").fill(PASSWORD)
    T(page, "login-submit").click()
    T(page, "page-home").wait_for()
    a = api(page, "POST", "/api/connect/fake/token", {"access_token": "tok-inbox", "username": "huhbyte_demo"})
    b = api(page, "POST", "/api/connect/fake/token", {"access_token": "tok-inb2", "username": "second_brand"})
    server["a"], server["b"] = a, b
    rows = [(a, "fan_one", "Love this! Which model is it?"), (a, "fan_two", "Great breakdown, thanks"),
            (a, "critic", "This is misleading clickbait"), (b, "fan_one", "Saw this on your other channel"),
            (a, "lurker", "first time here"), (b, "dupe_fan", "me again from my other account")]
    with server["core"].db.session() as s:
        for i, (ch, who, text) in enumerate(rows):
            c = Comment(channel_id=ch["id"], external_id=f"ib{i}", author=who, text=text, status="open", media_caption="Launch recap",
                        media_external_id="m1", at=datetime.utcnow() - timedelta(hours=i + 1))
            inbox.enrich(c)
            s.add(c)
    page.reload()                       # the channels were connected through the API: load them into the app
    T(page, "page-home").wait_for()


def test_01_inbox_list_detail_and_keyboard(page, server):
    goto(page, server, "/community")
    T(page, "page-community").wait_for()
    wait_count(page, "comment-card", 6)
    page.wait_for_function("document.querySelector('[data-testid=community-filter-open]').innerText.includes('6')")
    T(page, "inbox-detail").wait_for()                                  # the first comment opens on its own
    assert "fan_one" in T(page, "inbox-detail").inner_text()
    page.locator("body").click(position={"x": 5, "y": 300})
    page.keyboard.press("j")
    page.wait_for_function("document.querySelector('[data-testid=inbox-detail]').innerText.includes('fan_two')")
    page.keyboard.press("k")
    page.wait_for_function("document.querySelector('[data-testid=inbox-detail]').innerText.includes('fan_one')")
    page.keyboard.press("x")
    T(page, "inbox-bulkbar").wait_for()
    assert "1 selected" in T(page, "inbox-selected-count").inner_text()
    page.keyboard.press("Escape")
    T(page, "inbox-bulkbar").wait_for(state="detached")
    page.keyboard.press("?")
    T(page, "inbox-shortcuts").wait_for()
    T(page, "inbox-shortcuts-close").click()
    T(page, "inbox-shortcuts").wait_for(state="detached")
    page.keyboard.press("r")
    page.wait_for_function("document.activeElement?.dataset?.testid === 'comment-reply-input'")
    T(page, "comment-reply-input").fill("@fan_one It's GPT-6.")
    T(page, "comment-reply").click(); toast(page, "Reply sent")
    wait_count(page, "comment-card", 5)                                # it left Unanswered
    T(page, "community-filter-answered").click()
    wait_count(page, "comment-card", 1)
    T(page, "community-filter-open").click()
    wait_count(page, "comment-card", 5)
    T(page, "inbox-detail").wait_for()
    page.locator("body").click(position={"x": 5, "y": 300})
    page.keyboard.press("e"); toast(page, "Marked done")
    wait_count(page, "comment-card", 4)


def test_02_bulk_shift_range_and_select_all(page, server):
    goto(page, server, "/community?status=open")
    wait_count(page, "comment-card", 4)
    T(page, "inbox-select").nth(0).click()
    T(page, "inbox-select").nth(2).click(modifiers=["Shift"])
    assert "3 selected" in T(page, "inbox-selected-count").inner_text()
    T(page, "inbox-bulk-tag").click(); ask_ok(page, "launch")
    toast(page, "3 updated")
    goto(page, server, "/community?status=all&tag=launch")
    wait_count(page, "comment-card", 3)
    goto(page, server, "/community?status=open")
    wait_count(page, "comment-card", 4)
    T(page, "inbox-select-all").click()
    assert "4 selected" in T(page, "inbox-selected-count").inner_text()
    T(page, "inbox-bulk-read").click(); toast(page, "4 updated")
    assert api(page, "GET", "/api/inbox/counts?status=open")["unread"] <= 2


def test_03_filters_search_saved_views(page, server):
    goto(page, server, "/community?status=all")
    wait_count(page, "comment-card", 6)
    T(page, "inbox-sentiment").select_option("negative")
    wait_count(page, "comment-card", 1)
    assert "critic" in T(page, "comment-card").first.inner_text()
    T(page, "inbox-views").click(); T(page, "inbox-view-save").click(); ask_ok(page, "Critics")
    toast(page, "Saved")
    T(page, "filter-clear").click()
    wait_count(page, "comment-card", 6)
    T(page, "comments-search").fill("other")
    wait_count(page, "comment-card", 2)
    T(page, "comments-search").fill("")
    wait_count(page, "comment-card", 6)
    T(page, "inbox-views").click(); T(page, "inbox-view").filter(has_text="Critics").click()
    wait_count(page, "comment-card", 1)
    T(page, "inbox-more-filters").click(); T(page, "inbox-question").click()
    T(page, "inbox-empty").wait_for()                                 # negative AND question: nothing, with a way out
    T(page, "inbox-empty-clear").click()
    wait_count(page, "comment-card", 6)
    T(page, "inbox-views").click(); T(page, "inbox-view-delete").first.click(); toast(page, "deleted")
    T(page, "comments-channel").select_option(server["b"]["id"])
    wait_count(page, "comment-card", 2)
    T(page, "filter-clear").click()
    wait_count(page, "comment-card", 6)


def test_04_moderation_ai_and_contact_panel(page, server):
    goto(page, server, "/community?status=all&q=critic")
    wait_count(page, "comment-card", 1)
    T(page, "inbox-detail").wait_for()
    T(page, "inbox-more").click(); T(page, "inbox-hide").click(); toast(page, "Hidden on fake")
    T(page, "inbox-ai-suggest").click()
    T(page, "inbox-ai-suggestion").first.click()
    assert T(page, "comment-reply-input").input_value().startswith("@critic")
    T(page, "inbox-spam").click(); toast(page, "spam")
    goto(page, server, "/community?status=spam")
    wait_count(page, "comment-card", 1)
    goto(page, server, "/community?status=all&q=fan_one")
    T(page, "inbox-detail").wait_for()
    T(page, "commenter-chip").first.click()
    T(page, "contact-panel").wait_for()
    page.wait_for_function("document.querySelectorAll('[data-testid=contact-history-item]').length === 2")
    T(page, "contact-close").click()
    T(page, "comment-flag").click(); toast(page, "Flagged")
    T(page, "comment-assign").click(); T(page, "comment-assign-input").fill("Ram"); page.keyboard.press("Enter"); toast(page, "Assigned")


def test_05_contacts_table_bulk_merge_import(page, server):
    goto(page, server, "/contacts")
    T(page, "page-contacts").wait_for()
    page.wait_for_function("document.querySelectorAll('[data-testid=contact-row]').length >= 5")
    T(page, "contacts-sort-comments").click()
    page.wait_for_function("document.querySelector('[data-testid=contact-row]').innerText.includes('fan_one')")
    T(page, "contacts-columns").click(); T(page, "contacts-col-email").click()
    page.locator("th", has_text="Email").wait_for()
    T(page, "contacts-channel").select_option(server["b"]["id"])
    wait_count(page, "contact-row", 2)
    T(page, "contacts-clear").click()
    page.wait_for_function("document.querySelectorAll('[data-testid=contact-row]').length >= 5")
    row = lambda h: T(page, "contact-row").filter(has_text=h).locator("[data-testid=contact-select]")  # noqa: E731
    row("fan_one").click(); row("dupe_fan").click()
    T(page, "contacts-bulk-tag").click(); ask_ok(page, "vip"); toast(page, "2 contacts updated")
    page.wait_for_function("document.querySelectorAll('[data-testid=contact-select]:checked').length === 0")
    row("fan_one").click(); row("dupe_fan").click()
    T(page, "contacts-bulk-merge").click()
    T(page, "contacts-merge-dialog").wait_for()
    T(page, "contacts-merge-confirm").click(); toast(page, "Merged 1")
    fan = api(page, "GET", "/api/contacts/fan_one")
    assert fan["aliases"] == ["dupe_fan"] and "vip" in fan["tags"]
    T(page, "contacts-import").click()
    T(page, "contacts-import-text").fill("handle,name,email,tags\nnew_lead,New Lead,lead@example.com,press\n,missing,,\n")
    T(page, "contacts-import-run").click()
    T(page, "contacts-import-result").wait_for()
    assert "Row 3" in T(page, "contacts-import-result").inner_text()
    T(page, "contacts-import-close").click()
    T(page, "contact-row").filter(has_text="new_lead").wait_for()
    assert "/api/contacts/export.csv" in T(page, "contacts-export").get_attribute("href")


def test_06_contact_profile_and_erase(page, server):
    goto(page, server, "/contacts?contact=fan_one")
    T(page, "contact-profile").wait_for()
    page.wait_for_function("document.querySelectorAll('[data-testid=contact-timeline-item]').length === 3")
    T(page, "contact-posts").wait_for()
    T(page, "contact-notes").fill("Asks great questions")
    T(page, "contact-email").click(); toast(page, "Saved")
    T(page, "contact-email").fill("not an email")
    T(page, "contact-tags").click(); toast(page, "doesn't look right")
    T(page, "contact-dm-note").wait_for()
    goto(page, server, "/contacts?contact=lurker")
    T(page, "contact-erase").click()
    T(page, "contact-erase-dialog").wait_for()
    assert T(page, "contact-erase-confirm").is_disabled()
    T(page, "contact-erase-confirm-input").fill("lurker")
    T(page, "contact-erase-confirm").click(); toast(page, "Erased @lurker")
    assert api(page, "GET", "/api/contacts/lurker")["detail"] == "Contact not found"


def test_07_mobile_390(page, server):
    page.set_viewport_size({"width": 390, "height": 844})
    try:
        goto(page, server, "/community?status=all")
        page.wait_for_function("document.querySelectorAll('[data-testid=comment-card]').length >= 3")
        assert not T(page, "inbox-detail").is_visible()                 # list first on a phone
        T(page, "inbox-open").first.click()
        T(page, "inbox-detail").wait_for()
        T(page, "inbox-back").click()
        T(page, "inbox-open").first.wait_for()
        shots = __import__("os").environ.get("HQ_SHOTS_DIR")
        if shots:
            page.screenshot(path=f"{shots}/inbox-390.png")
        wide = page.evaluate("document.querySelector('[data-testid=page-community]').scrollWidth")
        assert wide <= 400, wide
        goto(page, server, "/contacts")
        page.wait_for_function("document.querySelectorAll('[data-testid=contact-row]').length >= 3")
        T(page, "contact-row").first.click()
        T(page, "contact-profile").wait_for()
        T(page, "contact-profile-back").click()
        T(page, "contacts-table").wait_for()
    finally:
        page.set_viewport_size({"width": 1440, "height": 900})


def test_99_no_javascript_errors(page):
    assert page.errors == [], page.errors
