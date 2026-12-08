"""End-to-end: the Docs section (#/docs) - every guide renders with its images, search finds a page, prev/next work,
and the page logs no console errors (no failed requests, no 404 images)."""
from huhqueue import userdocs

from .conftest import PASSWORD, T, goto


def test_00_login(page, server):
    page.console_errors = []
    page.on("console", lambda m: m.type == "error" and page.console_errors.append(m.text))
    page.goto(server["base"] + "/")
    T(page, "login-password").fill(PASSWORD)
    T(page, "login-password2").fill(PASSWORD)
    T(page, "login-submit").click()
    T(page, "page-home").wait_for()


def test_01_every_guide_renders(page, server):
    for slug, title, _ in userdocs.PAGES:
        goto(page, server, f"/docs/{slug}")
        T(page, "docs-article").wait_for()
        page.get_by_role("heading", level=1, name=title).wait_for()
        assert "What HuhbyteAI is" in T(page, "docs-article").inner_text()
        page.wait_for_load_state("networkidle")
        broken = page.evaluate("[...document.querySelectorAll('[data-testid=docs-article] img')]"
                               ".filter(i => i.complete && i.naturalWidth === 0).map(i => i.src)")
        assert broken == [], (slug, broken)


def test_02_search_finds_mcp(page, server):
    goto(page, server, "/docs")
    T(page, "docs-search").fill("claude desktop")
    T(page, "docs-result").first.wait_for()
    T(page, "docs-result").first.click()
    page.get_by_role("heading", level=1, name="MCP (AI agents)").wait_for()


def test_03_prev_next(page, server):
    goto(page, server, "/docs/getting-started")
    T(page, "docs-next").click()
    page.get_by_role("heading", level=1, name=userdocs.PAGES[1][1]).wait_for()
    T(page, "docs-prev").click()
    page.get_by_role("heading", level=1, name=userdocs.PAGES[0][1]).wait_for()


def test_99_no_console_or_javascript_errors(page):
    assert page.errors == [], page.errors
    assert page.console_errors == [], page.console_errors
