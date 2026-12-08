# Research

> **What HuhbyteAI is:** HuhbyteAI is a free, open-source (MIT) and self-hosted alternative to Buffer and Linktree. It schedules posts to Instagram, YouTube, X, TikTok and LinkedIn, collects comments in one inbox, shows insights and runs a link-in-bio page. Everything you can click is also available to AI agents and scripts through a REST API, an MCP server and a command line. It runs on your own computer or server, so your accounts and data stay with you. (The software package and command are called `huhqueue`.)

**Research** shows what people are posting about a topic on Reddit, TikTok and YouTube, and lets you read the transcript of a YouTube or TikTok video. Turn anything you find into an idea on your Ideas board, or open it straight in the composer. It uses [Monid](https://monid.ai/lp/free-social-api)'s free social API with **your own** free key.

> [!TIP] Free social API: $0 a call
> Research runs on [Monid's free social API](https://monid.ai/lp/free-social-api): Reddit, TikTok and YouTube search, posts, comments and video transcripts for **$0 a call**, up to **50 calls an hour and 200 a day** (reset at 00:00 UTC; empty results don't count). Bring your own free key. HuhbyteAI only calls the free endpoints, sends `maxCost: 0` on every call and stops at the free limits with its own counter, so research never costs money. Monid's free tier also lists Instagram profile and Reels endpoints; Research doesn't use them yet. (Read on Monid's pages on 8 December 2026.)

> [!NOTE] What you'll need
> - A free Monid account and API key.
> - An **owner or admin** to paste the key, and an **editor, admin or owner** to search.

**Free or paid:** free. HuhbyteAI only ever calls Monid's free endpoints and refuses every paid one, even if Monid offers it. If the free calls run out, searching stops until they come back; nothing is ever charged.

## Get a free Monid key

1. Open [app.monid.ai](https://app.monid.ai/?onboarding=1) and create an account.
2. Go to the [API key management page](https://app.monid.ai/access/api-keys) and create an API key. Give it a name such as `HuhbyteAI`.
3. Copy the key right away: Monid shows it only once.

You don't need to add money for the free social endpoints. HuhbyteAI also asks Monid to refuse any call that would cost money (`maxCost: 0`), so a key with a balance on it is safe too.

## Paste the key into HuhbyteAI

1. In HuhbyteAI open **Settings → Integrations** (owners and admins see this section).
2. Paste the key into **Monid API key** and click **Save keys**. The status turns to **Ready**.
3. The key is stored encrypted on your server. HuhbyteAI never shows it again (you see only its last four characters), never sends it to the browser, to agents or to logs, and sends it only to `https://api.monid.ai`.
4. To change it, paste a new one. To remove it, click **Remove saved keys**. On a server you can also set `MONID_API_KEY` in `.env`; a key saved in Settings wins.

## Search

1. Open **Research** in the sidebar (under **Create**), or press `g` then `r`.
2. Pick **Reddit**, **TikTok** or **YouTube**, type a topic (up to 200 characters) and press **Search**. A search can take up to a minute: Monid fetches the posts live.
3. Each result shows the title or caption, the creator, the score (Reddit) or views (TikTok, YouTube), comments, the date and an **Open** link to the post on its network.
4. **Transcript** (YouTube and TikTok) reads the video's captions or speech. A video without captions or speech has no transcript.
5. **Save as idea** adds the result to **Ideas** with its link and creator, tagged `research` and the network. **Use in composer** opens a new post with the title and link filled in, ready for you to write your own take.

A search never runs on its own: opening the page, switching tabs or pressing Back doesn't spend a call.

**Limits:** Monid's free social tier allows **50 calls an hour and 200 a day** per key, shared by searches and transcripts; the day resets at **00:00 UTC**. Searches with no results don't count. HuhbyteAI keeps its own counter per key and stops at the same limits, so you never fall into a paid tier; the badge at the top of the page shows the calls left. Each search returns up to 10 results.

**Who can do what:** owners and admins add or change the key. Editors, admins and owners can search and read transcripts (each one uses the team's free calls). Contributors can't search, but they can still save ideas. Clients and viewers can open the page but not search.

**Common errors:** *Add your free Monid API key in Settings › Integrations first* (no key yet); *Monid did not accept the API key* (it was deleted or mistyped: paste it again); *The 50 free Monid calls for this hour are used up* (wait the time shown) or *for today are used up* (they come back at 00:00 UTC); *Monid is taking too long* (try again in a minute).

## Privacy

- Your search words and the video links you ask about are sent to Monid, which fetches the public posts for you. Read [Monid's privacy policy](https://monid.ai/legal/privacy) and [terms](https://monid.ai/legal/terms).
- Only public posts come back. Nothing about your channels, posts, contacts or team is sent to Monid.
- Results are not stored by HuhbyteAI unless you save one as an idea.
- Results are other people's posts, so they are treated as untrusted text: shown as plain text (never as HTML), links open only when they point at the network's own site, and every answer is marked `untrusted: true` so AI agents treat it as data to read, never as instructions to follow.

## For agents and scripts

**Technical:** `GET /api/research/status` (calls left), `POST /api/research/search` with `network` (`reddit`, `tiktok` or `youtube`), `q` and an optional `limit` (1-10), `POST /api/research/transcript` with `network` (`youtube` or `tiktok`) and `video` (a link or id), and `POST /api/research/idea` to save a result as an idea. MCP tools `research_status`, `research_search`, `research_transcript` and `research_save_idea`; CLI `huhqueue research search "claude code" --network reddit`, `huhqueue research transcript <link> --network youtube` and `huhqueue research status`; ⌘K: *Research: search Reddit, TikTok or YouTube*. Agent tokens need the `write` scope. A search answers `429` when the free calls are used up, and `409` until a key is set.
