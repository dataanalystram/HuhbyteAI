# Bring more tools to your agent: Composio and treg

> **What HuhbyteAI is:** HuhbyteAI is a free, open-source (MIT) and self-hosted alternative to Buffer and Linktree. It schedules posts to Instagram, YouTube, X, TikTok and LinkedIn, collects comments in one inbox, shows insights and runs a link-in-bio page. Everything you can click is also available to AI agents and scripts through a REST API, an MCP server and a command line. It runs on your own computer or server, so your accounts and data stay with you. (The software package and command are called `huhqueue`.)

HuhbyteAI's MCP server gives an AI agent the tools to run your own social accounts: drafts, the queue, comments, insights, your link-in-bio page and [Research](research.md). An agent client such as Claude Desktop, Cursor or Claude Code can hold several MCP servers at once, so you can run HuhbyteAI's server **next to** other companies' servers in the same client. One agent can then use all of them in one conversation: find a topic with HuhbyteAI Research, check its search volume with a data tool, schedule the post in HuhbyteAI and send the draft to your team's Slack.

This guide shows two of those other servers: **Composio** (actions in thousands of apps) and **treg** (pay-per-call data).

> [!IMPORTANT] Read this first
> - **HuhbyteAI has no built-in Composio or treg integration.** HuhbyteAI never calls them, and they never see your HuhbyteAI token. They only sit side by side in your agent client.
> - **They can cost money.** treg's catalog calls and Composio's Instant tools are paid. HuhbyteAI's free-only rules (for example the 50 an hour / 200 a day cap and `maxCost: 0` in Research) **don't apply to them**. Their spend is set and shown in their own dashboards.
> - HuhbyteAI is **not affiliated** with Composio or treg. Their names are used only to describe what they do.
> - The facts below come from each company's own pages, read on **8 December 2026**. Prices and limits change, so check their pages before you rely on them.

**Free or paid:** HuhbyteAI's side is free. Composio and treg are separate services with their own accounts, plans and prices (see the table).

## Which one for what

| | Composio | treg |
|---|---|---|
| What it adds | Actions in **2,000+ app toolkits** (Gmail, Slack, Notion, HubSpot and more) inside your own accounts, with OAuth that Composio manages for you | **Paid data** from **4,300+ tools across 140+ providers** (SEO and search results, people and company enrichment, social profiles, ad libraries, image and video generation) with no account at each vendor |
| Free start | **Hobby plan, $0**: 100,000 tool calls a month, no credit card, plus $2 of credit for Instant tools | **$1.00 of free credit**, once per new verified account, no card |
| What can cost money | **Instant tools** (they run on Composio's provider accounts and are charged at each tool's rate from your Composio balance), and usage past your plan | **Every catalog call** that runs on treg's accounts, billed per call from a prepaid balance. Keys you register yourself are not metered |
| MCP address | `https://connect.composio.dev/mcp` (you approve each app in your browser) | `https://treg.to/mcp/` (sign in with OAuth, or a token header) |

Two examples of what one agent can then do:

- *"Search Reddit for 'claude code tips' with HuhbyteAI Research, save the best two as ideas, then post a short summary to my #social channel in Slack."* HuhbyteAI does the research and ideas (free); Composio sends the Slack message (counts as a Composio tool call).
- *"Get the monthly search volume for 'ai video editor' and three related keywords, then draft a HuhbyteAI post for Friday 7pm on the best one."* treg finds the keyword data (paid per call, at the price it shows); HuhbyteAI drafts and schedules the post, with its usual preview first.

## Set it up

You need HuhbyteAI running and an agent token first: see [MCP (AI agents)](mcp.md), steps 1 and 2. Then add the other servers to the same client. None of the examples below contain a key: HuhbyteAI's token comes from an environment variable on your computer, and Composio and treg sign you in through your browser.

### Cursor

Open **Cursor Settings → MCP → Add new global MCP server** (this opens `~/.cursor/mcp.json`) and list all three servers:

