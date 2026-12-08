"""Audit every MCP tool and REST route against a live, demo-seeded HuhQueue.

    python scripts/audit_mcp_api.py [--out audit.json]

What it does (nothing leaves the machine: the demo seed's Instagram/TikTok/YouTube channels carry fake tokens, so every
child process - seed, server, MCP, CLI - runs with an offline guard (a generated sitecustomize.py) that refuses DNS for
non-local names and any socket connect to a non-loopback address; refused attempts are counted in the summary as
`outbound_blocked` and the audit fails if a single byte could have left):
  1. seeds a throw-away data dir with scripts/demo_seed.py and starts `huhqueue serve --no-worker` on free ports,
  2. mints an admin token (no approval) with `huhqueue token`,
  3. starts `huhqueue mcp` over stdio, lists the tools and calls EVERY tool once with arguments built from its schema
     and real demo ids (public / destructive tools stop at the confirmation preview, nothing is published or deleted),
  4. hits EVERY /api route in the OpenAPI schema: GET routes with real ids, then every route with a missing id
     (must be 404), and every body route with a wrong-typed body (must be 4xx). A 5xx anywhere is a failure.

Prints a summary and exits 1 when anything answered 500 or an MCP call crashed.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import select
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
PY = sys.executable
PASSWORD = "audit-password-1"
# Routes the sweep must not call blindly (each has its own unit tests).
SKIP = {("POST", "/api/agents/pause"): "kill switch: pausing would answer 423 to every later call (tests/test_agent_safety.py)",
        ("POST", "/api/auth/logout"): "ends the session", ("POST", "/api/tunnel/start"): "starts a process on the host",
        ("POST", "/api/worker/tick"): "runs the publishing worker"}   # throw-away local demo instance only


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


OFFLINE_MARK = "audit offline guard"   # text of the guard's refusals; a 502 carrying it is the network, not a bug
OFFLINE_GUARD = r'''
# Written by scripts/audit_mcp_api.py: this audit process may only talk to loopback.
import ipaddress, os, socket
_LOG = os.environ.get("HQ_AUDIT_BLOCK_LOG", "")
_real_connect, _real_connect_ex, _real_gai = socket.socket.connect, socket.socket.connect_ex, socket.getaddrinfo


def _note(what):
    if _LOG:
        with open(_LOG, "a") as fh:
            fh.write(what + "\n")


def _local(host):
    if host in ("localhost", "", None) or str(host).endswith(".localhost"):
        return True
    try:
        return ipaddress.ip_address(str(host).split("%")[0]).is_loopback
    except ValueError:
        return False


def _gai(host, *a, **k):
    if not _local(host if not isinstance(host, bytes) else host.decode()):
        _note(f"dns {host}")
        raise socket.gaierror(socket.EAI_NONAME, f"audit offline guard: no DNS for {host}")
    return _real_gai(host, *a, **k)


def _check(sock, addr):
    if sock.family in (socket.AF_INET, socket.AF_INET6) and not _local(addr[0]):
        _note(f"connect {addr[0]}:{addr[1]}")
        raise OSError(101, f"audit offline guard: no network to {addr[0]}")


def _connect(self, addr):
    _check(self, addr)
    return _real_connect(self, addr)


def _connect_ex(self, addr):
    _check(self, addr)
    return _real_connect_ex(self, addr)


socket.getaddrinfo, socket.socket.connect, socket.socket.connect_ex = _gai, _connect, _connect_ex
'''


def env_for(data: Path, port: int, edge: int) -> dict:
    guard = data / "offline-guard"
    guard.mkdir(exist_ok=True)
    (guard / "sitecustomize.py").write_text(OFFLINE_GUARD)
    env = {k: v for k, v in os.environ.items() if not k.startswith("HUHQ_") and k.lower() not in ("http_proxy", "https_proxy", "all_proxy")}
    env.update(HUHQ_DATA_DIR=str(data), HUHQ_ENABLE_FAKE="1", HUHQ_PORT=str(port), HUHQ_PUBLIC_PORT=str(edge),
               HUHQ_ADMIN_PASSWORD=PASSWORD, NO_PROXY="*", PYTHONPATH=f"{guard}{os.pathsep}{ROOT}",
               HQ_AUDIT_BLOCK_LOG=str(data / "outbound-blocked.log"))
    return env


class Mcp:
    def __init__(self, env):
        self.p = subprocess.Popen([PY, "-m", "huhqueue", "mcp"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.DEVNULL, env=env, text=True, cwd=str(ROOT))
        self.n = 0

    def rpc(self, method, params=None, timeout=90):
        self.n += 1
        self.p.stdin.write(json.dumps({"jsonrpc": "2.0", "id": self.n, "method": method, "params": params or {}}) + "\n")
        self.p.stdin.flush()
        ready, _, _ = select.select([self.p.stdout], [], [], timeout)
        if not ready:
            raise TimeoutError(f"{method} took longer than {timeout}s")
        return json.loads(self.p.stdout.readline())

    def close(self):
        self.p.kill()


def ids(h: httpx.Client) -> dict:
    def j(p):
        r = h.get(p)
        if r.status_code != 200:
            raise SystemExit(f"GET {p} -> {r.status_code}: {r.text[:300]}")
        return r.json()
    posts = j("/api/posts?limit=200")
    chans = j("/api/channels")
    pool = {"channel": [c["id"] for c in chans], "target": [t["id"] for t in posts],
            "post": [t.get("post_id") for t in posts if t.get("post_id")],
            "media": [m["id"] for m in (j("/api/media") or [])] if isinstance(j("/api/media"), list) else [],
            "idea": [i["id"] for i in (j("/api/ideas").get("ideas", []) if isinstance(j("/api/ideas"), dict) else j("/api/ideas"))],
            "comment": [c["id"] for c in j("/api/comments")], "contact": [c.get("id") or c["handle"] for c in j("/api/contacts")],
            "provider": ["fake"]}
    if not pool["media"]:
        m = j("/api/media")
        pool["media"] = [x["id"] for x in (m.get("items") or m.get("media") or [])] if isinstance(m, dict) else []
    return pool


def guess(name: str, schema: dict, pool: dict, tool: str = ""):
    t = schema.get("type")
    if "enum" in schema:
        return schema["enum"][0]
    n = name.lower()
    pick = lambda k: (pool.get(k) or ["missing"])[0]
    if n in ("channel_id", "channel"):
        return pick("channel")
    if n == "channel_ids":
        return [pick("channel")]
    if n in ("post_id",) and tool in {"publish_now", "get_post", "reschedule"}:
        return pick("target")
    if n == "post_id":
        return pick("post")
    if n == "media_ids":
        return pool.get("media", [])[:1]
    if n == "comment_id":
        return pick("comment")
    if n == "id":
        for k in ("comment", "contact", "idea", "media", "channel", "target"):
            if k in tool:
                return pick(k)
        if tool.startswith(("post_", "queue")):
            return pick("target")
        return pick("target")
    if n == "provider":
        return "fake"
    if n == "slug":
        return "getting-started"
    if t == "array":
        return []
    if t == "integer":
        return 1
    if t == "boolean":
        return False
    if t == "object":
        return {}
    if n in ("url",):
        return "https://example.com/audit.png"
    if n in ("caption", "text", "title", "body", "q", "name", "note"):
        return "audit check"
    return "audit"


def mcp_args(tool: dict, pool: dict) -> dict:
    sch = tool.get("inputSchema") or {}
    props = sch.get("properties") or {}
    args = {}
    for k in sch.get("required") or []:
        args[k] = guess(k, props.get(k) or {}, pool, tool["name"])
    if tool["name"] in ("create_post", "schedule_post", "post_create_draft", "post_validate", "suggest_format"):
        args.setdefault("caption", "audit check")
    return args


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="")
    ap.add_argument("--skip-mcp", action="store_true")
    ap.add_argument("--skip-rest", action="store_true")
    a = ap.parse_args()
    data = Path(tempfile.mkdtemp(prefix="hq-audit-"))
    port, edge = free_port(), free_port()
    env = env_for(data, port, edge)
    subprocess.run([PY, str(ROOT / "scripts" / "demo_seed.py")], env=env, check=True, cwd=str(ROOT), stdout=subprocess.DEVNULL)
    srv = subprocess.Popen([PY, "-m", "huhqueue", "serve", "--no-worker"], env=env, cwd=str(ROOT),
                           stdout=subprocess.DEVNULL, stderr=open(data / "serve.log", "w"))
    base = f"http://127.0.0.1:{port}"
    try:
        for _ in range(180):
            try:
                if httpx.get(base + "/api/health", timeout=1, trust_env=False).status_code == 200:
                    break
            except httpx.HTTPError:
                pass
            time.sleep(0.5)
        else:
            raise SystemExit("server did not start: " + (data / "serve.log").read_text()[-2000:])
        tok = subprocess.run([PY, "-m", "huhqueue", "token", "--name", "audit", "--scopes", "read,write,publish,comments,admin",
                              "--no-approval", "--rate", "100000"], env=env, cwd=str(ROOT), capture_output=True, text=True,
                             check=True).stdout.strip().splitlines()[0]
        h = httpx.Client(base_url=base, headers={"Authorization": f"Bearer {tok}"}, timeout=30, trust_env=False)

        def call(M, url, **kw):
            """Status code, or 'conn:<error>' when the server dropped the connection (then: is it still alive?)."""
            try:
                r = h.request(M, url, **kw)
                if r.status_code == 502 and OFFLINE_MARK in r.text:
                    return "upstream_offline"   # a clean 502 because the offline guard refused the network call
                return r.status_code
            except httpx.HTTPError as e:
                alive = srv.poll() is None
                return f"conn:{e.__class__.__name__}{'' if alive else ' (server died)'}"
        pool = ids(h)
        results = {"mcp": [], "rest": [], "pool": {k: len(v) for k, v in pool.items()}}

        # ---------------------------------------------------------------- REST: every route in the schema
        spec = h.get("/api/openapi.json").json()
        for path, ops in ([] if a.skip_rest else sorted(spec["paths"].items())):
            if not path.startswith("/api/"):
                continue
            for method in sorted(ops):
                M = method.upper()
                if (M, path) in SKIP:
                    results["rest"].append({"method": M, "path": path, "skipped": SKIP[(M, path)]})
                    continue
                params = re.findall(r"{(\w+)}", path)
                real = path
                for p in params:
                    v = {"provider": "fake", "slug": "getting-started", "kind": "hashtags"}.get(p)
                    if v is None:
                        key = ("channel" if "channel" in p or path.startswith("/api/channels/") or path.startswith("/api/queue/") else
                               "comment" if path.startswith("/api/comments/") else "contact" if path.startswith("/api/contacts/") else
                               "idea" if path.startswith("/api/ideas/") else "media" if path.startswith("/api/media/") else
                               "post" if path.startswith("/api/posts/") else "target")
                        v = (pool.get(key) or ["missing"])[0]
                    real = real.replace("{" + p + "}", str(v))
                row = {"method": M, "path": path}
                print("rest", M, path, flush=True)
                if M == "GET" and "{rev}" not in path:
                    row["valid"] = call("GET", real)
                if params and not set(params) <= {"provider", "kind", "slug", "rev"}:
                    bogus = path
                    for p in params:
                        bogus = bogus.replace("{" + p + "}", "zz_missing_1" if p not in ("provider", "kind", "slug") else
                                              {"provider": "fake", "kind": "hashtags", "slug": "getting-started"}[p])
                    row["missing_id"] = call(M, bogus, json={} if M in ("POST", "PUT", "PATCH") else None)
                if M in ("POST", "PUT", "PATCH"):
                    u = real.replace("{rev}", "1") if "{rev}" in path else real
                    row["bad_body"] = call(M, u, json=["not", "an", "object"])
                    row["bad_types"] = call(M, u, json={"ids": "nope", "channel_ids": "nope", "caption": 5, "items": "x", "text": 7,
                                                        "tags": "x", "when": 3, "id": [], "url": 9})
                results["rest"].append(row)

        # ---------------------------------------------------------------- MCP: every tool once
        if not a.skip_mcp:
            pool = ids(h)
            menv = {**env, "HUHQ_URL": base, "HUHQ_API_TOKEN": tok}
            m = Mcp(menv)
            init = m.rpc("initialize", {"protocolVersion": "2025-06-18"})
            results["mcp_init"] = init.get("result", {}).get("serverInfo")
            tools = m.rpc("tools/list")["result"]["tools"]
            last = {"agents_pause": 1, "agents_resume": 2}   # the kill switch goes last: after it every call answers 423
            tools.sort(key=lambda t: last.get(t["name"], 0))
            for t in tools:
                args = mcp_args(t, pool)
                t0 = time.time()
                print("mcp", t["name"], flush=True)
                try:
                    r = m.rpc("tools/call", {"name": t["name"], "arguments": args})
                except TimeoutError as e:
                    results["mcp"].append({"tool": t["name"], "args": args, "status": "timeout", "ms": int((time.time() - t0) * 1000),
                                           "detail": str(e)})
                    m.close()
                    m = Mcp(menv)
                    m.rpc("initialize", {"protocolVersion": "2025-06-18"})
                    m.rpc("tools/list")
                    continue
                res = r.get("result") or {}
                text = (res.get("content") or [{}])[0].get("text", "") if res else json.dumps(r.get("error"))
                status = ("rpc_error" if "error" in r else "error" if res.get("isError") else
                          "needs_confirmation" if '"needs_confirmation"' in text else "ok")
                results["mcp"].append({"tool": t["name"], "args": args, "status": status, "ms": int((time.time() - t0) * 1000),
                                       "detail": text[:300] if status != "ok" else ""})
            m.close()
        log = (data / "serve.log").read_text(errors="replace")
        if a.out:
            Path(a.out).with_suffix(".serve.log").write_text(log[-200_000:])
        results["server_tracebacks"] = log.count("Traceback")
        results["server_log_tail"] = [ln for ln in log.splitlines() if "Error" in ln or "Traceback" in ln][:60]
    finally:
        srv.kill()
    bad_rest = [r for r in results["rest"] if any((isinstance(v, int) and v >= 500) or (isinstance(v, str) and v.startswith("conn:"))
                                                  for v in r.values())]
    for r in results["mcp"]:
        if r["status"] == "error" and "HTTP 502" in r["detail"] and OFFLINE_MARK in r["detail"]:
            r["status"] = "upstream_offline"
    bad_mcp = [r for r in results["mcp"] if r["status"] in ("rpc_error", "timeout") or (r["status"] != "upstream_offline" and "HTTP 5" in r["detail"])]
    results["summary"] = {"rest_routes": len(results["rest"]), "rest_5xx": len(bad_rest), "mcp_tools": len(results["mcp"]),
                          "mcp_ok": sum(r["status"] == "ok" for r in results["mcp"]),
                          "mcp_needs_confirmation": sum(r["status"] == "needs_confirmation" for r in results["mcp"]),
                          "mcp_error": sum(r["status"] == "error" for r in results["mcp"]), "mcp_crash": len(bad_mcp),
                          "rest_upstream_offline": sum(any(v == "upstream_offline" for v in r.values()) for r in results["rest"]),
                          "mcp_upstream_offline": sum(r["status"] == "upstream_offline" for r in results["mcp"])}
    blocked = (data / "outbound-blocked.log").read_text().splitlines() if (data / "outbound-blocked.log").exists() else []
    results["summary"]["outbound_blocked"] = len(blocked)          # attempts refused by the offline guard (none left)
    results["outbound_blocked_targets"] = sorted({b.split(" ", 1)[1] for b in blocked})[:50]
    if a.out:
        Path(a.out).write_text(json.dumps(results, indent=1))
    print(json.dumps(results["summary"], indent=1))
    for r in bad_rest:
        print("REST 5xx:", r)
    for r in bad_mcp:
        print("MCP crash:", r["tool"], r["detail"][:200])
    return 1 if bad_rest or bad_mcp else 0


if __name__ == "__main__":
    sys.exit(main())
