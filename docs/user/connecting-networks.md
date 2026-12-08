# Connecting networks

> **What HuhbyteAI is:** HuhbyteAI is a free, open-source (MIT) and self-hosted alternative to Buffer and Linktree. It schedules posts to Instagram, YouTube, X, TikTok and LinkedIn, collects comments in one inbox, shows insights and runs a link-in-bio page. Everything you can click is also available to AI agents and scripts through a REST API, an MCP server and a command line. It runs on your own computer or server, so your accounts and data stay with you. (The software package and command are called `huhqueue`.)

Step-by-step instructions for every network HuhbyteAI supports. You do each one once. Platform rules and prices were checked against each platform's own documentation on 8 December 2026; platforms change them, so the links to their pages are included.

## How connecting works

HuhbyteAI posts through **your own developer app** on each network. That keeps it free: you are not sharing anyone else's app limits, and no company sits between you and the network.

For every network you will:

1. Create a free developer app on the network's developer site.
2. Paste one **redirect URL** into that app (HuhbyteAI shows it to you).
3. Copy the app's **ID and secret** into HuhbyteAI.
4. Click **Continue**, sign in on the network's own page and click **Allow**.

![Settings, App keys: one card per network with fields for the ID and secret and the exact redirect URL to copy](img/app-keys.webp)

> [!IMPORTANT] Your redirect URL
> It is always `<your HuhbyteAI address>/oauth/<network>/callback`, for example `https://social.example.com/oauth/instagram/callback`. HuhbyteAI shows the exact URL next to each key form in **Settings → App keys**; copy it from there so there are no typos. You can add both a `http://localhost:8787/...` and a hosted URL to the same developer app.

