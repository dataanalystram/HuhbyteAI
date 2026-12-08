# Teams & roles

> **What HuhbyteAI is:** HuhbyteAI is a free, open-source (MIT) and self-hosted alternative to Buffer and Linktree. It schedules posts to Instagram, YouTube, X, TikTok and LinkedIn, collects comments in one inbox, shows insights and runs a link-in-bio page. Everything you can click is also available to AI agents and scripts through a REST API, an MCP server and a command line. It runs on your own computer or server, so your accounts and data stay with you. (The software package and command are called `huhqueue`.)

Invite as many people as you like, free. Each person gets a role, and you choose which channels they can touch.

![Settings, Team: the member list with roles, the per-channel access grid and the Invite button](img/team.webp)

## What you'll need

> [!NOTE] What you'll need
> - To be the **Owner** or an **Admin**.
> - A way to send the invite link (email is optional; you can copy the link and send it yourself).
> - For people outside your network: a public address for HuhbyteAI (see [Self-hosting & security](self-hosting.md)).

## Roles

| Role | What they can do |
|---|---|
| **Owner** | Everything, including managing other owners and admins |
| **Admin** | Everything except managing owners and other admins |
| **Editor** | Create, schedule, publish, reply and approve on their channels |
| **Contributor** | Create drafts and submit them for approval |
| **Client** | View only, and leave comments on posts |
| **Viewer** | Read only |

## Invite someone

1. Go to **Settings → Team** and click **Invite**.
2. Enter their email (or leave it empty for a link-only invite) and pick a role.
3. Choose their channels: for each channel, *none*, *viewer*, *contributor* or *editor*.
4. Click **Send invite**. With email set up ([SMTP](integrations.md#email-smtp)) they get an email; otherwise copy the link and send it.
5. They open the link, pick a name and password, and they are in. Invite links expire after 7 days; **Resend** makes a new one.

## Approvals

Posts from **Contributors**, and from AI agents whose token requires approval, wait in **Publish → Approvals** instead of going out.

1. Open **Publish → Approvals**.
2. Open a post, check it, optionally leave a note.
3. Click **Approve** (it goes to the queue or its chosen time) or **Reject** (it goes back to drafts with your note).

Approving is always done by a person: agents can never approve or reject, even with an admin token.

## Keeping accounts safe

- Each person can turn on **two-factor authentication** (an authenticator app) in **Settings → Security**. An admin can reset someone's 2FA if they lose their phone.
- **Settings → Security** also lists signed-in sessions; sign out other devices from there.
- Every change made by a person or an agent is written to the audit log.

## Common problems

| What you see | What to do |
|---|---|
| *This invite has expired* | Ask an admin to click **Resend** |
| A teammate cannot see a channel | Give them access to that channel in the grid |
| A contributor's post never went out | It is waiting in **Publish → Approvals** |

## Technical details

- Roles map to API scopes: owner and admin get `read, write, publish, comments, admin`; editor `read, write, publish, comments`; contributor `read, write, comments`; client and viewer `read`.
- Per-channel access is enforced on every request, and lists are filtered to the channels a person can see. A channel or post someone cannot see answers 404, the same as one that does not exist.
- MCP / REST: `team_get`, `team_invite`, `team_invite_resend`, `team_member_update`, `team_member_remove` and related actions (admin scope).
