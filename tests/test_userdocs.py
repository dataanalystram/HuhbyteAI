"""The user guides (docs/user): every page exists and opens with the intro, search works, public markdown answers,
links and images resolve, and docs/MCP_TOOLS.md stays in sync with the registry."""
import re
from pathlib import Path

import pytest

from huhqueue import userdocs

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs" / "user"
SLUGS = [p[0] for p in userdocs.PAGES]


def test_pages_and_files_match():
    files = {f.stem for f in DOCS.glob("*.md")}
    assert files == set(SLUGS), (files ^ set(SLUGS))
    assert "integrations" in SLUGS and len(SLUGS) == len(set(SLUGS))


@pytest.mark.parametrize("slug", SLUGS)
def test_page_opens_with_what_it_is(slug):
    lines = [x for x in (DOCS / f"{slug}.md").read_text().splitlines() if x.strip()]
    assert lines[0].startswith("# ")
    assert lines[1].startswith("> " + userdocs.WHAT_IT_IS), slug
    assert "HuhbyteAI is a free, open-source" in lines[1]


@pytest.mark.parametrize("slug", SLUGS)
def test_links_and_images_resolve(slug):
    md = (DOCS / f"{slug}.md").read_text()
    md = re.sub(r"```.*?```", "", md, flags=re.S)
    for img in re.findall(r"!\[[^\]]*\]\(([^)]+)\)", md):
        assert (DOCS / img).is_file(), f"{slug}: missing image {img}"
    for href in re.findall(r"(?<!!)\[[^\]]*\]\(([^)\s]+)\)", md):
        if href.startswith(("http://", "https://", "#", "mailto:")):
            continue
        path = href.split("#")[0]
        assert (DOCS / path).resolve().is_file(), f"{slug}: broken link {href}"
        if "#" in href and path.endswith(".md") and (DOCS / path).parent == DOCS:
            anchors = {t["anchor"] for t in userdocs.toc(userdocs.raw(Path(path).stem) or "")}
            assert href.split("#")[1] in anchors, f"{slug}: no heading for {href}"


def test_no_old_repo_links():
    for f in DOCS.glob("*.md"):
        assert "github.com/HuhbyteAI/huhqueue" not in f.read_text(), f.name
    assert userdocs.GITHUB == "https://github.com/dataanalystram/HuhbyteAI"


def test_every_page_over_the_api(api):
    listing = api.get("/api/help").json()
    assert [p["slug"] for p in listing["pages"]] == SLUGS and listing["available"]
    for slug in SLUGS:
        r = api.get(f"/api/help/{slug}")
        assert r.status_code == 200, slug
        d = r.json()
        assert d["markdown"].lstrip().startswith("# ") and "<!-- huhq:" not in d["markdown"]
        assert d["source"].startswith("https://github.com/dataanalystram/HuhbyteAI/blob/main/docs/user/")
    assert api.get("/api/help/nope").status_code == 404
    assert api.get("/api/help/..%2Fsecret").status_code == 404


def test_search(api):
    hits = api.get("/api/help", params={"q": "claude desktop"}).json()["results"]
    assert hits and hits[0]["slug"] == "mcp"
    assert api.get("/api/help", params={"q": "zzqqxx-nothing"}).json()["results"] == []
    assert api.get("/api/help", params={"q": "x" * 500}).status_code == 422
    assert userdocs.search("") == []


def test_public_markdown_routes(app):
    from fastapi.testclient import TestClient
    anon = TestClient(app)   # no session, no token
    idx = anon.get("/docs")
    assert idx.status_code == 200 and idx.headers["content-type"].startswith("text/markdown")
    for slug in SLUGS:
        assert f"/docs/{slug}.md" in idx.text
        r = anon.get(f"/docs/{slug}.md")
        assert r.status_code == 200 and r.headers["content-type"].startswith("text/markdown"), slug
    assert anon.get("/docs/nope.md").status_code == 404
    assert anon.get("/docs/img/..%2F..%2Fsecret.key").status_code == 404
    assert anon.get("/docs/img/Bad Name.png").status_code == 404


def test_generated_blocks_are_filled():
    mcp = userdocs.raw("mcp")
    assert "| `list_channels` |" in mcp and "| `channel_list` |" not in mcp
    assert "| `huhqueue schedule` |" in userdocs.raw("cli")
    assert "`POST /api/posts`" in userdocs.raw("api")


def test_mcp_tools_doc_in_sync():
    import huhqueue.api.app  # noqa: F401  (feature modules register their actions)
    want = userdocs.mcp_tools_doc()
    have = (ROOT / "docs" / "MCP_TOOLS.md").read_text(encoding="utf-8")
    assert have == want, "docs/MCP_TOOLS.md is stale: run python -m huhqueue.userdocs --write"


def test_mcp_tools_doc_lists_every_offered_tool():
    from huhqueue import actions as reg
    import huhqueue.api.app  # noqa: F401
    doc = (ROOT / "docs" / "MCP_TOOLS.md").read_text(encoding="utf-8")
    for name in reg.mcp_tool_names():
        assert f"| `{name}` |" in doc, name


def test_llms_full_includes_the_guides(api):
    txt = api.get("/llms-full.txt").text
    assert "/docs/mcp.md" in txt


def test_readme_dockerfile_notice():
    readme = (ROOT / "README.md").read_text()
    assert "/docs" in readme and "docs/user" in readme
    assert "COPY docs/user ./huhqueue/docs_user" in (ROOT / "Dockerfile").read_text()
    assert '"docs_user/*.md"' in (ROOT / "pyproject.toml").read_text()
    notice = (ROOT / "NOTICE").read_text()
    assert "Fumadocs" in notice and "Nextra" in notice and "no code" in notice


def test_docs_dir_env_override(tmp_path, monkeypatch):
    (tmp_path / "getting-started.md").write_text("# x")
    monkeypatch.setenv("HUHQ_DOCS_DIR", str(tmp_path))
    assert userdocs.docs_dir() == tmp_path
