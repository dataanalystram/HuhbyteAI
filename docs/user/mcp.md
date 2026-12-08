# MCP (AI agents)

> **What HuhbyteAI is:** HuhbyteAI is a free, open-source (MIT) and self-hosted alternative to Buffer and Linktree. It schedules posts to Instagram, YouTube, X, TikTok and LinkedIn, collects comments in one inbox, shows insights and runs a link-in-bio page. Everything you can click is also available to AI agents and scripts through a REST API, an MCP server and a command line. It runs on your own computer or server, so your accounts and data stay with you. (The software package and command are called `huhqueue`.)

MCP (Model Context Protocol) is the standard way AI apps such as Claude Desktop, Cursor and Claude Code use outside tools. Once you connect HuhbyteAI, you can ask an agent things like *"draft three posts about our launch for LinkedIn and X"* or *"what were my best posts last week?"* and it does the work in your HuhbyteAI, under rules you set.

## What you'll need

> [!NOTE] What you'll need
> - HuhbyteAI running (see [Getting started](getting-started.md)).
> - The `huhqueue` command on the computer where your AI app runs. If HuhbyteAI runs there with Python, you already have it. If you use Docker, run `pip install .` once inside the folder you cloned (Python 3.10 or newer), or use the Docker command shown below.
> - One of: [Claude Desktop](https://claude.ai/download), [Cursor](https://cursor.com/) or [Claude Code](https://docs.anthropic.com/en/docs/claude-code).
> - About 5 minutes.

**Free or paid:** HuhbyteAI's MCP server is free. Your AI app may have its own plan; HuhbyteAI never charges for tool calls.

## Step 1: Make a token for the agent

1. Go to **Settings → API & MCP agents**.
2. Under **Create a scoped token**, name it after the app (for example `claude-desktop`).
3. Tick only the scopes it needs. `read` + `write` lets it look around and save drafts; add `publish` only if it should schedule posts.
4. Keep **Require approval** on. The agent's posts then wait in **Publish → Approvals** until you say yes.
5. Optional: limit it to some channels, cap its posts and actions per day, set an expiry, or tick only certain **MCP tools**.
6. Click **Create token** and copy it (starts with `hq_`). The page also shows a ready-made config with your token filled in.

![Settings, API & MCP agents: the kill switch and the token form with scopes and the MCP tools an agent may call](img/settings-api.webp)

## Step 2: Connect your app

All three apps use the same two settings: `HUHQ_URL` (where HuhbyteAI runs) and `HUHQ_API_TOKEN` (the token from Step 1).

### Claude Desktop

1. Open Claude Desktop → **Settings → Developer → Edit Config**. This opens `claude_desktop_config.json` (on macOS in `~/Library/Application Support/Claude/`, on Windows in `%APPDATA%\Claude\`).
2. Paste this, with your own token:
   ```json
   {
     "mcpServers": {
       "huhbyteai": {
         "command": "huhqueue",
         "args": ["mcp"],
         "env": { "HUHQ_URL": "http://localhost:8787", "HUHQ_API_TOKEN": "hq_your_token_here" }
       }
     }
   }
   ```
3. Quit Claude Desktop completely and open it again. You should see HuhbyteAI's tools under the tools (plug) icon.

> [!TIP] "command not found"?
> Claude Desktop may not see your terminal's PATH. Use the full path instead: run `which huhqueue` (macOS/Linux) or `where huhqueue` (Windows) and paste that as `"command"`.

### Cursor

1. Open **Cursor Settings → MCP → Add new global MCP server**. This opens `~/.cursor/mcp.json` (or put a `.cursor/mcp.json` in one project).
2. Paste the same `mcpServers` block as above and save.
3. The server appears in the MCP list with a green dot. Use it from the chat in Agent mode.

### Claude Code

Run this once in a terminal:

```bash
claude mcp add huhbyteai -e HUHQ_URL=http://localhost:8787 -e HUHQ_API_TOKEN=hq_your_token_here -- huhqueue mcp
```

Check it with `claude mcp list`, then ask Claude Code *"list my HuhbyteAI channels"*.

### HuhbyteAI in Docker

If you'd rather not install anything else, run the MCP server inside the container (the service is called `huhqueue` in `docker-compose.yml`):

```json
{
  "mcpServers": {
    "huhbyteai": {
      "command": "docker",
      "args": ["compose", "-f", "/path/to/HuhbyteAI/docker-compose.yml", "exec", "-T",
               "-e", "HUHQ_URL=http://127.0.0.1:8787", "-e", "HUHQ_API_TOKEN=hq_your_token_here", "huhqueue", "huhqueue", "mcp"]
    }
  }
}
```

## Step 3: Try it

Ask your agent:

- *"List my HuhbyteAI channels."*
- *"Draft a LinkedIn post about our new feature. Don't schedule it."*
- *"Which of my posts last month got the most comments?"*

## How HuhbyteAI keeps agents safe

- **Scopes and tools:** an agent only sees the tools its token allows. A `read` token can't change anything.
- **Confirm before anything public or destructive:** publishing, scheduling, replying publicly, deleting and disconnecting first return a **preview** and a `confirm_token`. Nothing happens until the agent shows you the preview and you agree; then it repeats the call with the token (valid for 10 minutes, one use).
- **Approval:** with **Require approval** on, even confirmed posts wait in **Publish → Approvals** for a person.
- **Limits:** caps per day and a channel list per token.
- **Kill switch:** **Pause all agents** in **Settings → API & MCP agents** stops every token at once (they get HTTP `423`) until you click **Resume agents**.
- **Audit log:** every call is listed at the bottom of the same page, with the tool that made it.

## Common problems

| What you see | What to do |
|---|---|
| No HuhbyteAI tools in the app | Restart the app fully; check the JSON is valid (no trailing commas) |
| `command not found: huhqueue` | Use the full path from `which huhqueue`, or the Docker setup above |
| `HTTP 401` | The token is wrong or expired; make a new one |
| `Tool '…' is not allowed for this token` | Tick that tool or its scope on the token |
| `HTTP 409 … reconnect_channel` | The network logged this channel out; click **Reconnect** in **Channels** |
| `HTTP 423` | Agents are paused; click **Resume agents** |

## Every tool

Tool names are the action id with `.` replaced by `_` (for example `idea.create` → `idea_create`). A few common actions keep a short classic name instead, such as `list_channels` and `schedule_post`. Which ones an agent sees depends on its token. The same table is in [docs/MCP_TOOLS.md](../MCP_TOOLS.md).

<!-- huhq:mcp-tools -->

## Technical details

- `huhqueue mcp` is a dependency-free MCP server over stdio (protocol `2025-06-18`: `initialize`, `ping`, `tools/list`, `tools/call`). It forwards every call to the REST API with your token, so all the checks above apply.
- Agents can also read `/llms.txt`, `/llms-full.txt`, `/agents` and `/openapi.json` on your instance, and these guides as plain markdown at `/docs/<page>.md`.
- To script without an agent, see [REST API](api.md) and [Command line](cli.md).
- To give the same agent more tools (app actions with Composio, paid data with treg), see [Bring more tools to your agent](agent-tools.md). HuhbyteAI has no built-in integration with either.
