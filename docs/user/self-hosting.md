# Self-hosting & security

> **What HuhbyteAI is:** HuhbyteAI is a free, open-source (MIT) and self-hosted alternative to Buffer and Linktree. It schedules posts to Instagram, YouTube, X, TikTok and LinkedIn, collects comments in one inbox, shows insights and runs a link-in-bio page. Everything you can click is also available to AI agents and scripts through a REST API, an MCP server and a command line. It runs on your own computer or server, so your accounts and data stay with you. (The software package and command are called `huhqueue`.)

HuhbyteAI runs wherever you put it: your laptop, a computer at home, or a small server. This guide helps you pick a place, keep it running, back it up and keep it safe.

## What you'll need

> [!NOTE] What you'll need
> - HuhbyteAI installed (see [Getting started](getting-started.md)).
> - For daily use: a machine that stays on, with Docker or Python 3.10+. 1 CPU and 1 GB of memory is enough for a few channels.
> - For networks that fetch your media (Instagram and TikTok): a public **https** address. The free Cloudflare tunnel gives you one.

**Free or paid:** HuhbyteAI is free and always will be. The only cost is the machine you run it on, and that can be one you already own.

## Choose where to run it

| Where | Good for | Watch out for |
|---|---|---|
| Your laptop | Trying it out | Posts only go out while it's awake and running |
| A home computer or Raspberry Pi-class box that stays on | Daily use at no cost | Use the free tunnel for a public address |
| A small server (VPS) | Always on, its own address | Keep the system updated; put https in front |

## Keep it running

- **Docker:** `docker compose up -d` restarts HuhbyteAI after a crash or reboot (`restart: unless-stopped`). See the logs with `docker compose logs -f`.
- **Python:** run `huhqueue serve` under a service manager (systemd on Linux, `launchd` on macOS) or inside `tmux` so it keeps going after you close the terminal.
- Missed posts aren't lost: if HuhbyteAI was off at a post's time, it catches up when it starts again. Posts missed by more than 6 hours are put back in the queue or flagged for you instead of going out late.
- Health check: `GET /api/health` answers `200` when everything is fine.

## A public address (https)

Instagram and TikTok download your images and videos from a link, and every network sends you back to HuhbyteAI after you sign in. Both need a public https address.

1. **Easiest (free):** **Settings → Public media URL → Start tunnel**. HuhbyteAI starts a free Cloudflare quick tunnel and uses its address. See [Other integrations](integrations.md#cloudflare-tunnel).
2. **Your own domain:** put a reverse proxy with https (Caddy, nginx or Cloudflare Tunnel) in front of port `8787`, set `HUHQ_COOKIE_SECURE=1`, and sign in once on that address. Pin it with `HUHQ_PUBLIC_BASE_URL=https://your.domain` if you like.

![Settings, Public media URL: the current public address, the free Cloudflare and ngrok tunnel buttons and a field for your own domain](img/public-url.webp)

> [!WARNING] Expose only what's needed
> The app itself (port `8787`) is protected by your password, but keep it private when you can. The small **edge** server (port `8788`) only serves media by unguessable links, sign-in callbacks, short links and bio pages, and is the safe one to expose. When you put `8787` on the internet, use a strong password and turn on two-factor sign-in.

## Back up your data

Everything lives in one folder: `HUHQ_DATA_DIR` (`./data` with Python, the `huhqueue-data` volume with Docker). It holds the database, your media and `secret.key`, the key that encrypts your network logins.

- **Back it up regularly**, for example with a nightly copy to another disk. With Docker:
  ```bash
  docker run --rm -v huhqueue-data:/data -v "$PWD":/backup alpine tar czf /backup/huhbyteai-backup.tgz -C /data .
  ```
- **Keep `secret.key` (or `HUHQ_SECRET_KEY`) with the backup.** Without it, saved network logins can't be read and every channel needs reconnecting.
- Store backups somewhere private: they contain your login tokens (encrypted) and your content.

## Upgrade

- **Docker:** `git pull` in the folder you cloned, then `docker compose up -d --build`. Your data volume stays.
- **Python:** `git pull`, `pip install -r requirements.txt`, then restart `huhqueue serve`.
- Database changes run automatically on start. Back up first, just in case.

## Security checklist

- [ ] A long, unique password for the Owner account (set on first visit, or `huhqueue passwd`).
- [ ] Two-factor sign-in for everyone: **Settings → Security**.
- [ ] https in front of anything public, with `HUHQ_COOKIE_SECURE=1`.
- [ ] `HUHQ_SECRET_KEY` set (or the generated `secret.key` backed up).
- [ ] API tokens with only the scopes they need, approval on, and an expiry for agents ([REST API](api.md)).
- [ ] `.env` never committed or shared. It holds your keys.
- [ ] Backups tested: restore one to a spare folder once.

## What HuhbyteAI does to protect you

- Network logins and saved app keys are **encrypted at rest**; API tokens are stored **hashed**; passwords use scrypt.
- Every outbound request to a link you give it (media from a URL, RSS, webhooks, link previews) goes through a guard that refuses private, local and cloud-metadata addresses and follows no hidden redirects, so a link can't be used to reach your own network.
- Sign-in has rate limits, sessions are signed, and every change is protected against cross-site requests.
- Agents get scoped tokens, a confirmation step before anything public or destructive, an approval queue, daily caps, an audit log and a kill switch ([MCP](mcp.md)).
- The docs pages that are public (`/docs/*.md`) contain no data from your instance.

## Technical details

- One process starts the app + REST API (`HUHQ_HOST:HUHQ_PORT`, default `127.0.0.1:8787`), the edge (`HUHQ_PUBLIC_PORT`, default `8788`) and the publishing worker. `huhqueue serve --no-worker` plus `huhqueue worker` splits them.
- Storage is SQLite in WAL mode; migrations are forward-only and tracked in `schema_migrations`.
- Every setting is an environment variable starting with `HUHQ_`; see `.env.example` in the repository: <https://github.com/dataanalystram/HuhbyteAI>.
- Found a security problem? Please report it privately through the repository's security advisories rather than a public issue.
