# REST API

> **What HuhbyteAI is:** HuhbyteAI is a free, open-source (MIT) and self-hosted alternative to Buffer and Linktree. It schedules posts to Instagram, YouTube, X, TikTok and LinkedIn, collects comments in one inbox, shows insights and runs a link-in-bio page. Everything you can click is also available to AI agents and scripts through a REST API, an MCP server and a command line. It runs on your own computer or server, so your accounts and data stay with you. (The software package and command are called `huhqueue`.)

Everything you can click in HuhbyteAI is also an HTTP call. This guide shows how to get a token, make your first call, and run any action safely. You don't need to be a developer to follow it: if you can paste a command into a terminal, you can use the API.

## What you'll need

> [!NOTE] What you'll need
> - HuhbyteAI running (see [Getting started](getting-started.md)). The examples use `http://localhost:8787`; use your own address if it's different.
> - A terminal with `curl` (built into macOS, Linux and Windows 10+).
> - About 5 minutes.

**Free or paid:** free. The API is part of HuhbyteAI, with no plan, no key from us and no usage fee.

## Step 1: Create a token

A token is a password for scripts and agents. Each one has its own permissions, so you can give a script only what it needs and remove it at any time.

1. Go to **Settings → API & MCP agents**.
2. Under **Create a scoped token**, give it a name you'll recognise later (for example `zapier` or `my-script`).
3. Tick the **scopes** it needs:

   | Scope | What it allows |
   |---|---|
   | `read` | See channels, posts, media, analytics and comments |
   | `write` | Create drafts, upload media, edit ideas |
   | `publish` | Schedule and publish posts (still held for approval if the token requires it) |
   | `comments` | Reply to and resolve comments |
   | `admin` | Connect channels, change settings, manage tokens |

4. Leave **Require approval** on unless you trust the script fully: its posts then wait in **Publish → Approvals** for a person.
5. Optional limits: posts per day, actions per day, which channels it may touch, and an expiry date.
6. Click **Create token** and copy the token (it starts with `hq_`). **It is shown only once.**

![Settings, API & MCP agents: the kill switch, the Create a scoped token form with name, rate limit, scopes and the MCP tools it may call](img/settings-api.webp)

From a terminal on the same machine you can do the same with `huhqueue token --name my-script --scopes read,write`.

> [!WARNING] Keep tokens secret
> Anyone with the token can do what its scopes allow. Don't paste it into public places, screenshots or shared documents. If one leaks, delete it in **Settings → API & MCP agents** and make a new one.

## Step 2: Make your first call

Send the token in the `Authorization` header:

```bash
curl -H "Authorization: Bearer hq_your_token_here" http://localhost:8787/api/channels
```

You should see a list of your channels in JSON. An empty list `[]` just means no channels are connected yet.

## Step 3: Run any action

Every feature is an **action** with an id such as `post.schedule` or `comment.reply`. You can call the route directly, or use one door that runs any of them:

```bash
curl -X POST http://localhost:8787/api/actions/post.create_draft:run \
  -H "Authorization: Bearer hq_your_token_here" \
  -H "Content-Type: application/json" \
  -d '{"input": {"channel_ids": ["all"], "caption": "Hello from the API"}}'
```

The answer always has a `status`:

| `status` | What it means |
|---|---|
| `done` | It worked; the result is in `output` |
| `needs_confirmation` | Nothing happened yet. Send the same call again with the `confirm_token` it gave you (valid for 10 minutes) |
| `pending_approval` | Saved, and waiting for a person to approve it in **Publish → Approvals** |
| `error` | It didn't work; `message` says why |

Useful extras in the body: `"dry_run": true` shows what would happen without doing it, and `"idempotency_key": "any-unique-text"` makes a retry safe (the same key never runs twice).

## Find every action

- **Swagger:** open <http://localhost:8787/api/docs> while signed in to try every route in your browser.
- **The list:** `GET /api/actions` returns every action your token can use, with its input fields.
- **For AI tools:** `/openapi.json`, `/llms.txt` and `/llms-full.txt` describe the API in machine-readable form.
- The full table is below and in [docs/MCP_TOOLS.md](../MCP_TOOLS.md).

<!-- huhq:rest-actions -->

## Errors you might see

| Code | What it means | What to do |
|---|---|---|
| `400` | A field is missing or has the wrong type | Read `detail`; it names the field |
| `401` | No token, a wrong token, or an expired token | Check the header; make a new token if it expired |
| `403` | The token's scopes or channel list don't allow this | Add the scope, or use another token |
| `404` | That id doesn't exist (or isn't yours to see) | Check the id with a list call |
| `409` with `code: reconnect_channel` | The network no longer accepts this channel's login | Open **Channels**, click **Reconnect** on that channel |
| `423` | Agents are paused (the kill switch is on) | A person clicks **Resume agents** in **Settings → API & MCP agents** |
| `429` | Too many requests | Wait the seconds in `Retry-After`; raise the token's rate if you need to |
| `502` | The social network itself failed | Try again later; the post isn't lost |

## Technical details

- Tokens are stored hashed; HuhbyteAI can't show one again after you create it. Every API call is written to the audit log (the **Audit log** at the bottom of **Settings → API & MCP agents**).
- Default rate: 60 requests per minute per token (`rate_per_min`). Lists that take ids accept up to 500 at a time.
- The UI uses the same API with a session cookie and a CSRF header; scripts should always use a token.
- Manage tokens over the API too: `GET/POST /api/tokens`, `PATCH/DELETE /api/tokens/{id}` (scope `admin`).
- Prefer a command line or an AI agent? See [Command line](cli.md) and [MCP (AI agents)](mcp.md).
