# HuhbyteAI

**Free, open-source, self-hosted alternative to Buffer, Hootsuite, Later, Sprout Social and Linktree: schedule social posts to
Instagram, YouTube, X, TikTok and LinkedIn, run a link-in-bio page, and let AI agents (MCP) do the same. Not affiliated with any of them.**
Write once, schedule everywhere, answer comments, and read your insights from one small Python app with a React UI.
Everything the UI does is also available to agents through a REST API (OpenAPI), an MCP server, a CLI and `/llms.txt`.

No paid tiers, no feature gates, no limits beyond the networks' own. MIT licensed.

> **New: free social research.** The Research screen searches Reddit, TikTok and YouTube and reads video transcripts
> through [Monid's free social API](https://monid.ai/lp/free-social-api): **$0 a call, 50 calls an hour and 200 a day**, with
> your own free key. HuhbyteAI only calls the free endpoints and sends `maxCost: 0` on every call, so it never spends money.
> Guide: [docs/user/research.md](docs/user/research.md) · Blog: [huhbyteai.com/blog/free-social-api-research](https://huhbyteai.com/blog/free-social-api-research)

We're live on Product Hunt, check us out and tell us what you think: [HuhbyteAI on Product Hunt](https://www.producthunt.com/products/huhbyteai).

**Docs:** [huhbyteai.com/docs](https://huhbyteai.com/docs) (also built into the app, see [Docs](#docs)) · **Blog:** [huhbyteai.com/blog](https://huhbyteai.com/blog)

> ### Want the cloud version?
> **[Register your interest at huhbyteai.com](https://huhbyteai.com/#waitlist)** and let's build it together. Tell us what you would
> want it to do. Until then, enjoy the free version: everything in this repo is yours to run today.

**Follow the build:** [Instagram @huhbyte.ai](https://www.instagram.com/huhbyte.ai/) · LinkedIn [Ram](https://www.linkedin.com/in/ramprasad26/) and
[Laxman](https://www.linkedin.com/in/laxmanprasadsomaraju/) · [huhbyteai.com](https://huhbyteai.com)

Runs on your own machine or any server. It does not need any hosted service, account or domain of ours: your
data (SQLite + media) stays in one folder or Docker volume, and you connect networks with your own developer apps.

![Home: scorecard, what is up next and recent comments](docs/screenshots/home.webp)

| | |
|---|---|
| ![Publishing queue](docs/screenshots/queue.webp) **Queue** | ![Week calendar](docs/screenshots/calendar.webp) **Calendar** |
| ![Composer with live previews](docs/screenshots/composer.webp) **Composer** | ![Comment inbox](docs/screenshots/community.webp) **Community inbox** |
| ![Insights](docs/screenshots/insights.webp) **Insights** | ![Landing page](docs/screenshots/landing.webp) **Optional landing page** |

Contents: [Our story](#our-story) · [Cloud waitlist](#cloud-version-and-waitlist) · [Quick start](#quick-start) · [Exposure window](#before-you-put-it-on-the-internet-the-exposure-window) ·
[Connect networks](#connect-your-networks) · [Host it](#host-it-vps-home-server-flyio-railway-render) ·
[Features](#features) · [Agents and development](#agents-cli-and-development) · [Docs](#docs)

## Our story

We are twins, new to social media. We started [huhbyte.ai](https://www.instagram.com/huhbyte.ai/), a faceless channel on Instagram.
We had never edited a video before, and editing beat us, so we built HuhQueue Studio to do it.

Then came the bills. We love the social apps we used, and each one does its job well. But with that many subscriptions we ended up
with no money. So we put scheduling, a link-in-bio page and an inbox in one app and made it free: an open source Buffer, so nobody
has to pay to schedule.

We still have no followers. Maybe we are doing it wrong, so we let an agent handle it. That is why every button here is also an
API, an MCP tool and a terminal command.

Welcome to the HuhByte family. If you like it:

- **Follow** [huhbyte.ai on Instagram](https://www.instagram.com/huhbyte.ai/).
- **Connect** on LinkedIn with [Ram](https://www.linkedin.com/in/ramprasad26/) and [Laxman](https://www.linkedin.com/in/laxmanprasadsomaraju/).
- **Star** this repo, and [open an issue](https://github.com/dataanalystram/HuhbyteAI/issues) to tell us what you want or what broke.
- **Join** the [cloud waitlist](https://huhbyteai.com/#waitlist).

## Quick start

One command, either way:

```bash
git clone https://github.com/dataanalystram/HuhbyteAI && cd HuhbyteAI && docker compose up -d --build
```

```bash
git clone https://github.com/dataanalystram/HuhbyteAI && cd HuhbyteAI && make run
```

`make run` needs Python 3.10+ (no Node: the built UI is committed). It creates `.venv`, installs, copies `.env.example`
to `.env` and starts the app. No make? `python3 -m venv .venv && . .venv/bin/activate && pip install -e . && huhqueue serve`

On a Mac, clone outside folders that iCloud Drive syncs (Desktop and Documents, when "Desktop & Documents Folders" is
on). iCloud marks `.venv` as hidden, Python 3.13+ then skips the install's `.pth` file, and `huhqueue` stops with
`No module named 'huhqueue'`. Already there? Move the folder, delete `.venv` and run `make run` again.

Open **http://localhost:8787** and choose a password (that first account is the Owner). Data lives in `./data`
(or the `huhqueue-data` Docker volume); the encryption key for stored tokens is generated there on first run, so back
up that folder or volume.

Try it with no accounts: `make demo` adds a fake "Demo network" with sample posts.

## Before you put it on the internet: the exposure window

> **Set `HUHQ_ADMIN_PASSWORD` before anyone else can reach the server.** A brand-new install has no password. Until one
> exists, the *choose a password* page is open, and **whoever opens it first becomes the Owner**.

- On your own machine this doesn't matter: both `make run` and `docker compose up` listen on `127.0.0.1` only.
- On a server, put `HUHQ_ADMIN_PASSWORD=<a long random password>` in `.env` (or the platform's env) **before the first
  start**. The password then exists from the first second and the setup page is closed.
- Only after that, publish it: put https in front (Caddy, nginx, Cloudflare Tunnel) and set `HUHQ_COOKIE_SECURE=1`.
  `HUHQ_BIND=0.0.0.0` publishes the Docker port directly; only use it behind a firewall or an https proxy.
- A platform that gives the app a public URL by itself (Fly, Railway, Render) is public as soon as it starts, so the
  variable has to be set before the first deploy.
- Started without it on a public address? Stop the server, set the variable and start again with a fresh data folder
  if you don't recognise the Owner account.
- Turn on 2FA (**Settings → Security**). The login page is public on a public server.

## Connect your networks

Each network signs in through **your own developer app** (free). Create it, paste its ID and secret in
**Settings → App keys** (or in `.env`), then click **Connect** on the Channels page. The exact redirect URI to
register is shown next to each key form: it is `<the URL you opened HuhbyteAI on>/oauth/<network>/callback`.

| Network | Get keys at | Redirect URI on your machine | Notes |
|---|---|---|---|
| YouTube | [Google Cloud console](https://console.cloud.google.com/apis/credentials) (OAuth client, *Web application*) | `http://localhost:8787/oauth/youtube/callback` | Since 2 Nov 2026 uploads from unverified Google projects can be public ([Google](https://developers.google.com/youtube/data/revision_history)). |
| X | [developer.x.com](https://developer.x.com/en/portal/dashboard) (OAuth 2.0, *Web App*) | `http://127.0.0.1:8787/oauth/x/callback` (open HuhbyteAI on 127.0.0.1) | X rejects `localhost` callbacks. The X API is [pay-per-use](https://docs.x.com/x-api/getting-started/pricing), billed by X. |
| LinkedIn | [developer.linkedin.com](https://developer.linkedin.com/) | `http://localhost:8787/oauth/linkedin/callback` | Company pages need a second app (`LINKEDIN_PAGES_ENABLED=1`). |
| Instagram | [developers.facebook.com](https://developers.facebook.com/apps/) (Instagram API with Instagram Login) | needs https: `https://<public-url>/oauth/instagram/callback` | Instagram also downloads your media from that public URL. |
| TikTok | [developers.tiktok.com](https://developers.tiktok.com/) (Login Kit + Content Posting API) | needs https: `https://<public-url>/oauth/tiktok/callback` | Posts are private (`SELF_ONLY`) until TikTok audits your app. |

**Instagram and TikTok need a public https URL**, even on a laptop. Easiest: install
[cloudflared](https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/) or
[ngrok](https://ngrok.com/download) and click **Settings → Start tunnel** (not available inside the Docker image; there,
run `cloudflared tunnel --url http://localhost:8787` on the host and open HuhbyteAI on the printed https URL).
A cloudflared quick-tunnel URL changes on every start; ngrok's free static domain or your own domain (below) does not,
so you register the callback once. One developer app can hold both the localhost and the https callback.

Numbered, per-network steps: [docs/CONNECT_INTEGRATIONS.md](docs/CONNECT_INTEGRATIONS.md). Compliance callbacks and
details: [SETUP.md](SETUP.md).

## Host it (VPS, home server, Fly.io, Railway, Render)

Scheduled posts only go out while the app runs, so use an always-on host with a **persistent volume** at `/data`.

1. Run the Docker image (`docker compose up -d --build` on a VPS, or point Fly/Railway/Render at this repo's
   `Dockerfile`, mount a volume at `/data`, and expose port **8787**).
2. Put https in front of port 8787 (Caddy, nginx, Cloudflare Tunnel, or the platform's own https).
3. Set in `.env` / the platform's env: `HUHQ_PUBLIC_BASE_URL=https://your.domain`, `HUHQ_COOKIE_SECURE=1`, and
   `HUHQ_ADMIN_PASSWORD=<8+ chars>` (see [the exposure window](#before-you-put-it-on-the-internet-the-exposure-window);
   this must be set before the first start).
   The one public port answers the UI, API, OAuth callbacks and media links.
4. Register `https://your.domain/oauth/<network>/callback` in each developer app.

Every setting is an environment variable listed in [.env.example](.env.example). Run only one instance per data
volume (SQLite, one worker).

## Cloud version and waitlist

**The waitlist is at [huhbyteai.com/#waitlist](https://huhbyteai.com/#waitlist).** Two lists: HuhbyteAI in the cloud (hosted for you, no
server to run) and HuhQueue Studio as open source. Say what you would want it to do, and we can build it together.

![The waitlist form](docs/screenshots/waitlist.webp)

Your email goes to our own database, is used only to write to you about what you picked, and is deleted when you ask
([privacy](https://huhbyteai.com/privacy)). Signups are never stored in this repo, and **your own install sends nothing to us**.

The landing page is also in this repo, **off by default**: `/welcome` and `/waitlist` answer 404 unless you set `HUHQ_LANDING=1`. Then
your install keeps its own list, with emails and notes encrypted in its database and readable by its owner and admins only. How that
works: [docs/LANDING.md](docs/LANDING.md).

## Teams

One install is one workspace. The Owner invites teammates from **Settings → Team** with a role (admin, editor,
contributor, client, viewer) and optional per-channel access; contributors' posts go to approval. Invites work as
links; add SMTP settings in `.env` to email them. Optional TOTP 2FA per user.

## Agents, CLI and development

- Agents: `huhqueue token --name agent --scopes read,write` mints a token; `huhqueue mcp` is an MCP server
  (env `HUHQ_URL` + `HUHQ_API_TOKEN`); `huhqueue run <action>`; guides at `/agents` and `/llms.txt`.
- Tests: `make test` (backend unit tests). Browser tests: `CHROMIUM_PATH=/path/to/chromium pytest tests/e2e/test_ui.py`.
- UI: edit `web/src`, then `make web` (rebuilds `huhqueue/static/app`, which is committed).

## Features

**Publishing**
- Composer with preview-first side panel, multi-channel chips, per-channel captions, Instagram Post / Reel / Story /
  carousel, collaborators, first comment, AI-disclosure, templates, hashtag groups, alt text, format suggestions.
- Queue with posting slots, prioritise, drag-to-reorder, per-channel daily limits with a major-news override,
  "same story never twice on one channel" guard, retries, approvals for agent tokens.
- Calendar (list / week / month), undated-drafts tray, timezone-aware drag, shared filter bar (channels, type, status,
  tags, campaign, search, timezone) with saved views.
- Video end card ("Follow @handle") added by ffmpeg, PNG/WebP→JPEG for Instagram, 50/24h IG publish cap respected.
- Media library: uploads up to 1 GB per file (images, MP4/MOV/WebM video, PDF documents), bulk select and delete.
  Each network's own limits still apply (for example 8 MB images on Instagram, 500 MB video on LinkedIn).

**New in December 2026**
- Composer v2: shared draft with per-network previews and live character counters, link cards, emoji and hashtag
  tools, a preflight check before you schedule, schedule-many, and keyboard shortcuts.
- Community inbox v2 and Contacts: status, assignee and tags on conversations, spam, keyboard triage, and one contact
  record per person across channels.
- Notification center (bell) with read state and per-event preferences; tabs across the app.
- Library bulk select, bulk delete (with a trash) and ZIP download.
- Settings and Team: profile, roles with owner transfer, per-channel access matrix, bulk actions on members and tokens.
- Built-in Docs with screenshots (also served as Markdown for agents), an MCP + REST audit, and database hardening
  (constraints, indexes and migrations 0020-0022).
- Research: search Reddit, TikTok and YouTube and read video transcripts with your own free Monid key, then save
  what you find as an idea or open it in the composer. Free calls only (50 an hour, 200 a day, enforced in the app).

**Engagement and insights**
- Community inbox: Unanswered / Answered / Flagged / Assigned, commenter profiles with history across posts, saved
  replies, assign, flag, done.
- Insights: KPIs, posts by day, top posts, CSV export of every post in the range; per-channel account insights and
  history grid.

**Agents and automation**
- One action registry that generates the REST actions endpoint, MCP tools, ⌘K entries, the CLI and `/llms.txt`.
- Bring your own AI model (Settings › AI model): NVIDIA NIM, Google Gemini, Groq, OpenRouter, Ollama, OpenAI, Anthropic
  or any OpenAI-compatible URL (LM Studio, vLLM). Key stored encrypted, test connection, model picker, thinking models
  supported. It powers the composer AI writer, post ideas, alt text, comment themes, reply suggestions and the command bar.
  Headless setup with `HUHQ_AI_*` in `.env` or `huhqueue ai set`; agents get `ai_status` / `ai_write` but never the key.
- Natural-language command bar ("schedule the launch reel for Friday 7pm on Instagram") with a confirm step
  for public or destructive actions, and a deterministic fallback parser when no AI model is set.
- Scoped API tokens (scopes, tool allow-list, rate limit, require-approval), audit log of every token and UI action.

## Connectors

Each network is one file in `huhqueue/connectors/` that implements the contract in `base.py`. Third-party packages can
register more through the `huhqueue.connectors` entry-point group. Facebook Pages, Threads and Bluesky are not built yet.

## Docs

The full guides live at **[huhbyteai.com/docs](https://huhbyteai.com/docs)**. The same pages ship inside every install
(**Docs** in the sidebar, `/docs/<page>.md` for agents, and `/llms-full.txt`), and render here on GitHub:

- [Getting started](docs/user/getting-started.md): install, first password, first post.
- [Connecting networks](docs/user/connecting-networks.md): Instagram, YouTube, X, TikTok and LinkedIn, step by step, with costs and common errors.
- [Composer](docs/user/composer.md): writing, previews, threads, scheduling.
- [Link in bio](docs/user/link-in-bio.md): the Linktree-style page.
- [Teams](docs/user/teams.md): roles, invites, per-channel access.
- [Integrations](docs/user/integrations.md): AI models, email (SMTP), webhooks, Unsplash.
- [Research](docs/user/research.md): search Reddit, TikTok and YouTube and read transcripts with Monid's free social API ($0 a call, 50 an hour, 200 a day).
- [API](docs/user/api.md): REST API and tokens.
- [MCP](docs/user/mcp.md): let Claude Desktop, Cursor or Claude Code run your queue, safely.
- [Bring more tools to your agent](docs/user/agent-tools.md): run HuhbyteAI's MCP server next to Composio or treg in Claude, Cursor or Claude Code (no built-in integration; not affiliated).
- [CLI](docs/user/cli.md): the `huhqueue` command (also installed as `huhbyte`).
- [Self-hosting](docs/user/self-hosting.md): Docker, VPS, home server, https, backups.
- [FAQ](docs/user/faq.md).

Reference:

- [docs/MCP_TOOLS.md](docs/MCP_TOOLS.md): every MCP tool and REST action, generated from the action registry.
- [docs/AUDIT_MCP_API_2026-12.md](docs/AUDIT_MCP_API_2026-12.md): the December 2026 MCP + API audit and what it fixed.
- [docs/SETTINGS_TEAM.md](docs/SETTINGS_TEAM.md): what each Settings and Team control does, and its API.
- [docs/DATABASE.md](docs/DATABASE.md): the schema, constraints, indexes and migrations.
- [docs/CONNECT_INTEGRATIONS.md](docs/CONNECT_INTEGRATIONS.md): developer-app setup per network, and importing a Buffer CSV.
- [SETUP.md](SETUP.md): developer apps, redirect URIs, Meta compliance callbacks, hosting.
- [docs/INSTAGRAM_WEBHOOKS.md](docs/INSTAGRAM_WEBHOOKS.md): instant comment sync from Instagram.
- [docs/LANDING.md](docs/LANDING.md): the optional landing page and its waitlist.
- [.env.example](.env.example): every setting.

Blog: [huhbyteai.com/blog](https://huhbyteai.com/blog).

## Open-source credits

HuhbyteAI's UI is built on these projects. Thank you to their authors.

| Project | Used for | Licence |
|---|---|---|
| [React](https://react.dev) | UI library | MIT |
| [Vite](https://vite.dev) | Build tool | MIT |
| [Tailwind CSS](https://tailwindcss.com) | Styling | MIT |
| [Motion](https://motion.dev) (formerly Framer Motion) | Animations | MIT |
| [lucide](https://lucide.dev) (`lucide-react`) | Icons | ISC |
| [clsx](https://github.com/lukeed/clsx) | Class names | MIT |
| [tailwind-merge](https://github.com/dcastil/tailwind-merge) | Class merging | MIT |
| [shadcn/ui](https://ui.shadcn.com) conventions | Theme tokens and component patterns (no code copied as a dependency) | MIT |
| [React Bits](https://reactbits.dev)-inspired components | e.g. `CircularText`; written as our own code, inspired by React Bits' ideas | own code (React Bits is MIT + Commons Clause) |

Backend: [FastAPI](https://fastapi.tiangolo.com) (MIT), [SQLAlchemy](https://www.sqlalchemy.org) (MIT),
[httpx](https://www.python-httpx.org) (BSD-3), [Pillow](https://python-pillow.org) (MIT-CMU),
[cryptography](https://cryptography.io) (Apache-2.0 / BSD), [Uvicorn](https://www.uvicorn.org) (BSD-3),
[Playwright](https://playwright.dev) for tests (Apache-2.0).

## Licence

MIT, see [LICENSE](LICENSE).
