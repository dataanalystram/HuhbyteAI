# Composer guide

> **What HuhbyteAI is:** HuhbyteAI is a free, open-source (MIT) and self-hosted alternative to Buffer and Linktree. It schedules posts to Instagram, YouTube, X, TikTok and LinkedIn, collects comments in one inbox, shows insights and runs a link-in-bio page. Everything you can click is also available to AI agents and scripts through a REST API, an MCP server and a command line. It runs on your own computer or server, so your accounts and data stay with you. (The software package and command are called `huhqueue`.)

The composer is where you write a post once and send it to as many channels as you like, each in the right shape for its network.

![The composer: channel picker at the top, caption and media in the middle, a live preview per network on the right, and the scheduling buttons at the bottom](img/composer.webp)

## What you'll need

> [!NOTE] What you'll need
> - At least one connected channel ([Connecting networks](connecting-networks.md)). Without one, the composer shows **Connect a channel first**.
> - Your text, and images or a video if you want them.

## Write and schedule a post

1. Click **Create post** in the sidebar, or press **C** anywhere.
2. Click the channels you want at the top. **All channels** selects every one.
3. Write your caption. The counter shows how much room each network has left.
4. Add media: drag files in, click **Media** to pick from your library, or **Unsplash** for free photos (the photographer is credited for you).
5. Look at **Preview** on the right. Pick a channel to see exactly how it will look there.
6. Fix anything marked in red. Those are rules the network would reject (too long, wrong format, missing YouTube title). Yellow notes are advice.
7. Choose when:
   - **Add to queue**: the next free posting time for each channel.
   - **Prioritize** (*Add to top of queue*): the very next slot.
   - **Custom time**, then **Schedule**: a date and time you choose, in the channel's time zone.
   - **Publish now**: straight away.
   - **Save draft**: keep it for later; nothing goes out.

Your post shows up in **Publish** (list) and on the **Calendar**. Drag it on the calendar to move it.

## Tailor it per network

Click **Customize for each network** to give a channel its own caption or media. **Use shared caption** puts it back. Each network also has its own fields under the caption:

| Network | Options you can set |
|---|---|
| Instagram | Format: post, carousel (up to 20 items), Reel or Story; first comment; collaborators; *AI-generated content* label |
| YouTube | Title (required), Short or video, privacy (Private, Unlisted, Public), playlist, thumbnail, tags |
| TikTok | Send to inbox or direct post; privacy; allow comments, Duet and Stitch |
| X | Threads (see below) |
| LinkedIn | Format (text, images, PDF document, video, link preview); first comment; visibility |

**Format → Auto** picks the best shape for you: a video becomes a Reel / Short, several images become a carousel.

## Threads on X

Write a long text and click **Split into thread**. HuhbyteAI cuts it into posts that each fit (links count as 23 characters, emoji as 2) and can number them. Edit each part and add media to any of them.

## Helpers

- **Caption templates** and **hashtag groups**: reusable text, kept in **Settings → Tags, hashtags & replies**.
- **First comment**: hashtags or a link that go in the first comment instead of the caption.
- **Alt text**: describe an image for screen readers. With an AI model set up, **Write alt text** drafts it for you.
- **Campaign** and **tags**: group posts so you can filter them and compare them in Insights.
- **Note**: an internal note your team sees; it is never published.
- **Topic key**: an id for the story (for example `2026-12-08-gpt6`). HuhbyteAI never posts the same topic twice to one channel, which stops accidental duplicates.
- **Major news override**: skip the channel's daily limit for one post.

## Approvals

If you are a **Contributor**, or the post comes from an AI agent whose token needs approval, the button reads **Submit for approval**. An Editor, Admin or Owner then approves or rejects it in **Publish → Approvals**. See [Teams & roles](teams.md).

## Common problems

| What you see | What to do |
|---|---|
| *Add a YouTube title* | Fill in **Title** in the YouTube options |
| *Instagram could not download the media* | Set up a public URL ([Cloudflare tunnel](integrations.md#cloudflare-tunnel)), then **Retry** the post |
| *Already posted this topic to this channel* | Change or clear **Topic key**, or pick another channel |
| *Daily limit reached* | The post moves to the next day; use **Major news override** for something urgent |

## Technical details

- The composer calls `POST /api/validate` as you type and `POST /api/posts` to save. One post fans out into one *target* per channel, each with its own status (`draft`, `pending_approval`, `scheduled`, `sending`, `sent`, `failed` …).
- `when` is `queue`, `prioritize`, `now`, `custom` (with `scheduled_at`) or `draft`. Network options go in `options` (for example `{"ig_type": "reel", "first_comment": "…"}`, or `{"thread": ["post 2", "post 3"]}` on X).
- MCP tools: `post_validate`, `create_post`, `schedule_post`, `post_suggest_format`, `thread_split`. Deep link: `#/home?compose=new&channels=all&text=Hello`.
