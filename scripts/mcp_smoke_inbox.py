"""MCP smoke test for the Community inbox + Contacts tools, against a RUNNING HuhbyteAI server (e.g. the demo data).

    HUHQ_DATA_DIR=./demo-data HUHQ_ENABLE_FAKE=1 python scripts/demo_seed.py
    HUHQ_DATA_DIR=./demo-data HUHQ_ENABLE_FAKE=1 HUHQ_ADMIN_PASSWORD=demo-password huhqueue serve --no-worker &
    HUHQ_URL=http://127.0.0.1:8787 HUHQ_API_TOKEN=$(huhqueue token --scopes read,write,comments) python scripts/mcp_smoke_inbox.py

It starts `python -m huhqueue mcp` (stdio JSON-RPC, exactly what Claude Desktop / Cursor run), lists the tools and calls
the inbox and contacts tools an agent needs. Read-only except for a tag it adds and removes again. Exit code 1 on failure.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys

WANT = {"inbox_list", "inbox_counts", "inbox_get", "inbox_update", "inbox_bulk", "inbox_bulk_moderate", "inbox_moderate",
        "inbox_views", "inbox_view_save", "inbox_view_delete", "inbox_capabilities", "contact_list", "contact_get",
        "contact_update", "contact_bulk", "contact_merge", "contact_import", "contact_export", "contact_segments"}


class Mcp:
    def __init__(self):
        self.p = subprocess.Popen([sys.executable, "-m", "huhqueue", "mcp"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  text=True, env=os.environ.copy())
        self.n = 0

    def rpc(self, method, params=None):
        self.n += 1
        self.p.stdin.write(json.dumps({"jsonrpc": "2.0", "id": self.n, "method": method, "params": params or {}}) + "\n")
        self.p.stdin.flush()
        return json.loads(self.p.stdout.readline())

    def call(self, name, args=None):
        r = self.rpc("tools/call", {"name": name, "arguments": args or {}})["result"]
        text = r["content"][0]["text"]
        try:
            data = json.loads(text)
        except ValueError:
            data = text
        if isinstance(data, dict) and "output" in data and data.get("status") == "done":
            data = data["output"]
        return r.get("isError", False), data

    def close(self):
        self.p.stdin.close()
        self.p.wait(5)


def main() -> int:
    m = Mcp()
    ok = True

    def check(label, cond, detail=""):
        nonlocal ok
        ok &= bool(cond)
        print(("PASS " if cond else "FAIL ") + label + (f"  ({detail})" if detail else ""))

    init = m.rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "smoke"}})
    check("initialize", "result" in init)
    names = {t["name"] for t in m.rpc("tools/list")["result"]["tools"]}
    check("inbox + contacts tools listed", WANT <= names, ", ".join(sorted(WANT - names)))
    err, counts = m.call("inbox_counts")
    check("inbox_counts", not err and "open" in counts, str({k: counts.get(k) for k in ("open", "unread", "all")}) if not err else counts)
    err, page = m.call("inbox_list", {"status": "open", "sort": "waiting", "limit": 5})
    check("inbox_list open, waiting longest first", not err and isinstance(page.get("items"), list), f"{page.get('total')} open" if not err else page)
    items = page.get("items") or [] if not err else []
    err, q = m.call("inbox_list", {"has_question": True, "status": "all"})
    check("inbox_list has_question", not err and all(c["has_question"] for c in q["items"]), f"{q.get('total')} questions" if not err else q)
    err, bad = m.call("inbox_list", {"status": "nope"})
    check("bad filter is an error, not a crash", err and "status" in str(bad))
    if items:
        cid = items[0]["id"]
        err, one = m.call("inbox_get", {"id": cid})
        check("inbox_get thread + moderation", not err and "thread" in one and "moderation" in one)
        err, r = m.call("inbox_bulk", {"action": "tag", "ids": [cid], "tags": ["mcp-smoke"]})
        check("inbox_bulk tag", not err and r.get("ok") == 1)
        err, r = m.call("inbox_bulk", {"action": "untag", "ids": [cid], "tags": ["mcp-smoke"]})
        check("inbox_bulk untag (cleanup)", not err and r.get("ok") == 1)
        err, r = m.call("inbox_moderate", {"id": cid, "action": "hide"})
        check("inbox_moderate asks a human first (public)", "confirm" in json.dumps(r).lower(), str(r)[:120])
        err, r = m.call("inbox_bulk", {"action": "close", "ids": "not-a-list"})
        check("ids must be a list", err)
    err, caps = m.call("inbox_capabilities")
    check("inbox_capabilities", not err and isinstance(caps, list), ", ".join(f"{c['provider']}: hide={c['hide']} delete={c['delete']}" for c in caps) if not err else caps)
    err, people = m.call("contact_list", {"sort": "comments", "limit": 5})
    check("contact_list", not err and isinstance(people, list), ", ".join(p["handle"] for p in people) if not err else people)
    if not err and people:
        err, prof = m.call("contact_get", {"id": people[0]["handle"]})
        check("contact_get timeline", not err and "timeline" in prof and prof["dms"]["available"] is False)
    err, segs = m.call("contact_segments")
    check("contact_segments", not err and any(s["id"] == "superfans" for s in segs))
    err, csv_text = m.call("contact_export", {"segment": "superfans"})
    check("contact_export CSV", not err and str(csv_text).startswith("handle,"), str(csv_text)[:60])
    m.close()
    print("OK" if ok else "FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
