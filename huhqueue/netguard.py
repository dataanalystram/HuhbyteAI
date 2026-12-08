"""Outbound fetch guard for URLs a person or an agent hands us (link previews, media from a URL, Open Graph images).

A user-supplied URL must never let HuhbyteAI reach its own machine, the LAN or a cloud metadata endpoint (SSRF). Every
such fetch goes through `fetch()` / `stream_to()` here:

- only http / https, no user:password@ part, ports 80 and 443 only (any other port fails closed);
- the host is resolved once and EVERY address must be public (not private, loopback, link-local, CGNAT, multicast,
  reserved, or one of the metadata addresses below); the connection is then pinned to that vetted address, so a DNS
  answer that changes between the check and the connect (rebinding) cannot redirect it;
- redirects are not followed blindly: each Location is parsed, re-vetted and re-pinned, at most `max_redirects` hops;
- no proxy from the environment (`trust_env=False`), bodies are capped while streaming (decompression bombs included,
  since the cap counts decoded bytes);
- anything unexpected (bad port, garbled Location, TLS or socket error, closed client) becomes a clean `FetchError`.

`allow_private=True` (webhooks and the notification webhook: a local n8n is a normal setup) also accepts loopback,
RFC 1918 / ULA and CGNAT addresses and any port, but never link-local / cloud metadata, multicast, reserved or
unspecified addresses. The owner can opt fetches into the same policy with HUHQ_ALLOW_PRIVATE_FETCH=1.
"""
from __future__ import annotations

import ipaddress
import os
import socket
from dataclasses import dataclass, field
from urllib.parse import urljoin, urlsplit

import httpcore
import httpx

METADATA = {"169.254.169.254", "fd00:ec2::254", "100.100.100.200", "192.0.0.192", "169.254.170.2"}
CGNAT = ipaddress.ip_network("100.64.0.0/10")
PORTS = {"http": 80, "https": 443}
UA = "Mozilla/5.0 (compatible; HuhbyteAI link preview; +https://github.com/dataanalystram/HuhbyteAI)"


class FetchError(ValueError):
    """The URL was refused or the fetch failed; the message is safe to show to the person."""


def _resolve(host: str, port: int) -> list[str]:
    return [ai[4][0] for ai in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)]


RESOLVER = _resolve     # tests swap this for a fake (no real DNS in CI)


def is_public(ip: str) -> bool:
    try:
        a = ipaddress.ip_address(ip.split("%", 1)[0])
    except ValueError:
        return False
    if a.version == 6 and a.ipv4_mapped:
        a = a.ipv4_mapped
    if str(a) in METADATA or (a.version == 4 and a in CGNAT):
        return False
    return a.is_global and not (a.is_multicast or a.is_reserved or a.is_loopback or a.is_link_local
                                or a.is_private or a.is_unspecified)


def private_allowed() -> bool:
    """The owner's opt-in (HUHQ_ALLOW_PRIVATE_FETCH=1) to fetch from their own LAN; metadata stays blocked."""
    return os.environ.get("HUHQ_ALLOW_PRIVATE_FETCH", "").strip().lower() in ("1", "true", "yes")


def _ok_private(ip: str) -> bool:
    """The allow_private policy: LAN and loopback are fine, link-local / metadata / reserved never are."""
    try:
        a = ipaddress.ip_address(ip.split("%", 1)[0])
    except ValueError:
        return False
    if a.version == 6 and a.ipv4_mapped:
        a = a.ipv4_mapped
    if str(a) in METADATA or a.is_link_local or a.is_multicast or a.is_unspecified:
        return False
    if a.is_reserved and not a.is_private:
        return False
    return True


