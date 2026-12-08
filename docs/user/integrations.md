# Other integrations

> **What HuhbyteAI is:** HuhbyteAI is a free, open-source (MIT) and self-hosted alternative to Buffer and Linktree. It schedules posts to Instagram, YouTube, X, TikTok and LinkedIn, collects comments in one inbox, shows insights and runs a link-in-bio page. Everything you can click is also available to AI agents and scripts through a REST API, an MCP server and a command line. It runs on your own computer or server, so your accounts and data stay with you. (The software package and command are called `huhqueue`.)

Everything that is not a social network: importing from Buffer, your own AI model, email, webhooks, where files are stored, and the free tunnel that gives a home computer a public address.

## Import from Buffer

> [!NOTE] What you'll need
> - A CSV file: Buffer's bulk-upload template, a CSV exported from Buffer, or one you make in a spreadsheet.
> - At least one connected channel.

**Free or paid:** free. Buffer's own export may need a paid Buffer plan; the template works for everyone.

1. Open a channel → **Publish** → **Bulk upload**. To fill several channels at once use **Growth → CSV import** instead.
2. Click **Buffer template** to download the template (or use your Buffer CSV). Columns: `Text`, `Image URL`, `Tags`, `Posting Time` (`YYYY-MM-DD HH:mm`; leave it empty to use the next free slot).
3. LinkedIn channels have a **LinkedIn template** with extra columns (`Format`, `Document URL`, `Alt Text`, `Link`, `First Comment`, `Privacy`).
4. Choose **Queue** or **Drafts** and pick your file. Every row is checked before anything is created; rows with problems show the reason.
5. Click **Add N to Queue** (or **Drafts**).

![Bulk upload: the file picker, the checked rows with any problems listed, and the Add to queue button](img/bulk-upload.webp)

**Limits:** 500 rows per file. Rows over the limit are flagged, never silently dropped.

**Common errors:** *Posting Time is in the past* (fix the date or leave it empty); *Image URL could not be downloaded* (the URL must be public https and point at the image itself, not a web page).

**Technical:** `POST /api/import/csv/preview` and `POST /api/import/csv` with `csv`, `channel_ids` and `when=queue|draft`; MCP tools `import_csv_preview` / `import_csv`.

## Your own AI model

HuhbyteAI's AI features (the command bar's plain-English commands, caption ideas, alt text, reply suggestions) use **your** model and **your** key. Nothing is sent anywhere until you set one up, and the command bar still works with simple rules without one.

