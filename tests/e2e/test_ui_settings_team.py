"""End-to-end: every Settings section and the Team screen in a real browser (UI -> API -> DB -> reload), including the
bulk tools. Each step reloads and re-reads so a value that only lived in React state fails the test.

Run:  CHROMIUM_PATH=/usr/lib/chromium/chromium pytest tests/e2e/test_ui_settings_team.py
"""
import json

import httpx
import pyotp

from .conftest import PASSWORD, T, api, ask_ok, goto, toast

CONSOLE = []
HTTP = httpx.Client(trust_env=False, timeout=10)   # never through a sandbox / CI proxy


def nav(page, server, section, testid):
    goto(page, server, f"/settings?section={section}")
    page.reload()
    T(page, testid).wait_for()


def test_00_setup_and_seed(page, server):
    page.on("console", lambda m: CONSOLE.append(m.text) if m.type == "error" else None)
    page.goto(server["base"] + "/")
    T(page, "login-password").fill(PASSWORD)
    T(page, "login-password2").fill(PASSWORD)
    T(page, "login-submit").click()
    T(page, "page-home").wait_for()
    for name in ("huhbyte_main", "huhbyte_two", "huhbyte_three"):
        api(page, "POST", "/api/connect/fake/token", {"access_token": f"tok-{name}", "username": name})


def test_01_preferences_validate_and_persist(page, server):
    nav(page, server, "general", "settings-general")
    T(page, "pref-timezone").fill("Mars/Base"); T(page, "pref-save").click(); toast(page, "isn't a timezone")
    T(page, "pref-timezone").fill("Asia/Kolkata"); T(page, "pref-hashtag-limit").fill("7")
    T(page, "pref-default-when").select_option("prioritize"); T(page, "pref-daily-limit").fill("4")
    T(page, "pref-save").click(); toast(page, "Preferences saved")
    nav(page, server, "general", "settings-general")
    assert T(page, "pref-timezone").input_value() == "Asia/Kolkata"
    assert T(page, "pref-hashtag-limit").input_value() == "7" and T(page, "pref-daily-limit").input_value() == "4"
    assert T(page, "pref-default-when").input_value() == "prioritize"


def test_02_appearance(page, server):
    nav(page, server, "appearance", "settings-appearance")
    T(page, "appearance-dark").click()
    assert page.evaluate("document.documentElement.classList.contains('dark')")
    page.reload(); T(page, "settings-appearance").wait_for()
    assert page.evaluate("document.documentElement.classList.contains('dark')")
    assert T(page, "appearance-dark").get_attribute("aria-checked") == "true"
    T(page, "appearance-system").click()
    assert page.evaluate("localStorage.getItem('huhq-theme')") is None
    T(page, "appearance-light").click()
    assert not page.evaluate("document.documentElement.classList.contains('dark')")


def test_03_apply_one_schedule_to_several_channels(page, server):
    chans = api(page, "GET", "/api/channels")
    nav(page, server, "schedule", "settings-schedule")
    T(page, "bulk-schedule-source").select_option("preset:weekdays-3")
    T(page, "bulk-schedule-all").click()
    T(page, "bulk-schedule-apply").click()
    T(page, "ask").wait_for()
    assert "3 channels" in T(page, "ask-message").inner_text()
    ask_ok(page); toast(page, "Updated 3 channels")
    for c in chans:
        slots = api(page, "GET", f"/api/channels/{c['id']}/slots")
        assert len(slots) == 15 and {s["time"] for s in slots} == {"08:30", "12:30", "18:00"}
    page.reload(); T(page, "settings-schedule-channel").first.wait_for()
    assert "15 slots/week" in T(page, "settings-schedule-channel").first.inner_text()


