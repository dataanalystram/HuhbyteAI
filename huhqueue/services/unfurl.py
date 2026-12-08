"""Link previews (unfurl): read a page's Open Graph / Twitter card tags through netguard.

Used by the composer's link card (`POST /api/compose/unfurl`, MCP `compose_unfurl`) and by LinkedIn's article posts.
Only the first ~400 KB of the page is read (meta tags live in <head>), API results are cached for 10 minutes per URL,
and image URLs are only returned when they are plain http(s) links.
"""
from __future__ import annotations

import html
import re
import threading
import time
from urllib.parse import urljoin, urlsplit

from .. import netguard

URL_RE = re.compile(r"https?://[^\s<>\"')\]]+", re.I)
CACHE_TTL = 600
CACHE_MAX = 256
_cache: dict[str, tuple[float, dict]] = {}
_lock = threading.Lock()


def first_url(text: str) -> str:
    m = URL_RE.search(text or "")
    return m.group(0).rstrip(".,;:!?") if m else ""


def _meta(page: str, *names: str) -> str:
    for n in names:
        m = (re.search(rf'<meta[^>]+(?:property|name)=["\']{re.escape(n)}["\'][^>]*content=["\']([^"\']*)', page, re.I)
             or re.search(rf'<meta[^>]+content=["\']([^"\']*)["\'][^>]*(?:property|name)=["\']{re.escape(n)}["\']', page, re.I))
        if m and m.group(1).strip():
            return html.unescape(m.group(1).strip())
    return ""


def _clean(s: str, n: int) -> str:
    return re.sub(r"\s+", " ", s or "").strip()[:n]


def parse(url: str, page: str) -> dict:
    title = _meta(page, "og:title", "twitter:title")
    if not title:
        t = re.search(r"<title[^>]*>(.*?)</title>", page, re.I | re.S)
        title = html.unescape(t.group(1).strip()) if t else ""
    img = _meta(page, "og:image", "og:image:url", "twitter:image")
    img = urljoin(url, img) if img else ""
    if img and urlsplit(img).scheme not in ("http", "https"):
        img = ""
    host = (urlsplit(url).hostname or "").removeprefix("www.")
    return {"url": url, "title": _clean(title, 200) or url,
            "description": _clean(_meta(page, "og:description", "description", "twitter:description"), 300),
            "image": img[:2000], "site_name": _clean(_meta(page, "og:site_name"), 80) or host, "domain": host}


def read_meta(url: str, use_cache: bool = True) -> dict:
    """Best effort: a page that cannot be fetched (or is refused by netguard) gives a bare card with the URL as title."""
    url = (url or "").strip()
    now = time.time()
    if use_cache:
        with _lock:
            hit = _cache.get(url)
            if hit and now - hit[0] < CACHE_TTL:
                return dict(hit[1])
    try:
        r = netguard.fetch(url, max_bytes=400_000)
        ok = r.status < 400 and r.content_type in ("", "text/html", "application/xhtml+xml")
        out = parse(r.url if ok else url, r.text() if ok else "")
        out["url"], out["ok"] = url, ok
    except netguard.FetchError as e:
        out = {**parse(url, ""), "ok": False, "error": str(e)}
    if use_cache:
        with _lock:
            if len(_cache) >= CACHE_MAX:
                for k, _v in sorted(_cache.items(), key=lambda kv: kv[1][0])[: CACHE_MAX // 4]:
                    _cache.pop(k, None)
            _cache[url] = (now, out)
    return dict(out)


def unfurl(url: str) -> dict:
    """For the API: refuse bad or internal URLs up front (FetchError -> 400), otherwise a card (ok=False when unreadable)."""
    netguard.vet(url)                 # resolves and checks every address: internal hosts are a 400 up front, not a silent empty card
    return read_meta(url)