> [!NOTE] Running on your own computer?
> Networks need a public **https** address to download your images and videos and to send you back after you sign in. Turn on the free tunnel in **Settings → Public media URL** before you connect (see [Cloudflare tunnel](integrations.md#cloudflare-tunnel)).

Nothing is posted while you connect. HuhbyteAI only reads your profile until you schedule something.

## At a glance

| Network | Platform cost | Review needed for your own account? | Login lasts |
|---|---|---|---|
| [LinkedIn profile](#linkedin-personal-profile) | Free | No | 60 days (one-click reconnect) |
| [LinkedIn company pages](#linkedin-company-pages) | Free | Yes: Community Management API approval | 60 days |
| [Instagram](#instagram) | Free | No (only to let other people's accounts connect) | Refreshed automatically |
| [YouTube](#youtube) | Free (100 uploads a day per project) | No. Since 2 Nov 2026 uploads from unverified projects can be public | Refreshed automatically |
| [X (Twitter)](#x-twitter) | **Paid per use**: about $0.015 a post, $0.20 with a link | No | Refreshed automatically |
| [TikTok](#tiktok) | Free | Posts stay private until TikTok audits your app; inbox upload works without it | Refreshed automatically |
| Facebook Pages, Threads, Bluesky | Coming soon | | |
| Mastodon, Pinterest | Not supported yet | | |

## LinkedIn (personal profile)

> [!NOTE] What you'll need
> - A LinkedIn account.
> - A LinkedIn company page you admin (an empty one is fine; LinkedIn requires every app to belong to a page).
> - 10 minutes. No review.

**Free or paid:** free. Both products below are self-serve and approved instantly.

1. Go to <https://developer.linkedin.com/> → **My apps** → **Create app**.
2. Enter an app name (for example "HuhbyteAI"), pick your company page, upload a logo and accept the terms.
3. Open the **Products** tab and click **Request access** on both:
   - **Sign In with LinkedIn using OpenID Connect**
   - **Share on LinkedIn**
4. Open the **Auth** tab → **Authorized redirect URLs for your app** → add `<your HuhbyteAI address>/oauth/linkedin/callback` → **Update**.
5. Still on **Auth**, copy the **Client ID** and the **Primary Client Secret**.
6. In HuhbyteAI go to **Settings → App keys → LinkedIn**, paste both, click **Save keys**.
7. Go to **Connect channel → LinkedIn → Continue to LinkedIn**, sign in and click **Allow**.
8. Try it safely: write a post and pick **Save draft**. Schedule a real one when you are happy.

**Scopes requested:** `openid`, `profile`, `email`, `w_member_social`.

**Post types:** text, one image, 2–20 images, a PDF document (swipeable carousel), one video (3 s – 30 min, up to 500 MB), a link preview, and a first comment.

### Common errors

| What you see | Why | Fix |
|---|---|---|
| `redirect_uri does not match` | The URL in the Auth tab differs from the one HuhbyteAI sent (http vs https, a missing path, a trailing slash) | Copy the URL from **Settings → App keys → LinkedIn** into the Auth tab exactly |
| `unauthorized_scope_error` | A product is missing on the app | Add both products in step 3 and wait for "Added" |
| Channel shows **Reconnect** after about two months | LinkedIn personal logins last 60 days | Click **Reconnect**; HuhbyteAI warns you 7 days before |

## LinkedIn company pages

> [!NOTE] What you'll need
> - Admin or Content admin rights on the company page.
> - A **second** LinkedIn app (the Community Management API must be the only product on its app).
> - Patience: LinkedIn reviews this product, which can take days or weeks.

**Free or paid:** free, but LinkedIn approves it only for registered companies.

1. Create a second app at <https://developer.linkedin.com/> linked to your company page.
2. On **Products**, request **Community Management API** and fill in LinkedIn's form about your company.
3. When it is approved, open **Auth** and add `<your HuhbyteAI address>/oauth/linkedin_page/callback`.
4. Turn pages on and add the keys, either in **Settings → App keys → LinkedIn Page**, or in `.env`:
   ```bash
   LINKEDIN_PAGES_ENABLED=1
   LINKEDIN_PAGES_CLIENT_ID=...
   LINKEDIN_PAGES_CLIENT_SECRET=...
   ```
   Restart HuhbyteAI after editing `.env`.
5. **Connect channel → LinkedIn Page → Continue**. Every page you administer becomes its own channel.

**Scopes requested:** `r_organization_social`, `w_organization_social`, `rw_organization_admin`.

## Instagram

> [!NOTE] What you'll need
> - An Instagram **Business** or **Creator** account. A personal account can switch for free in the Instagram app: *Settings → Account type and tools → Switch to professional account*.
> - A Meta developer account (free) at <https://developers.facebook.com/>.
> - No Facebook Page is needed: HuhbyteAI uses Instagram Login.

**Free or paid:** free. Meta publishes no price for the Instagram API. You only need Meta's App Review if *other people's* accounts will connect to your app.

1. Go to <https://developers.facebook.com/apps/> → **Create app**.
2. Choose the use case **Manage messaging & content on Instagram**. If asked for an app type, pick **Business**.
3. In the app, open **Instagram → API setup with Instagram login**.
4. Click **Add account** and sign in with your Instagram account. While the app is in development mode, only accounts added here (or as **App roles → Instagram testers**, who must accept the invite in the Instagram app) can connect.
5. Under **Business login settings → OAuth redirect URIs**, add `<your HuhbyteAI address>/oauth/instagram/callback` → **Save**.
6. Copy the **Instagram app ID** and **Instagram app secret** from the top of that page. These are *not* the Facebook App ID on *Basic settings*.
7. In HuhbyteAI go to **Settings → App keys → Instagram**, paste both and click **Save keys**.
8. **Connect channel → Instagram → Continue to Instagram → Allow**.
9. In Meta, **App settings → Basic**: add your privacy policy URL `<your HuhbyteAI address>/privacy`.
10. In **Instagram → App settings**: add the *Deauthorize* and *Data deletion* callback URLs shown in **Settings → App keys → Instagram**.

**Scopes requested:** `instagram_business_basic`, `instagram_business_content_publish`, `instagram_business_manage_comments`, `instagram_business_manage_insights`.

**Limits:** Meta's publishing guide allows 100 API-published posts per account in a rolling 24 hours, but other Meta pages still say 50, so HuhbyteAI stops at 50. Images must be JPEG (HuhbyteAI converts PNG and WebP for you). Media must be reachable at a public URL when Instagram fetches it. Source: [Meta content publishing guide](https://developers.facebook.com/docs/instagram-platform/instagram-api-with-instagram-login/content-publishing).

### Common errors

| What you see | Why | Fix |
|---|---|---|
| *Instagram could not download the media* | Your public media URL is off or not https | Start the tunnel or set a public URL in **Settings → Public media URL**, then **Retry** |
| *Invalid redirect_uri* | The redirect URL in step 5 does not match | Copy it again from **Settings → App keys → Instagram** |
| *Insufficient developer role* | The account is not added to the app in development mode | Add it in step 4, accept the tester invite in the Instagram app |
| *Application does not have permission for this action* | Using the Facebook App ID instead of the Instagram app ID | Use the IDs from step 6 |

**Facebook Pages** are not a HuhbyteAI channel yet (coming soon). Linking a Page to your Instagram account in Meta is optional and enables Instagram music and collaborators.

## YouTube

> [!NOTE] What you'll need
> - The Google account that owns the YouTube channel.
> - A Google Cloud project (free) at <https://console.cloud.google.com/>.

**Free or paid:** free. Each Google Cloud project gets 100 video uploads a day plus 10,000 quota units for everything else (setting a thumbnail costs 50 units). Quota resets at midnight Pacific Time. Source: [YouTube quota costs](https://developers.google.com/youtube/data/determine_quota_cost).

1. In <https://console.cloud.google.com/>, create a project (for example "HuhbyteAI").
2. **APIs & Services → Library** → enable **YouTube Data API v3**.
3. Open **Google Auth Platform** (the OAuth consent screen):
   - Audience: **External**. App name and your email.
   - Data access (scopes): add `.../auth/youtube.upload`, `.../auth/youtube.readonly` and `.../auth/youtube.force-ssl`.
   - **Audience → Test users**: add the Google account that owns the channel.
4. **Clients → Create client → Web application**. Under **Authorized redirect URIs** add `<your HuhbyteAI address>/oauth/youtube/callback`.
5. Copy the **Client ID** and **Client secret** into **Settings → App keys → YouTube** → **Save keys**.
6. **Connect channel → YouTube → Continue to YouTube**, pick the channel, click **Allow**.

**Verification:** since 2 Nov 2026 Google no longer locks uploads from unverified projects to **Private** ([YouTube Data API revision history](https://developers.google.com/youtube/data/revision_history)), so the visibility you pick is the one YouTube uses. Logins of a project in *Testing* still expire after 7 days: set the consent screen to **In production** to keep them. Google's audit is still how you get more than the default quota.

### Common errors

| What you see | Why | Fix |
|---|---|---|
| `Error 400: redirect_uri_mismatch` | The redirect URI in step 4 differs | Copy it from **Settings → App keys → YouTube** |
| `Error 403: access_denied` | The Google account is not a test user | Add it in **Audience → Test users** |
| Videos are private | The visibility was set to Private, the post was scheduled (YouTube keeps scheduled uploads Private until their time), or the channel's own upload defaults make it private | Check **Visibility** in the composer and the channel's defaults in YouTube Studio |
| `quotaExceeded` | 100 uploads a day used, or the 10,000 units | Wait for midnight Pacific Time, or request more quota from Google |

## X (Twitter)

> [!NOTE] What you'll need
> - An X account and a developer account at <https://developer.x.com/>.
> - **Credits**: the X API is pay-per-use. Plan on about **$0.015 per post** and **$0.20 per post that contains a link**. New accounts can earn up to $70 of one-time starter credits.

**Free or paid:** paid per use since February 2026; there is no free posting tier. Set a **spending limit** in the X Developer Console so a mistake can never run up a bill. Source: [X API pricing](https://docs.x.com/x-api/getting-started/pricing).

1. Go to <https://developer.x.com/en/portal/dashboard>, create a Project and an App, and buy a small amount of credits (and set a spending limit).
2. Open the app → **User authentication settings → Set up**:
   - App permissions: **Read and write**.
   - Type of app: **Web App, Automated App or Bot**.
   - Callback URI: `<your HuhbyteAI address>/oauth/x/callback`. Website: your HuhbyteAI address.
3. **Keys and tokens** → copy the **OAuth 2.0 Client ID** and **Client Secret** (the secret is shown only once).
4. **Settings → App keys → X** → paste both → **Save keys** → **Connect channel → X → Authorize app**.

**Scopes requested:** `tweet.read`, `tweet.write`, `users.read`, `media.write`, `offline.access`.

### Common errors

| What you see | Why | Fix |
|---|---|---|
| `402` / *credits depleted* | No credits left, or the spending limit was reached | Add credits or raise the limit in the X Developer Console |
| `403 You are not permitted to perform this action` | The app was created read-only | Set **Read and write**, then reconnect the channel in HuhbyteAI |
| *Something went wrong* on X's sign-in page | The callback URI does not match | Copy it from **Settings → App keys → X** |

Tip: put links in a reply or your bio rather than in the post to stay at the cheaper per-post price.

## TikTok

> [!NOTE] What you'll need
> - A TikTok account and a developer account at <https://developers.tiktok.com/>.
> - A public **https** HuhbyteAI address (TikTok refuses http redirect URLs).

**Free or paid:** free. Until TikTok **audits** your app, direct posts are forced to **Only me** (private), at most 5 accounts can post in 24 hours, and the account must be set to private. TikTok says it does not audit tools that only post to your own accounts, so the practical free route is **Send to TikTok inbox**: HuhbyteAI uploads the video as a draft and you tap **Post** in the TikTok app. Source: [TikTok content sharing guidelines](https://developers.tiktok.com/docs/en/content-sharing-guidelines).

1. Go to <https://developers.tiktok.com/> → **Manage apps → Connect an app**.
2. Add the products **Login Kit** and **Content Posting API** (turn on *Direct Post* if you plan an audit).
3. Add the redirect URI `<your HuhbyteAI address>/oauth/tiktok/callback`.
4. Add your Terms and Privacy URLs: `<your HuhbyteAI address>/terms` and `<your HuhbyteAI address>/privacy`.
5. Request the scopes `user.info.basic`, `user.info.profile`, `user.info.stats`, `video.upload`, `video.publish` and `video.list`, and submit the app for review.
6. Copy the **Client key** and **Client secret** → **Settings → App keys → TikTok** → **Save keys** → **Connect channel → TikTok → Continue**.

In the composer, pick **Send to inbox** (works without an audit) or **Direct post** (private until audited; set `TIKTOK_AUDITED=1` after TikTok approves you).

### Common errors

| What you see | Why | Fix |
|---|---|---|
| `unaudited_client_can_only_post_to_private_accounts` | Direct post from an unaudited app to a public account | Use **Send to inbox**, or make the account private for testing |
| `redirect_uri` error on TikTok's page | The URI is http or differs | Use your https address and copy the URI from **Settings → App keys → TikTok** |
| `scope_not_authorized` | The scope is not approved on the app yet | Wait for TikTok's app review to approve the scopes in step 5 |

## Coming soon and not supported

- **Facebook Pages, Threads, Bluesky:** shown as *coming soon* on the Connect page. They are planned connectors, not available yet.
- **Mastodon, Pinterest** and others: not supported yet. HuhbyteAI accepts third-party connector plugins (a Python package that registers in the `huhqueue.connectors` entry-point group), so a community connector can add them.
- **Importing from Buffer**: see [Other integrations](integrations.md#import-from-buffer).

## Technical details

- Connectors live in `huhqueue/connectors/` (one file per network). App keys come from **Settings → App keys** (encrypted at rest) or `.env` (`INSTAGRAM_APP_ID`, `YOUTUBE_CLIENT_ID`, `X_CLIENT_ID`, `TIKTOK_CLIENT_KEY`, `LINKEDIN_CLIENT_ID`, …; full list in `.env.example`).
- OAuth tokens are encrypted with `HUHQ_SECRET_KEY` (Fernet). The worker refreshes tokens before they expire and warns you when a network needs a reconnect.
- Agents can connect with a pasted token (`channel.connect_token`) or start OAuth (`channel.connect`) and hand the URL to a person.
- The longer developer notes per network are in [CONNECT_INTEGRATIONS.md](../CONNECT_INTEGRATIONS.md).
