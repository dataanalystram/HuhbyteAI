# MCP + REST audit, December 2026

`scripts/audit_mcp_api.py` seeds a throw-away demo data dir, starts `huhqueue serve --no-worker`, mints an admin token
and then:

1. calls **every MCP tool** once over stdio with arguments built from its schema and real demo ids (public and
   destructive tools stop at the confirmation preview; nothing is published or deleted);
2. hits **every `/api` route** in the OpenAPI schema three ways: GET with real ids, every route with a missing id
   (must be 404) and every body route with a wrong-typed body (must be 4xx).

A 5xx anywhere, a dropped connection or an MCP call that crashes or times out fails the run.

## Run 1: `hba/docs-mcp-audit` at `bf9e53c` (8 Dec 2026)

| | Count |
|---|---|
| REST routes audited | 240 |
| MCP tools audited | 196 |
| REST answers 5xx | **0** |
| MCP crashes / timeouts | **0** |

Caveat found afterwards: the demo seed's Instagram, TikTok and YouTube channels carry fake tokens, and routes such as
`/api/channels/{id}/insights` really called graph.instagram.com / googleapis.com with them (the networks answered 401).
The "nothing leaves the machine" line in the script was therefore not true for run 1. Fixed for run 2 (below).

### Fixes the audit drove (commits on `hba/docs-mcp-audit`)

| Commit | Fix |
|---|---|
| `dabdd30` | 400 (not 500) for wrong-typed fields: UTM, links, RSS, OAuth paste, threads, views, idea columns, saved replies, with a TypeError/AttributeError safety net; 404 for missing channels; best-times no longer spins forever |
| `17c019b` | Outbound fetch guard (netguard) for media downloads, RSS feeds and webhooks: DNS answers and every redirect vetted, bodies capped; 400 for a non-text media URL |
| `317c46d`, `87b44fc` | MCP safety: destructive tools (delete, disconnect, empty queue) stop at a preview + `confirm_token` like public ones; approval-required tokens still confirm deletes |
| `412d3f3` | `mcp_tool_names` lists only what `tools/list` offers; an expired network login answers 409 `reconnect_channel`; 404 for a missing token |
| `dc6295a` | Registry: re-registering an action id replaces it (8 duplicate MCP tools were listed twice in `tools/list`, `/llms.txt` and the catalog) |
| `bf9e53c` | Mentions sync and YouTube playlists: an expired login flags the channel and answers 409 `reconnect_channel` instead of 502 |
| `b3fcf94` | 404 for missing ids: delete group / idea / media, post notes / revisions, target events |
| `ea1f3d1` | Demo seed: the YouTube copy gets a title (the seed stopped with `title_required`) |
| `14d6028`, `ac33c2d`, `2e5da92`, `a716131`, `b179969` | Audit script: per-route dropped-connection records, per-call MCP timeout, progress, `--skip-rest`, kill-switch tools last, host-process routes skipped |

## Run 2: `hba/integration` at `4e023fa` (8 Dec 2026, after merging #14-#17 and the docs branch)

Changes to the script before this run:

* **Offline guard.** Every child process (seed, server, MCP, CLI) starts with a generated `sitecustomize.py` that
  refuses DNS for non-local names and any socket connect to a non-loopback address. Refused attempts are written to
  a log and reported as `outbound_blocked`; none of them left the machine.
* A 502 whose message comes from that guard (the route caught the network error and answered cleanly) is reported as
  `upstream_offline`, not as a server error.

| | Count |
|---|---|
| REST routes audited | 273 |
| MCP tools audited | 221 |
| REST answers 5xx | **0** |
| MCP crashes / timeouts | **0** |
| MCP ok / needs confirmation / 4xx error | 130 / 37 / 48 |
| Clean 502 because the network was refused (`upstream_offline`) | 6 REST routes, 6 MCP tools |
| Outbound attempts refused by the guard | 37 (graph.instagram.com, open.tiktokapis.com, www.googleapis.com, example.com) |
| Server tracebacks in the log | 0 |

The 6 `upstream_offline` routes are the ones that must talk to the network for a demo channel:
`GET /api/channels/{cid}/account-info`, `/history`, `/insights`, `POST /api/channels/{cid}/mentions/sync`,
`/refresh-profile`, `/refresh-token` (and their MCP tools). Each answers 502 with a plain "Network error talking to
Instagram" message; missing ids still answer 404.

The 48 MCP 4xx answers are the expected refusals for synthetic arguments (unknown preset, missing AI / Unsplash key,
ids that do not exist, a video where an image is needed, "already sent").

## Run 3: `hba/integration` at `cfa5be9` (8 Dec 2026, after #19 db-schema, the integration fixes and the Unsplash / webhook netguard changes)

Same script and offline guard as run 2. Exit code 0.

| | Count |
|---|---|
| REST routes audited | 273 |
| MCP tools audited | 221 |
| REST answers 5xx | **0** |
| MCP crashes / timeouts | **0** |
| MCP ok / needs confirmation / 4xx error | 130 / 37 / 48 |
| Clean 502 because the network was refused (`upstream_offline`) | 6 REST routes, 6 MCP tools |
| Outbound attempts refused by the guard | 37 (example.com, graph.instagram.com, open.tiktokapis.com, www.googleapis.com) |
| Server tracebacks in the log | 0 |

Missing ids: 100 of the 114 routes with an id in the path answer 404. The other 14 answer before the id is looked up,
so nothing about the object is revealed:

* 403 because an agent token may not do it at all (human-only or session-only): `DELETE /api/account/sessions/{sid}`,
  `POST /api/targets/{tid}/approve`, `/reject`, `POST /api/team/invites/{uid}/resend`, `PATCH`/`DELETE
  /api/team/members/{uid}`, `POST /api/team/members/{uid}/reset-2fa`, `PATCH /api/webhooks/{wid}`;
* 400 / 422 because the audit's empty body fails validation first: `POST /api/comments/{cid}/reply`,
  `/api/inbox/{cid}/moderate`, `/api/notifications/{nid}/read` (the id must be an integer), `/api/posts/{post_id}/notes`,
  `/api/targets/{tid}/move`, `POST /api/posts/{post_id}/revisions/{rev}/restore` (422).

Wrong-typed bodies: 139 body routes; 107 answer 4xx (400 x57, 403 x24, 404 x18, 409 x5, 422 x2, 401 x1 for
`/api/auth/login`, which is a failed login, not a confirmation password) and 3 a clean `upstream_offline` 502. 29 answer
200: the audit sends one generic body (`ids`, `channel_ids`, `caption`, `items`, `text` with wrong types) and these
routes read none of those fields (for example `PATCH /api/channels/{cid}`, `PUT /api/settings`, the queue maintenance
routes, `POST /api/tunnel/stop`). They were not triaged one by one in this run.

Re-run: `python scripts/audit_mcp_api.py --out audit.json` (about 4 minutes; exits 1 on any 5xx or crash).
