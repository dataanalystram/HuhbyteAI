# Getting started

> **What HuhbyteAI is:** HuhbyteAI is a free, open-source (MIT) and self-hosted alternative to Buffer and Linktree. It schedules posts to Instagram, YouTube, X, TikTok and LinkedIn, collects comments in one inbox, shows insights and runs a link-in-bio page. Everything you can click is also available to AI agents and scripts through a REST API, an MCP server and a command line. It runs on your own computer or server, so your accounts and data stay with you. (The software package and command are called `huhqueue`.)

This guide takes you from nothing to your first scheduled post in about 15 minutes.

![The HuhbyteAI Home page: a scorecard of posts this week, the next posts in the queue and recent comments, with the sidebar on the left](img/home.webp)

## What you'll need

> [!NOTE] What you'll need
> - A computer that stays on while posts go out (a laptop is fine for trying it; use a small server or a home machine for daily use).
> - **Docker Desktop** (easiest) or **Python 3.10 or newer**.
> - About 15 minutes.
> - For your first real channel: an account on that network and its free developer app. [Connecting networks](connecting-networks.md) walks you through each one.

## Step 1: Install

Pick **one** of the two ways.

### Option A: Docker (recommended)

1. Install Docker Desktop from <https://www.docker.com/products/docker-desktop/> and open it.
2. Download HuhbyteAI. Open a terminal (Terminal on macOS, PowerShell on Windows) and run:
   ```bash
   git clone https://github.com/dataanalystram/HuhbyteAI.git
   cd HuhbyteAI
   docker compose up -d
   ```
3. Wait about a minute, then open <http://localhost:8787> in your browser.

Your posts, media and settings are kept in a Docker volume, so they survive restarts and upgrades.

### Option B: Python

1. Install Python 3.10 or newer from <https://www.python.org/downloads/>.
2. In a terminal, run:
   ```bash
   git clone https://github.com/dataanalystram/HuhbyteAI.git
   cd HuhbyteAI
   python -m venv .venv
   . .venv/bin/activate          # Windows: .venv\Scripts\activate
   pip install -r requirements.txt
   python -m huhqueue serve
   ```
3. Open <http://localhost:8787>. Keep the terminal open: closing it stops HuhbyteAI.

> [!TIP] Just want to look around first?
> Run `HUHQ_ENABLE_FAKE=1 python scripts/demo_seed.py` before `serve`. It fills the app with demo channels, posts and comments on a pretend network, so nothing is ever posted anywhere.

## Step 2: Create your password

The first time you open HuhbyteAI it asks you to set a password (at least 8 characters). This makes you the **Owner**. Write the password down somewhere safe: it protects every account you connect.

## Step 3: Connect your first channel

1. In the sidebar, click **Connect channel** (or the **+** next to *Channels*).
2. Pick a network, for example **LinkedIn**, which needs no review and is the quickest to set up.
3. HuhbyteAI asks for that network's **app keys** (an ID and a secret). Follow the numbered steps for that network in [Connecting networks](connecting-networks.md), paste the keys and click **Save keys**.
4. Click **Continue**, sign in on the network's own page and click **Allow**.

![The Connect a channel page with a card for each network and its status](img/channels.webp)

Your channel now appears in the sidebar with its picture. Nothing is posted while you connect.

## Step 4: Schedule your first post

1. Click **Create post** at the top of the sidebar (or press **C**).
2. Pick your channel, type your text and add an image or video if you like.
3. Check the preview on the right. Red notes mean the network would refuse the post; fix them first.
4. Choose when it goes out:
   - **Add to queue**: the next free posting time (you can change the times per channel).
   - **Schedule**: a date and time you pick.
   - **Publish now**: right away.
   - **Save draft**: nothing goes out.
5. Click the button. Your post appears in **Publish** and on the **Calendar**.

![The composer with a caption, an image, the network preview on the right and the scheduling buttons at the bottom](img/composer.webp)

## Step 5: Keep it running

HuhbyteAI posts only while it is running. For daily use:

- **Docker**: it restarts on its own after a reboot (`restart: unless-stopped`).
- **Always-on server**: see [Self-hosting & security](self-hosting.md).
- Networks need a **public https address** to fetch your images and videos and to send you back after you sign in. On your own computer, turn on the free tunnel in **Settings → Public media URL**. Details in [Other integrations](integrations.md#cloudflare-tunnel).

## Where to next

- [Composer guide](composer.md): threads, carousels, first comments, per-network tweaks.
- [Link in bio](link-in-bio.md): your own Linktree-style page.
- [Teams & roles](teams.md): invite people and approve their posts.
- [MCP (AI agents)](mcp.md): let Claude or Cursor run your queue, safely.

## Technical details

- Two servers start from one process: the app and REST API on `HUHQ_HOST:HUHQ_PORT` (default `127.0.0.1:8787`) and a small public **edge** server on `HUHQ_PUBLIC_PORT` (default `8788`) that serves only media files (by unguessable token), OAuth callbacks, short links and bio pages. Expose only the edge port.
- Data lives in `HUHQ_DATA_DIR` (default `./data`; `/data` in Docker): a SQLite database plus a `media/` folder.
- Every setting can come from a `.env` file; copy `.env.example` and fill in what you need. App keys pasted in **Settings → App keys** win over `.env`.
- Health check: `GET /api/health`. Interactive API docs: `/api/docs`.