def test_04_tokens_create_revoke_bulk_revoke(page, server):
    nav(page, server, "api", "settings-api")
    T(page, "token-name").fill(""); T(page, "token-create").click(); toast(page, "Give the token a name")
    for n in ("agent-one", "agent-two", "agent-three"):
        T(page, "token-name").fill(n); T(page, "token-create").click(); T(page, "token-minted").wait_for()
        page.get_by_test_id("token-row").filter(has_text=n).wait_for()
    T(page, "token-revoke").first.click(); T(page, "token-revoke-dialog").wait_for()
    T(page, "token-revoke-cancel").click(); assert T(page, "token-row").count() == 3   # cancel keeps it
    T(page, "token-revoke").first.click(); T(page, "token-revoke-confirm").click(); toast(page, "Token revoked")
    page.wait_for_function("document.querySelectorAll('[data-testid=token-row]').length === 2")
    T(page, "token-select-all").check(); T(page, "token-bulk-revoke").click()
    T(page, "ask").wait_for(); assert "2 tokens" in T(page, "ask").inner_text()
    ask_ok(page); toast(page, "Revoked 2 tokens")
    T(page, "token-empty").wait_for()
    page.reload(); T(page, "token-empty").wait_for()
    assert api(page, "GET", "/api/tokens")["tokens"] == []


def test_05_account_profile_password_and_2fa(page, server):
    nav(page, server, "security", "settings-security")
    T(page, "profile-email").fill("not-an-email"); T(page, "profile-save").click(); toast(page, "valid email")
    T(page, "profile-name").fill("Ram Owner"); T(page, "profile-email").fill("ram@example.com"); T(page, "profile-save").click(); toast(page, "Profile saved")
    page.reload(); T(page, "security-profile").wait_for()
    assert T(page, "profile-name").input_value() == "Ram Owner" and T(page, "profile-email").input_value() == "ram@example.com"
    T(page, "security-current").fill("wrong-password"); T(page, "security-new").fill("another-pass-9"); T(page, "security-change").click(); toast(page, "Current password is wrong")
    T(page, "security-current").fill(PASSWORD); T(page, "security-new").fill("short"); T(page, "security-change").click(); toast(page, "at least 8")
    T(page, "2fa-setup").click(); T(page, "2fa-qr").wait_for()
    secret = T(page, "2fa-secret").inner_text().strip()
    T(page, "2fa-code").fill("000000"); T(page, "2fa-enable").click(); toast(page, "didn't match")
    T(page, "2fa-code").fill(pyotp.TOTP(secret).now()); T(page, "2fa-enable").click(); toast(page, "Two-factor is on")
    T(page, "2fa-recovery-codes").wait_for()
    page.reload(); T(page, "2fa-status").wait_for()
    assert T(page, "2fa-status").inner_text() == "On"
    T(page, "2fa-confirm").fill("not-my-password"); T(page, "2fa-disable").click(); toast(page, "didn't match")
    T(page, "security-2fa").wait_for()   # still signed in
    T(page, "2fa-confirm").fill(PASSWORD); T(page, "2fa-disable").click(); toast(page, "Two-factor is off")
    page.reload(); T(page, "2fa-status").wait_for()
    assert T(page, "2fa-status").inner_text() == "Off"


def test_06_notifications_prefs(page, server):
    nav(page, server, "notifications", "settings-notifications")
    T(page, "notify-webhook").fill("http://169.254.169.254/latest"); T(page, "notify-save").click(); toast(page, "Link-local")
    T(page, "notify-webhook").fill("https://ntfy.sh/huhbyte-e2e"); T(page, "notify-save").click(); toast(page, "Saved")
    page.reload(); T(page, "settings-notifications").wait_for()
    assert T(page, "notify-webhook").input_value() == "https://ntfy.sh/huhbyte-e2e"