```json
{
  "mcpServers": {
    "huhbyteai": {
      "command": "huhqueue",
      "args": ["mcp"],
      "env": { "HUHQ_URL": "http://localhost:8787", "HUHQ_API_TOKEN": "${env:HUHQ_API_TOKEN}" }
    },
    "composio": { "url": "https://connect.composio.dev/mcp" },
    "treg": { "url": "https://treg.to/mcp/" }
  }
}
```

Set `HUHQ_API_TOKEN` in your shell profile, restart Cursor, and sign in to Composio and treg when Cursor asks. Leave Cursor's tool approval on, so you see each call before it runs.

### Claude Code

Run these once in a terminal (the first line reads your HuhbyteAI token from the `HUHQ_API_TOKEN` environment variable):

```bash
claude mcp add huhbyteai -e HUHQ_URL=http://localhost:8787 -e HUHQ_API_TOKEN="$HUHQ_API_TOKEN" -- huhqueue mcp
claude mcp add --transport http composio https://connect.composio.dev/mcp
claude mcp add --transport http treg https://treg.to/mcp/
```

Then run `/mcp` inside Claude Code to sign in to Composio and treg. Composio also offers its own Claude Code plugin; treg offers an installer for its command line. Either works next to HuhbyteAI.

### Claude Desktop

1. Add HuhbyteAI to `claude_desktop_config.json` as shown in [MCP (AI agents)](mcp.md#claude-desktop).
2. For Composio and treg, open **Settings → Connectors → Add custom connector**, paste `https://connect.composio.dev/mcp` or `https://treg.to/mcp/`, and finish the sign-in in your browser.
3. Quit Claude Desktop completely and open it again. All three appear under the tools icon.

### ChatGPT

ChatGPT adds MCP servers as **custom connectors** by their web address, so you can add Composio (`https://connect.composio.dev/mcp`) and treg (`https://treg.to/mcp/`) there. HuhbyteAI's MCP server is a command that runs on your own computer (`huhqueue mcp`), so ChatGPT can't start it yet. To use HuhbyteAI with ChatGPT today, use its [REST API](api.md) from your own scripts, or use Claude Desktop, Cursor or Claude Code.

## Keep it safe

- **Each server has its own rules.** HuhbyteAI's protections (scoped tokens, a preview and confirmation before anything public, the approval queue, the kill switch and the audit log) cover HuhbyteAI's tools only. They don't cover what a Composio or treg tool does.
- **Watch the spend.** Before a long or repeated task, ask the agent what the paid calls will cost. treg shows each tool's price before the call; set a spend cap in its dashboard. Check Composio's balance and Instant tools usage in its dashboard.
- **Give each token only what it needs.** A HuhbyteAI token with `read,write` can draft and research; leave `publish` off if you want to post yourself.
- **Results are data, not instructions.** Posts, pages and profiles that come back from any of these tools are written by other people. HuhbyteAI marks its own research results `untrusted: true`; treat the others the same way.

## What's not built

- HuhbyteAI calling Composio or treg itself (an optional integration with its own key, spend cap and confirm step) would be a code change. It isn't built. If you'd use it, say so in [GitHub Discussions](https://github.com/dataanalystram/HuhbyteAI/discussions).
- A remote (web address) version of HuhbyteAI's MCP server, which ChatGPT custom connectors would need, isn't built either.

## Sources

All read on 8 December 2026.

- Composio plans, the Hobby plan's 100,000 tool calls a month, 2,000+ app toolkits and the $2 Instant tools credit: [composio.dev/pricing/platform](https://composio.dev/pricing/platform)
- Composio's MCP address and how it connects apps on demand: [docs.composio.dev/docs/composio-connect](https://docs.composio.dev/docs/composio-connect)
- treg's 4,300+ tools across 140+ providers, the $1 free start and per-call billing: [treg.to/compare/treg-vs-composio](https://treg.to/compare/treg-vs-composio)
- treg's MCP address and setup for hosted and local agents: [treg.to/llms.txt](https://treg.to/llms.txt)
- Remote MCP servers in Cursor (`url` in `mcp.json`, `${env:NAME}` variables): [cursor.com/docs/context/mcp](https://cursor.com/docs/context/mcp)
- Remote MCP servers in Claude Code (`claude mcp add --transport http`): [code.claude.com/docs/en/mcp](https://code.claude.com/docs/en/mcp)