def _parse(url, allow_private: bool = False) -> tuple[str, int, str]:
    url = (url or "").strip() if isinstance(url, str) else ""
    if not url:
        raise FetchError("Use a full http(s):// link")
    if len(url) > 2048:
        raise FetchError("That link is too long")
    try:
        p = urlsplit(url)
        port = p.port
    except ValueError as e:
        raise FetchError("That link is not a valid URL") from e
    if p.scheme not in PORTS or not p.hostname:
        raise FetchError("Use a full http(s):// link")
    if p.username or p.password:
        raise FetchError("Links with a user name or password are not allowed")
    if port is not None and port != PORTS[p.scheme] and not allow_private:
        raise FetchError("Only the standard web ports (80 and 443) are allowed")
    return p.scheme, port or PORTS[p.scheme], p.hostname.rstrip(".").lower()


def vet(url: str, allow_private: bool = False) -> tuple[str, int, str]:
    """(scheme, port, hostname) of an acceptable URL whose every DNS answer passes the policy, else FetchError."""
    scheme, port, host = _parse(url, allow_private)
    pin(host, port, allow_private)
    return scheme, port, host


def pin(host: str, port: int, allow_private: bool = False) -> str:
    """The vetted address to connect to, or FetchError. All answers must pass, not just the first."""
    try:
        literal = ipaddress.ip_address(host.strip("[]"))
        addrs = [str(literal)]
    except ValueError:
        if not allow_private and (host == "localhost" or host.endswith((".localhost", ".local", ".internal", ".home.arpa"))):
            raise FetchError("That address is not reachable from here") from None
        try:
            addrs = list(dict.fromkeys(RESOLVER(host, port)))
        except (OSError, UnicodeError, ValueError) as e:
            raise FetchError("That site could not be found") from e
    if not addrs:
        raise FetchError("That site could not be found")
    if allow_private:
        if not all(_ok_private(a) for a in addrs):
            raise FetchError(f"{host} points to a link-local / cloud metadata or reserved address, which HuhbyteAI does not contact")
    elif not all(is_public(a) for a in addrs):
        raise FetchError("That address is not reachable from here (private or internal network)")
    return addrs[0]


class _PinnedBackend(httpcore.NetworkBackend):
    """Connects to the vetted address whatever host the URL names; TLS still checks the certificate for that host."""

    def __init__(self, ip: str, inner: httpcore.NetworkBackend | None = None):
        self.ip, self.inner = ip, inner or httpcore.SyncBackend()

    def connect_tcp(self, host, port, timeout=None, local_address=None, socket_options=None):
        return self.inner.connect_tcp(self.ip, port, timeout=timeout, local_address=local_address,
                                      socket_options=socket_options)

    def connect_unix_socket(self, path, timeout=None, socket_options=None):   # pragma: no cover - never used
        raise httpcore.ConnectError("unix sockets are not allowed")

    def sleep(self, seconds):   # pragma: no cover
        self.inner.sleep(seconds)


def _client(ip: str, timeout: float) -> httpx.Client:
    t = httpx.HTTPTransport(retries=0)
    t._pool = httpcore.ConnectionPool(ssl_context=httpx.create_ssl_context(), max_connections=2,
                                      network_backend=_PinnedBackend(ip))
    return httpx.Client(transport=t, trust_env=False, follow_redirects=False, timeout=timeout,
                        headers={"User-Agent": UA})


@dataclass
class Fetched:
    url: str                     # final URL after vetted redirects
    status: int
    headers: dict = field(default_factory=dict)
    body: bytes = b""
    truncated: bool = False

    @property
    def content_type(self) -> str:
        return (self.headers.get("content-type") or "").split(";")[0].strip().lower()

    def text(self) -> str:
        return self.body.decode("utf-8", "replace")