def test_07_team_bulk_invite_roles_matrix(page, server):
    nav(page, server, "team", "settings-team")
    assert T(page, "team-role-card").count() == 6
    T(page, "team-invite").click(); T(page, "invite-mode-many").click()
    T(page, "invite-emails").fill("ana@example.com, sam@example.com\nnot-an-email")
    T(page, "invite-role-editor").check()
    T(page, "invite-bulk-submit").click()
    T(page, "ask").wait_for(); assert "3 people" in T(page, "ask-message").inner_text()
    ask_ok(page)
    T(page, "invite-bulk-result").wait_for()
    assert page.locator("[data-testid=invite-bulk-row][data-ok=true]").count() == 2
    assert page.locator("[data-testid=invite-bulk-row][data-ok=false]").count() == 1
    T(page, "invite-done").click()
    team = api(page, "GET", "/api/team")
    assert {m["email"] for m in team["members"]} >= {"ana@example.com", "sam@example.com"}
    page.reload(); T(page, "team-member").first.wait_for()
    for email in ("ana@example.com", "sam@example.com"):
        page.locator(f"[data-testid=team-member][data-email='{email}'] [data-testid=member-select]").check()
    T(page, "team-bulk-role").select_option("viewer"); T(page, "team-bulk-role-apply").click()
    T(page, "ask").wait_for(); assert "2 people" in T(page, "ask-message").inner_text()
    ask_ok(page); toast(page, "Updated 2 people")
    team = api(page, "GET", "/api/team")
    assert {m["role"] for m in team["members"] if m["email"] in ("ana@example.com", "sam@example.com")} == {"viewer"}
    # matrix: select the first channel for everyone, set it to No access
    T(page, "matrix-col").first.click()
    T(page, "matrix-bulk-bar").wait_for(); assert "2 cells" in T(page, "matrix-bulk-bar").inner_text()
    T(page, "matrix-bulk-value").select_option("none"); T(page, "matrix-bulk-apply").click()
    ask_ok(page); toast(page, "Updated 2 cells")
    page.reload(); T(page, "team-matrix").wait_for()
    ch0 = team["channels"][0]["id"]
    team = api(page, "GET", "/api/team")
    assert all(m["channel_access"].get(ch0) == "none" for m in team["members"] if m["role"] == "viewer")
    assert page.locator("[data-testid=matrix-row][data-email='ana@example.com'] [data-testid=matrix-cell]").first.inner_text() == "No access"
    # a row: select every channel for Sam, back to role default
    page.locator("[data-testid=matrix-row][data-email='sam@example.com'] [data-testid=matrix-row-select]").click()
    T(page, "matrix-bulk-value").select_option("default"); T(page, "matrix-bulk-apply").click(); ask_ok(page); toast(page, "Updated 3 cells")
    team = api(page, "GET", "/api/team")
    assert next(m for m in team["members"] if m["email"] == "sam@example.com")["channel_access"] == {}
    # bulk remove Ana
    page.locator("[data-testid=team-member][data-email='ana@example.com'] [data-testid=member-select]").check()
    T(page, "team-bulk-remove").click(); ask_ok(page); toast(page, "Removed 1 person")
    page.locator("[data-testid=team-member][data-email='ana@example.com']").wait_for(state="detached")


def test_08_transfer_ownership(page, server):
    inv = api(page, "POST", "/api/team/invites", {"email": "heir@example.com", "name": "Heir Apparent", "role": "editor"})
    r = HTTP.post(server["base"] + f"/api/invites/{inv['token']}/accept", json={"password": "heir-password-1"})
    assert r.status_code == 200
    nav(page, server, "team", "team-transfer")
    heir = next(m for m in api(page, "GET", "/api/team")["members"] if m["name"] == "Heir Apparent")
    T(page, "transfer-to").select_option(heir["id"])
    T(page, "transfer-password").fill("wrong-password"); T(page, "transfer-submit").click(); ask_ok(page); toast(page, "didn't match")
    T(page, "team-transfer").wait_for()   # a typo keeps you signed in on the same screen
    T(page, "transfer-password").fill(PASSWORD); T(page, "transfer-submit").click(); ask_ok(page); toast(page, "is now the owner")
    assert api(page, "GET", "/api/account")["role"] == "admin"
    page.reload(); T(page, "settings-team").wait_for()
    assert T(page, "team-transfer").count() == 0   # only owners see it


def test_09_export_and_delete_account(page, server):
    nav(page, server, "data", "settings-data")
    with page.expect_download() as d:
        T(page, "data-export").click()
    data = json.loads(open(d.value.path()).read())
    assert data["kind"] == "huhqueue.export" and len(data["channels"]) == 3 and "password_hash" not in json.dumps(data)
    T(page, "data-delete-password").fill(PASSWORD)
    T(page, "data-delete-submit").click(); T(page, "data-delete-submit-confirm").click()
    toast(page, "account was deleted")
    T(page, "login-submit").wait_for(timeout=10000)
    # the new owner still signs in with email + password
    r = HTTP.post(server["base"] + "/api/auth/login", json={"email": "heir@example.com", "password": "heir-password-1"})
    assert r.status_code == 200


def test_10_no_page_or_console_errors(page):
    assert not page.errors, page.errors
    # 4xx answers from the deliberate bad inputs above show up as "Failed to load resource"; anything else is a bug
    bad = [m for m in CONSOLE if "Failed to load resource" not in m]
    assert not bad, bad
