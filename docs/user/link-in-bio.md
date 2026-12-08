# Link in bio

> **What HuhbyteAI is:** HuhbyteAI is a free, open-source (MIT) and self-hosted alternative to Buffer and Linktree. It schedules posts to Instagram, YouTube, X, TikTok and LinkedIn, collects comments in one inbox, shows insights and runs a link-in-bio page. Everything you can click is also available to AI agents and scripts through a REST API, an MCP server and a command line. It runs on your own computer or server, so your accounts and data stay with you. (The software package and command are called `huhqueue`.)

Build a Linktree-style page with all your links, your socials and an email signup, then put its address in your Instagram or TikTok bio. Free, no limits on links, with click analytics.

![The link-in-bio editor: the list of blocks on the left, a live phone preview on the right](img/bio-editor.webp)

## What you'll need

> [!NOTE] What you'll need
> - A public address for HuhbyteAI so visitors can open the page (the tunnel in **Settings → Public media URL**, your own domain, or a hosted install). See [Self-hosting & security](self-hosting.md).
> - Your links. A profile picture is nice to have.

## Create your page

1. Go to **Growth → Link in bio** and click **Create page**. Pick a short address (the *slug*), for example `huhbyte`.
2. On the **Links** tab, click **Add** and choose a block:
   - **Link**: a button with a title and URL (optionally a thumbnail, a schedule, or *Spotlight* to make it stand out).
   - **Social link**: a brand button (93 brands with their colours and icons).
   - **Header**, **Text**, **Divider line**, **Image**.
   - **Embed**: a YouTube video or Spotify track.
   - **Email signup**: collect subscribers (tick *Ask for a name too* if you like).
   - **Contact card**: visitors download your details as a vCard.
   - **Latest posts**: a grid of your recent posts.
3. Drag blocks to reorder them. The preview on the right updates as you type; changes save on their own.
4. On the **Design** tab pick a theme (light, dark, auto, or the lavender, night and lilac presets), an accent colour and the button shape and style. **Shuffle** tries a random look; a **Design draft** lets you try changes before they go live.
5. On the **Settings** tab set the page title and description for search engines and link previews, the share image, and optionally a **Custom domain**.
6. Click **Share your page**: copy the link or download the **QR code**.

## See what people click

The **Analytics** tab shows all-time and recent clicks, **Clicks per link**, **Top sources** (where visitors came from), **Devices**, and email **Subscribers** (export them as CSV). Every button goes through a short tracked link, so this works without any third-party tracker or cookie banner.

## Use your own domain

1. In **Settings → Custom domain**, enter the domain (for example `links.example.com`).
2. At your DNS provider, point it at your HuhbyteAI public address (a `CNAME` to your host, or an `A` record to its IP).
3. Click **Check DNS**. When it says the domain points here, your page answers at the domain's root.

## Common problems

| What you see | What to do |
|---|---|
| The page does not open on your phone | It needs a public address; set one up in **Settings → Public media URL** |
| *That address is taken* | Pick another slug |
| **Check DNS** fails | DNS changes can take up to a day; check the record points at the same host as your public URL |

## Technical details

- Public page: `/bio/<slug>` (also on the edge server). It is server-rendered HTML with no JavaScript; only the CSS and icons for the brands you use are inlined.
- Brand colours and icons come from LittleLink (MIT, credited in `NOTICE`).
- Export / import a page as JSON (**Export JSON** / **Import**). REST: `/api/bio/*`; MCP tools `bio_list`, `bio_get`, `bio_update` and friends (see [MCP](mcp.md)).
