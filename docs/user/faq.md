# FAQ

> **What HuhbyteAI is:** HuhbyteAI is a free, open-source (MIT) and self-hosted alternative to Buffer and Linktree. It schedules posts to Instagram, YouTube, X, TikTok and LinkedIn, collects comments in one inbox, shows insights and runs a link-in-bio page. Everything you can click is also available to AI agents and scripts through a REST API, an MCP server and a command line. It runs on your own computer or server, so your accounts and data stay with you. (The software package and command are called `huhqueue`.)

Short answers to the questions people ask most. Can't find yours? Search these docs with the box at the top, or open an issue at <https://github.com/dataanalystram/HuhbyteAI/issues>.

![The Docs section in HuhbyteAI: the list of guides on the left, the page in the middle and its table of contents on the right](img/docs.webp)

## Is it really free?

Yes. HuhbyteAI is open source under the MIT licence: no plans, no seats, no limits on channels or posts, and we never charge you. You run it on your own machine. Some networks have their own rules (for example X's API is pay-per-use on X's side, see below), and your own AI model may have its own costs, but HuhbyteAI itself costs nothing.

## Do I need to know how to code?

No. If you can copy a command into a terminal you can install it with Docker in about 15 minutes ([Getting started](getting-started.md)). After that everything happens in your browser.

## Which networks does it support?

Instagram, YouTube, X, TikTok and LinkedIn. Each needs a free developer app on that network's side; [Connecting networks](connecting-networks.md) walks you through every one.

## Does X (Twitter) cost money?

X's API is pay-per-use, billed by X: roughly **$0.015 per post**, and about **$0.20 for a post with a link**, according to X's own pricing page as of December 2026 (<https://docs.x.com/x-api/getting-started/pricing>; check <https://developer.x.com> for current prices). You pay X directly for credits in your developer account. HuhbyteAI never charges anything and adds no fee.

## Where is my data?

On the machine you run HuhbyteAI on, in one folder (`./data`, or the Docker volume). Nothing is sent to us. Posts go straight from your machine to the networks you connected. See [Self-hosting & security](self-hosting.md).

## Can I move from Buffer?

Yes. Export your posts as CSV (or use Buffer's bulk-upload template) and import them in **Growth → CSV import** or a channel's **Bulk upload**. See [Other integrations](integrations.md#import-from-buffer).

## My computer was off. Did I miss my posts?

No post is lost. When HuhbyteAI starts again it catches up. Posts that were due more than 6 hours ago are put back in the queue or flagged for you, so nothing goes out embarrassingly late. For daily use, run it on a machine that stays on.

## Why does Instagram say it can't download my image?

Instagram fetches media from a public https link. On a home computer, turn on the free tunnel in **Settings → Public media URL**, then click **Retry** on the post. See [Other integrations](integrations.md#cloudflare-tunnel).

## A channel says "reconnect". What happened?

The network logged HuhbyteAI out of that account (you changed your password, removed the app, or the login expired). Open **Channels** and click **Reconnect** on it. Your scheduled posts stay where they are and go out once it's connected again.

## Can my team use it?

Yes, with as many people as you like. Give each one a role and choose which channels they can touch; contributors' posts wait for approval. See [Teams & roles](teams.md).

## Can an AI agent post for me? Is that safe?

Yes, through MCP (Claude Desktop, Cursor, Claude Code) or the REST API. Agents get their own tokens with limited permissions. Anything public or destructive needs your confirmation first, posts can wait for your approval, and one click pauses every agent. See [MCP (AI agents)](mcp.md).

## Does it use AI on my content?

Only if you set it up. AI features use **your** model and key (or a free local model with Ollama), and nothing is sent anywhere until you do. See [Other integrations](integrations.md#your-own-ai-model).

## Can I have a link-in-bio page?

Yes, a Linktree-style page with your links, socials and theme, at your own address. See [Link in bio](link-in-bio.md).

## Is HuhbyteAI the same as "huhqueue"?

Yes. HuhbyteAI is the product; `huhqueue` is the name of the software package and the command you type (`huhbyte` works too). Settings that start with `HUHQ_` belong to it.

## How do I update?

`git pull`, then `docker compose up -d --build` (Docker) or `pip install -r requirements.txt` and a restart (Python). Your data stays. Back up first. See [Self-hosting & security](self-hosting.md#upgrade).

## I forgot my password.

On the machine running HuhbyteAI, run `huhqueue passwd` (in Docker: `docker compose exec huhqueue huhqueue passwd`) and set a new one.

## Where can I read the source or report a bug?

<https://github.com/dataanalystram/HuhbyteAI>. Bugs and ideas go in Issues; security problems, please report privately through the repository's security advisories.

## How big can an upload be?

Up to **1 GB per file** in the media library, and images up to 100 megapixels. Each network then applies its own limits when the post goes out, and HuhbyteAI checks them before it tries: Instagram images up to 8 MB, X images up to 5 MB and GIFs up to 15 MB, LinkedIn images up to 10 MB, documents up to 100 MB and videos up to 500 MB. Big YouTube and TikTok videos are sent in chunks (YouTube's resumable upload).
