# Command line

> **What HuhbyteAI is:** HuhbyteAI is a free, open-source (MIT) and self-hosted alternative to Buffer and Linktree. It schedules posts to Instagram, YouTube, X, TikTok and LinkedIn, collects comments in one inbox, shows insights and runs a link-in-bio page. Everything you can click is also available to AI agents and scripts through a REST API, an MCP server and a command line. It runs on your own computer or server, so your accounts and data stay with you. (The software package and command are called `huhqueue`.)

The `huhqueue` command lets you run HuhbyteAI from a terminal: start the app, schedule posts, upload media, list your queue and run any action. It's handy for scripts, cron jobs and content pipelines. (`huhbyte` is the same command under a second name.)

## What you'll need

> [!NOTE] What you'll need
> - HuhbyteAI installed with Python (see [Getting started](getting-started.md), Option B). In Docker, put `docker compose exec huhqueue` in front of each command.
> - A token for every command that talks to a running app (see [REST API](api.md#step-1-create-a-token)).

**Free or paid:** free.

## Step 1: Tell the command where HuhbyteAI is

Set two environment variables once per terminal (or put them in a `.env` file in the folder you run commands from):

```bash
export HUHQ_URL=http://localhost:8787
export HUHQ_API_TOKEN=hq_your_token_here
```

On Windows PowerShell: `$env:HUHQ_URL="http://localhost:8787"` and `$env:HUHQ_API_TOKEN="hq_your_token_here"`.

You can also pass `--url` and `--token` on any command.

## Step 2: Try a few commands

```bash
huhqueue channels                                   # your connected channels
huhqueue schedule --all-channels -m "Hello from the terminal" --draft
huhqueue schedule -c linkedin:mycompany -m "Launch day!" --at 2027-01-15T09:30 --media ./launch.png
huhqueue list --status scheduled                    # what's coming up
huhqueue upload ./photos                            # upload a folder, prints media ids
```

`-c` takes a channel id or `network:username`, and you can repeat it; `--all-channels` picks every connected channel. Pick one of `--now`, `--at <time>`, `--next` (top of the queue) or `--draft`; with none of them the post joins the queue at the next free time.

## Step 3: Run any action

Everything the app can do is an action. See them all with `huhqueue actions`, then run one:

```bash
huhqueue run idea.create title="Behind the scenes video"
huhqueue run post.schedule --json '{"channel_ids": ["all"], "caption": "Hi", "when": "draft"}'
huhqueue run post.schedule caption="Test" channel_ids=all --dry-run    # shows what would happen
```

`--dry-run` answers `needs_confirmation` with a preview and changes nothing. If your token requires approval, posts answer `pending_approval` and wait in **Publish → Approvals**.

## Admin commands (on the server itself)

These work on the machine where HuhbyteAI's data lives and need no token:

| Command | What it does |
|---|---|
| `huhqueue serve` | Start the app, the public edge and the publishing worker |
| `huhqueue passwd` | Set or reset the app password |
| `huhqueue token --name ci --scopes read,write` | Make a token (shown once) |
| `huhqueue agents pause` / `resume` / `status` | The agent kill switch |
| `huhqueue ai set --provider groq --key-env GROQ_API_KEY` | Set up your own AI model ([details](integrations.md#your-own-ai-model)) |

## Every command

<!-- huhq:cli-commands -->

## Common problems

| What you see | What to do |
|---|---|
| `Login required` / `401` | Set `HUHQ_API_TOKEN`, or the token expired |
| `Connection refused` | HuhbyteAI isn't running, or `HUHQ_URL` points at the wrong address |
| `unknown action` | Check the id with `huhqueue actions` |
| `command not found: huhqueue` | Activate the virtual environment first (`. .venv/bin/activate`), or run `python -m huhqueue` |

## Technical details

- Every client command is a thin wrapper over the [REST API](api.md); `huhqueue run` posts to `/api/actions/<id>:run`.
- `key=value` arguments are read as JSON when they parse (numbers, `true`, lists), otherwise as text.
- Add `--help` to any command for all its options, e.g. `huhqueue schedule --help`.