> [!NOTE] What you'll need
> - An API key from one provider below, or [Ollama](https://ollama.com/) running on your machine (no key).

| Provider | Cost on their side | Notes |
|---|---|---|
| Ollama (local) | Free | Runs on your computer; nothing leaves it |
| NVIDIA NIM | Free key with rate limits | Large open models |
| Groq | Free tier with rate limits | Very fast open models |
| Google Gemini | Free tier with rate limits | Google may use free-tier inputs to improve its products: avoid private content |
| OpenRouter | Free and paid models | Many open models behind one key |
| OpenAI, Anthropic | Paid per use | Any OpenAI-compatible URL also works |

1. Go to **Settings → AI model**.
2. Pick a provider. The URL and a sensible model fill in for you.
3. Paste your API key (skip for Ollama) and click **Save**.
4. Click **Test**. You should see a short reply and the time it took.

![Settings, AI model: provider picker, model, key field and the Test button with a successful reply](img/settings-ai.webp)

**Common errors:** `401` (wrong or revoked key: paste it again); `404 model not found` (pick a model the provider lists, **Models** shows them); *connection refused* for Ollama (start it with `ollama serve`).

**Technical:** keys are encrypted at rest and never shown to agents or returned by the API. Terminal setup: `huhqueue ai set --provider groq --key-env GROQ_API_KEY`, then `huhqueue ai test`. Env vars: `HUHQ_AI_PROVIDER`, `HUHQ_AI_BASE_URL`, `HUHQ_AI_MODEL`, `HUHQ_AI_API_KEY`.

## Email (SMTP)

Email is optional: team invite links work without it. With it, HuhbyteAI emails invites and notifications (approvals, new comments, @mentions).

> [!NOTE] What you'll need
> - An SMTP account: your email provider's SMTP settings, or a transactional service with a free tier.
> - For Gmail or Outlook: an **app password** (your normal password will not work when 2-step verification is on).

1. Add these lines to your `.env` file (or your Docker environment):
   ```bash
   HUHQ_SMTP_HOST=smtp.example.com
   HUHQ_SMTP_PORT=587
   HUHQ_SMTP_USER=you@example.com
   HUHQ_SMTP_PASSWORD=app-password
   HUHQ_SMTP_FROM=HuhbyteAI <you@example.com>
   HUHQ_SMTP_TLS=starttls        # starttls (port 587), ssl (port 465) or none
   ```
2. Restart HuhbyteAI.
3. Invite a teammate in **Settings → Team**; the invite should arrive within a minute.

**Common errors:** *Authentication failed* (use an app password); *timed out* (port 587 with `starttls` or 465 with `ssl`; some hosts block outgoing SMTP entirely, so use a provider with an HTTPS-friendly relay or port 2525 if they offer it).

## Webhooks (Zapier, Make, n8n)

Send events from HuhbyteAI to other tools: a post was sent or failed, an approval changed, a new comment or mention arrived, a channel needs reconnecting, a report went out.

> [!NOTE] What you'll need
> - A URL that accepts a JSON POST: a Zapier *Catch Hook*, a Make *Custom webhook*, an n8n *Webhook* node, or your own server.

**Free or paid:** free in HuhbyteAI; Zapier and Make have their own free and paid plans, and n8n can be self-hosted for free.

1. Go to **Settings → Webhooks (Zapier, Make, n8n)** → **Add webhook**.
2. Paste the URL (it must be public https) and tick the events you want.
3. Click **Send test**. The delivery log shows the response your tool gave.

![Settings, Webhooks: a webhook with its events, the secret and the delivery log](img/webhooks.webp)

Events: `post.sent`, `post.failed`, `post.notify`, `approval.updated`, `comment.received`, `mention.received`, `channel.reconnect`, `channel.token_expiring`, `channel.connected`, `report.sent`, `automation.ran`, `post.duplicate_blocked`, `post.rate_guard`, `ping`.

**Retries:** failed deliveries are retried after 1 min, 5 min, 30 min, 2 h and 12 h. A webhook that fails 15 times in a row is switched off; turn it back on after fixing the receiver.

**Common errors:** *URL not allowed* (private and local addresses are refused to protect your network); `4xx` from your tool (check the URL, and that the Zap/scenario is turned on).

**Technical:** each request carries `X-HuhQueue-Event`, `X-HuhQueue-Delivery`, `X-HuhQueue-Timestamp` and `X-HuhQueue-Signature: sha256=<HMAC-SHA256 of "<timestamp>.<raw body>" with the webhook's secret>`. Verify the signature and reject timestamps older than 5 minutes. For one simple notification URL there is also `HUHQ_NOTIFY_WEBHOOK_URL` (an ntfy.sh topic, Slack or Discord incoming webhook).

## Storage

Everything is stored on the machine that runs HuhbyteAI, in the data folder:

- `huhqueue.db`: a SQLite database with posts, channels, settings and encrypted tokens.
- `media/`: your uploaded images, videos and PDFs.
- `secret.key` (if you did not set `HUHQ_SECRET_KEY`): the key that decrypts your tokens. **Back it up together with the database**; without it the saved logins cannot be read.

Where it is: `./data` by default, `/data` inside Docker (a named volume), or wherever `HUHQ_DATA_DIR` points.

**Back up:** stop HuhbyteAI (or use `sqlite3 huhqueue.db ".backup backup.db"` while it runs) and copy the whole data folder. Networks fetch media from your public edge URL, so there is no cloud bucket to pay for; any external disk or NAS works as the data folder.

## Cloudflare tunnel

Networks need a public https address to fetch media and finish sign-in. On a home computer the free tunnel gives you one without opening ports on your router. Only the small edge server (media files, sign-in callbacks, short links, bio pages) is exposed; the app itself stays private on your machine.

> [!NOTE] What you'll need
> - `cloudflared` installed: <https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/> (or ngrok with a free account).
> - No Cloudflare account for a quick tunnel.

**Free or paid:** free. Quick tunnels get a random `https://<words>.trycloudflare.com` address that **changes every time it starts**. For an address that never changes, use a free Cloudflare account with your own domain (a named tunnel) or ngrok's one free static domain.

1. Go to **Settings → Public media URL**.
2. Click **Start** under Cloudflare quick tunnel, or enter your free static ngrok domain and click **Start** under ngrok.
3. Wait for *Tunnel running*; the current public URL appears.
4. If the address changed since you set up your developer apps, update the redirect URLs there (or use a fixed address).

![Settings, Public media URL: the current public URL, the Start tunnel buttons and a manual URL field](img/public-url.webp)

**Manual / fixed address:** run your own `cloudflared tunnel` (named tunnel) or reverse proxy that points at port `8788`, then enter its https URL in the **Public URL** field (or `HUHQ_PUBLIC_BASE_URL` in `.env`).

**Common errors:** *cloudflared not found* (install it and restart HuhbyteAI so it is on the `PATH`); media links fail after a restart (the quick-tunnel address changed: start it again and retry the failed posts).