def _run(url: str, sink, *, max_bytes: int, truncate: bool, max_redirects: int, timeout: float,
         accept: str, headers: dict | None = None) -> Fetched:
    seen = 0
    allow_private = private_allowed()
    extra = dict(headers or {})
    while True:
        _scheme, port, host = _parse(url, allow_private)
        ip = pin(host, port, allow_private)
        try:
            with _client(ip, timeout) as c, c.stream("GET", url, headers={**extra, "Accept": accept}) as r:
                if r.status_code in (301, 302, 303, 307, 308) and r.headers.get("location"):
                    seen += 1
                    if seen > max_redirects:
                        raise FetchError("Too many redirects")
                    try:
                        url = urljoin(url, r.headers["location"].strip())
                    except ValueError as e:
                        raise FetchError("The site sent a broken redirect") from e
                    if (urlsplit(url).hostname or "").lower() != host.lower():   # credentials stay with their host
                        extra = {k: v for k, v in extra.items() if k.lower() not in ("authorization", "cookie")}
                    continue
                out = Fetched(url=url, status=r.status_code, headers={k.lower(): v for k, v in r.headers.items()})
                total = 0
                for chunk in r.iter_bytes():
                    total += len(chunk)
                    if total > max_bytes:
                        if not truncate:
                            raise FetchError(f"The file is larger than {max_bytes // 1_000_000} MB")
                        sink(chunk[: max(0, max_bytes - (total - len(chunk)))])
                        out.truncated = True
                        break
                    sink(chunk)
                return out
        except FetchError:
            raise
        except (httpx.HTTPError, httpcore.TimeoutException, httpcore.NetworkError, httpcore.ProtocolError,
                OSError, RuntimeError, ValueError) as e:
            raise FetchError(f"Could not reach that site ({type(e).__name__})") from e


def post(url: str, *, content: bytes, headers: dict | None = None, allow_private: bool = False,
         timeout: float = 10.0, max_bytes: int = 4096) -> Fetched:
    """POST to a vetted URL (webhooks): the connection goes to the address that was vetted (no DNS rebinding between
    the check and the send), no proxy, redirects are never followed (a 3xx is returned as is), and only the first
    max_bytes of the answer are read."""
    allow_private = allow_private or private_allowed()
    _scheme, port, host = _parse(url, allow_private)
    ip = pin(host, port, allow_private)
    try:
        with _client(ip, timeout) as c, c.stream("POST", url, content=content, headers=headers or {}) as r:
            out = Fetched(url=url, status=r.status_code, headers={k.lower(): v for k, v in r.headers.items()})
            buf = bytearray()
            for chunk in r.iter_bytes():
                buf.extend(chunk)
                if len(buf) >= max_bytes:
                    out.truncated = True
                    break
            out.body = bytes(buf[:max_bytes])
            return out
    except FetchError:
        raise
    except (httpx.HTTPError, httpcore.TimeoutException, httpcore.NetworkError, httpcore.ProtocolError,
            OSError, RuntimeError, ValueError) as e:
        raise FetchError(f"Could not reach that site ({type(e).__name__})") from e


def fetch(url: str, *, max_bytes: int = 1_000_000, truncate: bool = True, max_redirects: int = 3,
          timeout: float = 8.0, accept: str = "text/html,application/xhtml+xml;q=0.9,*/*;q=0.5",
          headers: dict | None = None) -> Fetched:
    """GET a page into memory (truncated at max_bytes by default, which is right for reading <head> meta tags).
    `headers` are sent too; Authorization/Cookie are dropped if a redirect leaves the host."""
    buf = bytearray()
    out = _run(url, buf.extend, max_bytes=max_bytes, truncate=truncate, max_redirects=max_redirects,
               timeout=timeout, accept=accept, headers=headers)
    out.body = bytes(buf)
    return out


def stream_to(url: str, fh, *, max_bytes: int, max_redirects: int = 3, timeout: float = 60.0,
              accept: str = "*/*") -> Fetched:
    """GET a file straight into an open binary file; over max_bytes raises FetchError (nothing half-saved is used)."""
    return _run(url, fh.write, max_bytes=max_bytes, truncate=False, max_redirects=max_redirects,
                timeout=timeout, accept=accept)
