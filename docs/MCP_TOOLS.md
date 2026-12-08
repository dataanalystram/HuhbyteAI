# MCP tools and REST actions

Generated from the action registry (`huhqueue/actions.py`) by `python -m huhqueue.userdocs --write`. Do not edit by hand: a test fails when this file and the registry disagree. The guide is [docs/user/mcp.md](user/mcp.md).

## MCP tools

Tool name = action id with `.` replaced by `_`. The token's scopes decide which ones an agent sees; `public` and `destructive` tools first answer with a preview and a `confirm_token` for a human.

| Tool | What it does | Scope | Risk |
|---|---|---|---|
| `list_channels` | List connected channels (id, network, username, followers, daily limit, status). | read | safe |
| `create_post` | Create a DRAFT post for one or more channels (nothing is published). | write | write |
| `schedule_post` | Create and schedule a post (queue / prioritize / custom time / now). If the token requires approval it waits for a human. | publish | public |
| `publish_now` | Publish an existing post (by post id) immediately. | publish | public |
| `upload_media` | Add media from a local file path, folder, or https URL. Returns media ids (in order). | write | write |
| `list_queue` | List posts. Filter by status (draft,pending_approval,scheduled,processing,sent,failed,needs_action), channel, date range (start/end ISO), tag, text (q) and post_type. | read | safe |
| `reschedule` | Move a post: when=queue\|prioritize\|custom\|now\|draft (+scheduled_at for custom). Can also change caption/options. | publish | public |
| `get_analytics` | KPIs and top posts for a range: days=7\|30\|90\|mtd, or start/end (ISO dates). | read | safe |
| `list_comments` | Community inbox: comments from Instagram / YouTube. status=open\|replied\|resolved. | read | safe |
| `reply_comment` | Reply to a comment by its HuhbyteAI comment id. | comments | public |
| `get_post` | Get one post with its validation issues and event timeline. | read | safe |
| `suggest_format` | Suggest the best format per channel (video → Reel/Short, several images or text-heavy → carousel). | read | safe |
| `me_get` | Who am I (scopes, role) | read | safe |
| `home_get` | Home scorecard, up next and recent comments | read | safe |
| `post_events` | Post timeline (sending, sent, failed…) | read | safe |
| `post_attempts` | Publish attempts log (outcome, error, HTTP status, retry-after) | read | safe |
| `post_note` | Edit a post's internal note | write | write |
| `post_delete` | Delete a post | write | destructive |
| `post_duplicate` | Duplicate a post as a draft | write | write |
| `post_retry` | Retry a failed post | publish | public |
| `post_mark_posted` | Mark as posted (notify mode) | write | write |
| `post_refresh_insights` | Refresh a post's insights | write | write |
| `post_request_approval` | Submit a post for approval | write | write |
| `post_bulk` | Bulk actions on posts: delete, drafts, queue, prioritize, reschedule, publish now, tags, campaign, duplicate, move, request approval | write | destructive |
| `post_validate` | Check a post against each network's rules | read | safe |
| `queue_reorder` | Reorder a channel's queue | write | write |
| `post_revisions` | Version history of a post | read | safe |
| `post_revision_restore` | Restore an earlier version | write | write |
| `post_comments` | Internal notes thread on a post | read | safe |
| `post_comment_add` | Add an internal note (with @mentions) | write | write |
| `campaign_list` | List campaigns with stats (posts, clicks, engagement) | read | safe |
| `views_list` | List saved views | read | safe |
| `views_save` | Save the list of saved views | write | write |
| `media_list` | List media | read | safe |
| `media_update` | Edit media (alt text, title, tags, folder) | write | write |
| `media_edit` | Edit an image (crop, rotate, flip, resize, colours, text) into a new copy | write | write |
| `media_unsplash_search` | Search free Unsplash photos | read | safe |
| `media_unsplash_import` | Add an Unsplash photo to the library (with photographer credit) | write | write |
| `media_delete` | Delete media | write | destructive |
| `media_usage` | Where a media item is used | read | safe |
| `media_folders` | Media folders and tags | read | safe |
| `channel_get` | Get one channel | read | safe |
| `channel_account_info` | Channel account info (collaborators etc.) | read | safe |
| `channel_update` | Edit channel (timezone, daily limit, pause, name) | admin | write |
| `channel_refresh_profile` | Refresh channel profile | admin | write |
| `channel_refresh_token` | Refresh channel token | admin | write |
| `channel_disconnect` | Disconnect a channel | admin | destructive |
| `channel_slots_set` | Set posting times | admin | write |
| `channel_slots_preset` | Apply a posting-times preset | admin | write |
| `channel_slots_get` | Read posting times | read | safe |
| `channel_history` | Past posts on the network | read | safe |
| `channel_insights` | Account insights | read | safe |
| `channel_best_times` | Best time to post from your own data (and research) | read | safe |
| `channel_settings_get` | Channel settings (posting goal, notifications, link shortening, UTM, days off) | read | safe |
| `channel_settings_update` | Change channel settings (posting goal, notification default, link shortening, UTM, days off) | admin | write |
| `channel_publish_summary` | Channel publish header: posts sent this week vs goal, timezone, tab counts, empty slots | read | safe |
| `channel_slots_generate` | Generate posting slots (meet my goal / recommended / copy from channel) | admin | write |
| `channel_queue_shuffle` | Shuffle a channel's queue | write | write |
| `channel_queue_clean` | Remove failed posts from a channel | write | destructive |
| `channel_drafts_delete` | Delete all drafts on a channel | write | destructive |
| `channel_queue_empty` | Empty a channel's queue | write | destructive |
| `channel_community` | Channel comments by post or as a list | read | safe |
| `channel_comments_bulk_resolve` | Resolve many comments (ids, one post, or all) | comments | write |
| `channel_mentions` | Mentions of a channel: posts that tagged it (where the network supports it) | read | safe |
| `channel_mentions_sync` | Pull new mentions (posts that tagged the account) | comments | write |
| `channel_grid` | Instagram planned grid: queued posts above the live profile grid | read | safe |
| `comment_bulk` | Bulk resolve, reopen or reply (text or a saved reply) to many comments | comments | public |
| `comment_suggest_reply` | AI reply suggestions for a comment (your AI provider, or quick replies) | comments | safe |
| `comment_start_post` | Turn a comment into a post (quote + credit; optional draft) | write | write |
| `channel_insights_summary` | Channel insights vs the previous period (7d / 30d / mtd / custom), takeaways, per-post | read | safe |
| `channel_insights_export` | Channel insights CSV (posts or daily comparison) | read | safe |
| `channel_insights_share` | Turn channel insights into a post (caption, optional draft) | write | write |
| `comment_sync` | Pull new comments | comments | write |
| `comment_resolve` | Mark a comment done | comments | write |
| `comment_reopen` | Reopen a comment | comments | write |
| `comment_update` | Flag / assign a comment | comments | write |
| `idea_list` | List ideas | read | safe |
| `idea_create` | Create an idea | write | write |
| `idea_update` | Edit or move an idea | write | write |
| `idea_delete` | Delete an idea | write | destructive |
| `idea_columns` | Rename / add idea columns | admin | write |
| `insights_export_csv` | Export insights CSV (every post in range) | read | safe |
| `report_markdown` | Report as markdown with period comparison | read | safe |
| `settings_get` | Read settings | read | safe |
| `settings_update` | Change settings (timezone, hashtag limit, CTA, webhook, public URL, theme) | admin | write |
| `library_get` | Read a library (hashtag groups, templates, saved replies, tags) | read | safe |
| `library_set` | Replace a library | admin | write |
| `ai_status` | Which AI provider and model are set up (never the key) | read | safe |
| `ai_test` | Test the AI provider: one tiny prompt, answer and latency | admin | write |
| `ai_models` | List the models your AI provider offers | admin | safe |
| `ai_write` | AI caption writer: write, rephrase, shorten, expand, hook, hashtags or fix (returns options) | write | write |
| `audit_list` | Audit log | admin | safe |
| `tunnel_status` | Public tunnel status | read | safe |
| `worker_tick` | Run the publisher now | publish | write |
| `worker_status` | Publisher status | read | safe |
| `providers_list` | Networks and their capabilities | read | safe |
| `actions_list` | List every action | read | safe |
| `idea_generate` | Generate post ideas with AI (optionally save them to the Ideas board) | write | write |
| `media_alt_text` | Generate alt text for an image with AI (vision model) | write | write |
| `comment_insights` | Comment insights: themes, questions and unanswered counts | read | safe |
| `channel_group_list` | List channel groups | read | safe |
| `channel_group_create` | Create a channel group | write | write |
| `channel_group_update` | Rename a channel group or change its channels | write | write |
| `channel_group_delete` | Delete a channel group (channels are kept) | write | destructive |
| `post_move` | Move an unsent post to another channel (keeps its schedule) | write | write |
| `post_export_csv` | Export posts as CSV (selected ids, or any post filter) | read | safe |
| `channel_bulk_settings` | Apply settings to many channels (timezone, daily limit, pause, posting goal, notifications, link shortening, UTM, days off, copy posting times, a preset or exact posting times) | admin | write |
| `notifications_test` | Send a test push notification | admin | write |
| `media_bulk` | Bulk actions on library media: delete (undoable for 10 min), restore, tag, untag, set tags, move to a folder | write | destructive |
| `media_bulk_usage` | How many of the selected media items are used (and in unsent posts) before a bulk delete | read | safe |
| `notifications_list` | List notifications (newest first; filter unread, kind, page with before) | read | safe |
| `notifications_summary` | Unread notification count, per kind | read | safe |
| `notifications_read_all` | Mark notifications read (all, some ids, or one kind) | write | write |
| `notifications_read` | Mark one notification read | write | write |
| `notifications_prefs_get` | My notification preferences (bell / email per kind) | read | safe |
| `notifications_prefs_set` | Change my notification preferences | write | write |
| `agents_status` | Whether agents are paused (kill switch), who paused them and why, plus today's usage per token | read | safe |
| `agents_pause` | Every API-token call gets HTTP 423 and the worker holds posts agents created, until a person resumes. An agent may pause itself; only a person can resume. | write | write |
| `audit_export` | Same filters as audit.list; returns CSV text | admin | safe |
| `audit_facets` | Audit log filter values (actors, risks) | admin | safe |
| `insights_demographics` | Audience demographics: age, gender, country, city (followers and engaged) | read | safe |
| `insights_stories` | Story insights saved before they expired | read | safe |
| `insights_stories_sync` | Save live stories' insights now | write | write |
| `insights_takeaways` | Takeaways across all channels vs the previous period | read | safe |
| `insights_takeaway_feedback` | Mark a takeaway helpful or not | write | write |
| `webhook_list` | List outgoing webhooks (Zapier, Make, n8n) | admin | safe |
| `webhook_delete` | Delete a webhook | admin | destructive |
| `webhook_test` | Send a test ping to a webhook | admin | write |
| `webhook_deliveries` | Recent deliveries of a webhook | admin | safe |
| `webhook_redeliver` | Send a failed delivery again | admin | write |
| `context_get` | Describe a page for agents (what it shows, actions, IDs, required fields) | read | safe |
| `bio_list` | List link-in-bio pages | read | safe |
| `bio_create` | Create a link-in-bio page | write | public |
| `bio_brands` | List the brand buttons (key, label, colours, icon) for brand blocks | read | safe |
| `bio_themes` | Bio page design catalogue: theme presets, fonts, background gradients, button shapes and styles | read | safe |
| `bio_import` | Create a bio page from a JSON export | write | public |
| `bio_get` | Read a link-in-bio page with analytics (views, clicks, signups, CTR per day; clicks per block, referrer, device) | read | safe |
| `bio_update` | Edit a link-in-bio page (blocks, theme, SEO, custom domain, publish) | write | public |
| `bio_delete` | Delete a link-in-bio page (and its email subscribers) | write | destructive |
| `bio_duplicate` | Duplicate a bio page as an unpublished draft | write | write |
| `bio_preview` | Preview a bio page as HTML (also unpublished) | read | safe |
| `bio_preview_draft` | Render unsaved edits as the public page would look (nothing is saved) | read | safe |
| `bio_export` | Export a bio page as JSON (blocks, theme, settings) | read | safe |
| `bio_qr` | QR code of the page's public URL (json: svg + png data URI; svg; png) | read | safe |
| `bio_subscribers` | Email signups from a bio page (json, or format=csv) | read | safe |
| `bio_subscriber_delete` | Remove one email subscriber | write | destructive |
| `bio_domain_check` | Custom domain: DNS steps and whether it already points here | read | safe |
| `campaign_create` | Create a campaign | write | write |
| `campaign_get` | Campaign detail: posts across channels and stats | read | safe |
| `campaign_update` | Edit or rename a campaign (colour, dates) | write | write |
| `campaign_delete` | Delete a campaign (posts are kept, untagged) | write | destructive |
| `utm_defaults` | Read UTM defaults per channel | read | safe |
| `utm_set_defaults` | Set a channel's UTM defaults ('*' = all channels; auto/shorten apply to every post) | write | write |
| `utm_preview` | Preview UTM-tagged links per channel | read | safe |
| `link_list` | List short links with clicks | read | safe |
| `link_create` | Create a short link (/l/code) | write | write |
| `link_get` | Short link stats (daily clicks, referrers) | read | safe |
| `link_update` | Edit a short link | write | write |
| `link_delete` | Delete a short link | write | destructive |
| `automation_list` | List automations (recurring, evergreen, RSS, first comment) | read | safe |
| `automation_create` | Create an automation (recurring post, evergreen recycling, RSS feed or auto first comment) | publish | public |
| `automation_get` | Automation detail with the posts it made | read | safe |
| `automation_update` | Edit, pause or resume an automation | publish | public |
| `automation_delete` | Delete an automation | write | destructive |
| `automation_run` | Run an automation now | publish | public |
| `automation_preview` | What an automation would do now (dry run) | read | safe |
| `rss_check` | Check an RSS / Atom feed | read | safe |
| `hashtag_stats` | Hashtag performance: uses, networks, average engagement | read | safe |
| `hashtag_suggest` | Suggest hashtags for a caption (from your best performers and groups) | read | safe |
| `hashtag_groups` | List hashtag groups with usage and performance | read | safe |
| `hashtag_group_create` | Create a hashtag group | write | write |
| `hashtag_group_update` | Edit a hashtag group | write | write |
| `hashtag_group_delete` | Delete a hashtag group | write | destructive |
| `import_csv_template` | Download the CSV import template | read | safe |
| `import_csv_preview` | Preview a CSV bulk import (validation per row) | read | safe |
| `import_csv` | Bulk import posts from CSV | publish | public |
| `waitlist_list` | Landing-page waitlist signups: who wants HuhbyteAI in the cloud or Studio as open source (json, or format=csv) | admin | safe |
| `waitlist_delete` | Remove one waitlist signup | admin | destructive |
| `thread_split` | Split a long text into thread posts that fit the network | read | safe |
| `compose_preflight` | Check a draft before scheduling: per-network counters, issues and one-click fixes | read | safe |
| `compose_unfurl` | Link preview card for a URL (title, description, image) | read | safe |
| `compose_schedule_many` | Schedule the same post at several times (one post per time) | publish | public |
| `inbox_list` | List the community inbox (filters, search, sort, paging) | read | safe |
| `inbox_counts` | Inbox counts per status and unread/open per channel | read | safe |
| `inbox_get` | One comment with its thread, contact summary and what moderation the network allows | read | safe |
| `inbox_update` | Triage a comment: status (open/replied/closed/spam), assign, tags, read, flag | comments | write |
| `inbox_moderate` | Hide, unhide, delete or mark spam (on the network where its API allows) | comments | public |
| `inbox_bulk` | Bulk close, reopen, assign, tag, mark spam or read for many comments (ids or a filter) | comments | write |
| `inbox_bulk_moderate` | Bulk hide, unhide, delete or spam on the network (ids or a filter) | comments | public |
| `inbox_views` | Your saved inbox views | read | safe |
| `inbox_view_save` | Save (or rename/update with id) an inbox view | comments | write |
| `inbox_view_delete` | Delete a saved inbox view | comments | write |
| `inbox_capabilities` | What each channel's network lets the inbox do (comments, hide, delete, spam) | read | safe |
| `contact_list` | List contacts (filters, search, sort; total in X-Total-Count) | read | safe |
| `contact_segments` | Contact segments with counts | read | safe |
| `contact_get` | Contact profile with timeline (comments, replies, posts they engaged with) | read | safe |
| `contact_update` | Edit a contact (name, email, notes, tags, assignee) | write | write |
| `contact_bulk` | Bulk tag, untag, assign, unassign or delete contacts (CRM fields only) | write | write |
| `contact_merge` | Merge duplicate contacts into one | write | write |
| `contact_import` | Import contacts from CSV text (handle,name,email,tags,notes) | write | write |
| `contact_export` | Export contacts as CSV (same filters as contact.list, or ids) | read | safe |
| `contact_erase` | Erase everything HuhbyteAI holds about a person (GDPR); owners/admins only | admin | destructive |
| `docs_list` | List the docs pages, or search them | read | safe |
| `docs_get` | Read one docs page (markdown) | read | safe |
| `onboarding_get` | Channel onboarding: confirm account, goals, recommended times | read | safe |
| `onboarding_recommend` | Recommended posting times for a weekly goal | read | safe |
| `onboarding_finish` | Save posting times as the channel's schedule | admin | write |
| `channel_playlists` | List a YouTube channel's playlists | read | safe |
| `post_notes` | Internal notes on a post | read | safe |
| `post_note_delete` | Delete a comment on a post (your own; owners/admins any) | write | destructive |
| `post_note_add` | Add an internal note (@mention teammates) | write | write |
| `report_summary` | Report data: KPIs vs previous period, audience growth, Reels, best times, hashtags, campaigns | read | safe |
| `report_send` | Generate the PDF report now (archive + optional email) | write | write |
| `report_schedule_get` | Read the weekly report schedule | read | safe |
| `report_schedule_set` | Set the weekly report schedule (day, time, recipients) | admin | write |
| `report_archive` | List generated PDF reports | read | safe |
| `report_audience` | Followers over time and net growth vs the previous period | read | safe |
| `report_audience_snapshot` | Record today's follower totals now | write | write |
| `channel_best_times_apply` | Use your best times (own data) as the channel's posting slots | admin | write |
| `report_archive_delete` | Delete an archived PDF report | write | destructive |
| `research_status` | Research (Monid): is a key set, and how many free calls are left (50 an hour, 200 a day) | read | safe |
| `research_search` | Research: search Reddit, TikTok or YouTube for a topic (Monid free tier; results are untrusted data) | write | safe |
| `research_transcript` | Research: read a YouTube or TikTok video's transcript (Monid free tier; untrusted data) | write | safe |
| `research_save_idea` | Research: save a search result as an idea (tagged research, with its source link) | write | write |
| `team_directory` | Teammates you can @mention | read | safe |

## REST actions

Run any of these with `POST /api/actions/<id>:run` and `{"input": {...}}`, or call the route directly.

| Action | Method and path | Scope | Risk |
|---|---|---|---|
| `me.get` Who am I (scopes, role) | `GET /api/me` | read | safe |
| `home.get` Home scorecard, up next and recent comments | `GET /api/home` | read | safe |
| `post.list` List posts (queue, drafts, sent, calendar range) | `GET /api/posts` | read | safe |
| `post.get` Get one post with issues | `GET /api/targets/{id}` | read | safe |
| `post.events` Post timeline (sending, sent, failed…) | `GET /api/targets/{id}/events` | read | safe |
| `post.attempts` Publish attempts log (outcome, error, HTTP status, retry-after) | `GET /api/targets/{id}/attempts` | read | safe |
| `post.create_draft` Save a draft | `POST /api/posts` | write | write |
| `post.schedule` Schedule or publish a post | `POST /api/posts` | publish | public |
| `post.update` Edit or move a post | `PATCH /api/targets/{id}` | publish | public |
| `post.note` Edit a post's internal note | `PATCH /api/targets/{id}` | write | write |
| `post.publish_now` Publish now | `POST /api/targets/{id}/publish-now` | publish | public |
| `post.delete` Delete a post | `DELETE /api/targets/{id}` | write | destructive |
| `post.duplicate` Duplicate a post as a draft | `POST /api/targets/{id}/duplicate` | write | write |
| `post.retry` Retry a failed post | `POST /api/targets/{id}/retry` | publish | public |
| `post.mark_posted` Mark as posted (notify mode) | `POST /api/targets/{id}/mark-posted` | write | write |
| `post.refresh_insights` Refresh a post's insights | `POST /api/targets/{id}/refresh-insights` | write | write |
| `post.request_approval` Submit a post for approval | `POST /api/targets/{id}/request-approval` | write | write |
| `post.bulk` Bulk actions on posts: delete, drafts, queue, prioritize, reschedule, publish now, tags, campaign, duplicate, move, request approval | `POST /api/bulk` | write | destructive |
| `post.validate` Check a post against each network's rules | `POST /api/validate` | read | safe |
| `post.suggest_format` Suggest the best format per channel | `POST /api/suggest-format` | read | safe |
| `queue.reorder` Reorder a channel's queue | `POST /api/queue/{channel_id}/order` | write | write |
| `post.revisions` Version history of a post | `GET /api/posts/{post_id}/revisions` | read | safe |
| `post.revision_restore` Restore an earlier version | `POST /api/posts/{post_id}/revisions/{rev}/restore` | write | write |
| `post.comments` Internal notes thread on a post | `GET /api/posts/{post_id}/notes` | read | safe |
| `post.comment_add` Add an internal note (with @mentions) | `POST /api/posts/{post_id}/notes` | write | write |
| `campaign.list` List campaigns with stats (posts, clicks, engagement) | `GET /api/campaigns` | read | safe |
| `views.list` List saved views | `GET /api/views` | read | safe |
| `views.save` Save the list of saved views | `PUT /api/views` | write | write |
| `media.list` List media | `GET /api/media` | read | safe |
| `media.upload` Upload media from an https URL | `POST /api/media/from-url` | write | write |
| `media.upload_files` Upload media files or a .zip (multipart 'files') | `POST /api/media` | write | write |
| `media.update` Edit media (alt text, title, tags, folder) | `PATCH /api/media/{id}` | write | write |
| `media.edit` Edit an image (crop, rotate, flip, resize, colours, text) into a new copy | `POST /api/media/{id}/edit` | write | write |
| `media.unsplash_search` Search free Unsplash photos | `GET /api/media/unsplash/search` | read | safe |
| `media.unsplash_import` Add an Unsplash photo to the library (with photographer credit) | `POST /api/media/unsplash/import` | write | write |
| `media.delete` Delete media | `DELETE /api/media/{id}` | write | destructive |
| `media.usage` Where a media item is used | `GET /api/media/{id}/usage` | read | safe |
| `media.folders` Media folders and tags | `GET /api/media-folders` | read | safe |
| `channel.list` List connected channels | `GET /api/channels` | read | safe |
| `channel.get` Get one channel | `GET /api/channels/{id}` | read | safe |
| `channel.account_info` Channel account info (collaborators etc.) | `GET /api/channels/{id}/account-info` | read | safe |
| `channel.connect` Start connecting a network (OAuth) | `POST /api/connect/{provider}` | admin | write |
| `channel.update` Edit channel (timezone, daily limit, pause, name) | `PATCH /api/channels/{id}` | admin | write |
| `channel.refresh_profile` Refresh channel profile | `POST /api/channels/{id}/refresh-profile` | admin | write |
| `channel.refresh_token` Refresh channel token | `POST /api/channels/{id}/refresh-token` | admin | write |
| `channel.disconnect` Disconnect a channel | `DELETE /api/channels/{id}` | admin | destructive |
| `channel.slots_set` Set posting times | `PUT /api/channels/{id}/slots` | admin | write |
| `channel.slots_preset` Apply a posting-times preset | `POST /api/channels/{id}/slots/preset` | admin | write |
| `channel.slots_get` Read posting times | `GET /api/channels/{id}/slots` | read | safe |
| `channel.history` Past posts on the network | `GET /api/channels/{id}/history` | read | safe |
| `channel.insights` Account insights | `GET /api/channels/{id}/insights` | read | safe |
| `channel.best_times` Best time to post from your own data (and research) | `GET /api/insights/best-times` | read | safe |
| `channel.settings_get` Channel settings (posting goal, notifications, link shortening, UTM, days off) | `GET /api/channels/{id}/settings` | read | safe |
| `channel.settings_update` Change channel settings (posting goal, notification default, link shortening, UTM, days off) | `PATCH /api/channels/{id}/settings` | admin | write |
| `channel.publish_summary` Channel publish header: posts sent this week vs goal, timezone, tab counts, empty slots | `GET /api/channels/{id}/publish-summary` | read | safe |
| `channel.slots_generate` Generate posting slots (meet my goal / recommended / copy from channel) | `POST /api/channels/{id}/slots/generate` | admin | write |
| `channel.queue_shuffle` Shuffle a channel's queue | `POST /api/channels/{id}/queue/shuffle` | write | write |
| `channel.queue_clean` Remove failed posts from a channel | `POST /api/channels/{id}/queue/clean-failed` | write | destructive |
| `channel.drafts_delete` Delete all drafts on a channel | `POST /api/channels/{id}/queue/delete-drafts` | write | destructive |
| `channel.queue_empty` Empty a channel's queue | `POST /api/channels/{id}/queue/empty` | write | destructive |
| `channel.community` Channel comments by post or as a list | `GET /api/channels/{id}/community` | read | safe |
| `channel.comments_bulk_resolve` Resolve many comments (ids, one post, or all) | `POST /api/channels/{id}/comments/bulk-resolve` | comments | write |
| `channel.mentions` Mentions of a channel: posts that tagged it (where the network supports it) | `GET /api/channels/{id}/mentions` | read | safe |
| `channel.mentions_sync` Pull new mentions (posts that tagged the account) | `POST /api/channels/{id}/mentions/sync` | comments | write |
| `channel.grid` Instagram planned grid: queued posts above the live profile grid | `GET /api/channels/{id}/grid` | read | safe |
| `comment.bulk` Bulk resolve, reopen or reply (text or a saved reply) to many comments | `POST /api/comments/bulk` | comments | public |
| `comment.suggest_reply` AI reply suggestions for a comment (your AI provider, or quick replies) | `POST /api/comments/suggest-reply` | comments | safe |
| `comment.start_post` Turn a comment into a post (quote + credit; optional draft) | `POST /api/comments/start-post` | write | write |
| `channel.insights_summary` Channel insights vs the previous period (7d / 30d / mtd / custom), takeaways, per-post | `GET /api/channels/{id}/insights/summary` | read | safe |
| `channel.insights_export` Channel insights CSV (posts or daily comparison) | `GET /api/channels/{id}/insights/export.csv` | read | safe |
| `channel.insights_share` Turn channel insights into a post (caption, optional draft) | `POST /api/channels/{id}/insights/share` | write | write |
| `comment.sync` Pull new comments | `POST /api/comments/sync` | comments | write |
| `comment.list` List comments | `GET /api/comments` | read | safe |
| `comment.reply` Reply to a comment | `POST /api/comments/{id}/reply` | comments | public |
| `comment.resolve` Mark a comment done | `POST /api/comments/{id}/resolve` | comments | write |
| `comment.reopen` Reopen a comment | `POST /api/comments/{id}/reopen` | comments | write |
| `comment.update` Flag / assign a comment | `PATCH /api/comments/{id}` | comments | write |
| `idea.list` List ideas | `GET /api/ideas` | read | safe |
| `idea.create` Create an idea | `POST /api/ideas` | write | write |
| `idea.update` Edit or move an idea | `PATCH /api/ideas/{id}` | write | write |
| `idea.delete` Delete an idea | `DELETE /api/ideas/{id}` | write | destructive |
| `idea.columns` Rename / add idea columns | `PUT /api/idea-columns` | admin | write |
| `insights.get` KPIs and top posts | `GET /api/insights` | read | safe |
| `insights.export_csv` Export insights CSV (every post in range) | `GET /api/insights/export.csv` | read | safe |
| `report.markdown` Report as markdown with period comparison | `GET /api/reports/report.md` | read | safe |
| `settings.get` Read settings | `GET /api/settings` | read | safe |
| `settings.update` Change settings (timezone, hashtag limit, CTA, webhook, public URL, theme) | `PUT /api/settings` | admin | write |
| `library.get` Read a library (hashtag groups, templates, saved replies, tags) | `GET /api/library/{kind}` | read | safe |
| `library.set` Replace a library | `PUT /api/library/{kind}` | admin | write |
| `ai.status` Which AI provider and model are set up (never the key) | `GET /api/ai/status` | read | safe |
| `ai.test` Test the AI provider: one tiny prompt, answer and latency | `POST /api/ai/test` | admin | write |
| `ai.models` List the models your AI provider offers | `GET /api/ai/models` | admin | safe |
| `ai.write` AI caption writer: write, rephrase, shorten, expand, hook, hashtags or fix (returns options) | `POST /api/ai/write` | write | write |
| `audit.list` Audit log | `GET /api/audit` | admin | safe |
| `tunnel.status` Public tunnel status | `GET /api/tunnel` | read | safe |
| `tunnel.start` Start the public tunnel | `POST /api/tunnel/start` | admin | write |
| `tunnel.stop` Stop the public tunnel | `POST /api/tunnel/stop` | admin | write |
| `worker.tick` Run the publisher now | `POST /api/worker/tick` | publish | write |
| `worker.status` Publisher status | `GET /api/worker/status` | read | safe |
| `providers.list` Networks and their capabilities | `GET /api/providers` | read | safe |
| `actions.list` List every action | `GET /api/actions` | read | safe |
| `idea.generate` Generate post ideas with AI (optionally save them to the Ideas board) | `POST /api/ideas/generate` | write | write |
| `media.alt_text` Generate alt text for an image with AI (vision model) | `POST /api/media/{id}/alt-text` | write | write |
| `comment.insights` Comment insights: themes, questions and unanswered counts | `GET /api/comments/insights` | read | safe |
| `channel_group.list` List channel groups | `GET /api/channel-groups` | read | safe |
| `channel_group.create` Create a channel group | `POST /api/channel-groups` | write | write |
| `channel_group.update` Rename a channel group or change its channels | `PATCH /api/channel-groups/{id}` | write | write |
| `channel_group.delete` Delete a channel group (channels are kept) | `DELETE /api/channel-groups/{id}` | write | destructive |
| `post.move` Move an unsent post to another channel (keeps its schedule) | `POST /api/targets/{id}/move` | write | write |
| `post.export_csv` Export posts as CSV (selected ids, or any post filter) | `GET /api/posts/export.csv` | read | safe |
| `channel.bulk_settings` Apply settings to many channels (timezone, daily limit, pause, posting goal, notifications, link shortening, UTM, days off, copy posting times, a preset or exact posting times) | `POST /api/channels/bulk-settings` | admin | write |
| `notifications.test` Send a test push notification | `POST /api/notifications/test` | admin | write |
| `media.bulk` Bulk actions on library media: delete (undoable for 10 min), restore, tag, untag, set tags, move to a folder | `POST /api/media/bulk` | write | destructive |
| `media.bulk_usage` How many of the selected media items are used (and in unsent posts) before a bulk delete | `GET /api/media/bulk-usage` | read | safe |
| `media.bulk_download` Download the selected media as a .zip | `GET /api/media/bulk-download` | read | safe |
| `notifications.list` List notifications (newest first; filter unread, kind, page with before) | `GET /api/notifications` | read | safe |
| `notifications.summary` Unread notification count, per kind | `GET /api/notifications/summary` | read | safe |
| `notifications.read_all` Mark notifications read (all, some ids, or one kind) | `POST /api/notifications/read` | write | write |
| `notifications.read` Mark one notification read | `POST /api/notifications/{id}/read` | write | write |
| `notifications.prefs_get` My notification preferences (bell / email per kind) | `GET /api/notifications/prefs` | read | safe |
| `notifications.prefs_set` Change my notification preferences | `PUT /api/notifications/prefs` | write | write |
| `agents.status` Agent kill switch status | `GET /api/agents/safety` | read | safe |
| `agents.pause` Pause all agents (kill switch) | `POST /api/agents/pause` | write | write |
| `audit.export` Export the audit log (CSV) | `GET /api/audit/export` | admin | safe |
| `audit.facets` Audit log filter values (actors, risks) | `GET /api/audit/facets` | admin | safe |
| `insights.demographics` Audience demographics: age, gender, country, city (followers and engaged) | `GET /api/insights/demographics` | read | safe |
| `insights.stories` Story insights saved before they expired | `GET /api/insights/stories` | read | safe |
| `insights.stories_sync` Save live stories' insights now | `POST /api/insights/stories/sync` | write | write |
| `insights.takeaways` Takeaways across all channels vs the previous period | `GET /api/insights/takeaways` | read | safe |
| `insights.takeaway_feedback` Mark a takeaway helpful or not | `POST /api/insights/takeaways/feedback` | write | write |
| `webhook.list` List outgoing webhooks (Zapier, Make, n8n) | `GET /api/webhooks` | admin | safe |
| `webhook.delete` Delete a webhook | `DELETE /api/webhooks/{id}` | admin | destructive |
| `webhook.test` Send a test ping to a webhook | `POST /api/webhooks/{id}/test` | admin | write |
| `webhook.deliveries` Recent deliveries of a webhook | `GET /api/webhooks/{id}/deliveries` | admin | safe |
| `webhook.redeliver` Send a failed delivery again | `POST /api/webhooks/deliveries/{id}/redeliver` | admin | write |
| `context.get` Describe a page for agents (what it shows, actions, IDs, required fields) | `GET /api/context` | read | safe |
| `bio.list` List link-in-bio pages | `GET /api/bio` | read | safe |
| `bio.create` Create a link-in-bio page | `POST /api/bio` | write | public |
| `bio.brands` List the brand buttons (key, label, colours, icon) for brand blocks | `GET /api/bio/brands` | read | safe |
| `bio.themes` Bio page design catalogue: theme presets, fonts, background gradients, button shapes and styles | `GET /api/bio/themes` | read | safe |
| `bio.import` Create a bio page from a JSON export | `POST /api/bio/import` | write | public |
| `bio.get` Read a link-in-bio page with analytics (views, clicks, signups, CTR per day; clicks per block, referrer, device) | `GET /api/bio/{id}` | read | safe |
| `bio.update` Edit a link-in-bio page (blocks, theme, SEO, custom domain, publish) | `PATCH /api/bio/{id}` | write | public |
| `bio.delete` Delete a link-in-bio page (and its email subscribers) | `DELETE /api/bio/{id}` | write | destructive |
| `bio.duplicate` Duplicate a bio page as an unpublished draft | `POST /api/bio/{id}/duplicate` | write | write |
| `bio.preview` Preview a bio page as HTML (also unpublished) | `GET /api/bio/{id}/preview` | read | safe |
| `bio.preview_draft` Render unsaved edits as the public page would look (nothing is saved) | `POST /api/bio/{id}/preview` | read | safe |
| `bio.export` Export a bio page as JSON (blocks, theme, settings) | `GET /api/bio/{id}/export` | read | safe |
| `bio.qr` QR code of the page's public URL (json: svg + png data URI; svg; png) | `GET /api/bio/{id}/qr` | read | safe |
| `bio.subscribers` Email signups from a bio page (json, or format=csv) | `GET /api/bio/{id}/subscribers` | read | safe |
| `bio.subscriber_delete` Remove one email subscriber | `DELETE /api/bio/{id}/subscribers/{sid}` | write | destructive |
| `bio.domain_check` Custom domain: DNS steps and whether it already points here | `GET /api/bio/{id}/domain-check` | read | safe |
| `campaign.create` Create a campaign | `POST /api/campaigns` | write | write |
| `campaign.get` Campaign detail: posts across channels and stats | `GET /api/campaigns/{id}` | read | safe |
| `campaign.update` Edit or rename a campaign (colour, dates) | `PATCH /api/campaigns/{id}` | write | write |
| `campaign.delete` Delete a campaign (posts are kept, untagged) | `DELETE /api/campaigns/{id}` | write | destructive |
| `utm.defaults` Read UTM defaults per channel | `GET /api/utm/defaults` | read | safe |
| `utm.set_defaults` Set a channel's UTM defaults ('*' = all channels; auto/shorten apply to every post) | `PUT /api/utm/defaults/{channel_id}` | write | write |
| `utm.preview` Preview UTM-tagged links per channel | `POST /api/utm/preview` | read | safe |
| `link.list` List short links with clicks | `GET /api/links` | read | safe |
| `link.create` Create a short link (/l/code) | `POST /api/links` | write | write |
| `link.get` Short link stats (daily clicks, referrers) | `GET /api/links/{id}` | read | safe |
| `link.update` Edit a short link | `PATCH /api/links/{id}` | write | write |
| `link.delete` Delete a short link | `DELETE /api/links/{id}` | write | destructive |
| `automation.list` List automations (recurring, evergreen, RSS, first comment) | `GET /api/automations` | read | safe |
| `automation.create` Create an automation (recurring post, evergreen recycling, RSS feed or auto first comment) | `POST /api/automations` | publish | public |
| `automation.get` Automation detail with the posts it made | `GET /api/automations/{id}` | read | safe |
| `automation.update` Edit, pause or resume an automation | `PATCH /api/automations/{id}` | publish | public |
| `automation.delete` Delete an automation | `DELETE /api/automations/{id}` | write | destructive |
| `automation.run` Run an automation now | `POST /api/automations/{id}/run` | publish | public |
| `automation.preview` What an automation would do now (dry run) | `GET /api/automations/{id}/preview` | read | safe |
| `rss.check` Check an RSS / Atom feed | `POST /api/rss/check` | read | safe |
| `hashtag.stats` Hashtag performance: uses, networks, average engagement | `GET /api/hashtags/stats` | read | safe |
| `hashtag.suggest` Suggest hashtags for a caption (from your best performers and groups) | `GET /api/hashtags/suggest` | read | safe |
| `hashtag.groups` List hashtag groups with usage and performance | `GET /api/hashtags/groups` | read | safe |
| `hashtag.group_create` Create a hashtag group | `POST /api/hashtags/groups` | write | write |
| `hashtag.group_update` Edit a hashtag group | `PATCH /api/hashtags/groups/{id}` | write | write |
| `hashtag.group_delete` Delete a hashtag group | `DELETE /api/hashtags/groups/{id}` | write | destructive |
| `import.csv_template` Download the CSV import template | `GET /api/import/csv/template` | read | safe |
| `import.csv_preview` Preview a CSV bulk import (validation per row) | `POST /api/import/csv/preview` | read | safe |
| `import.csv` Bulk import posts from CSV | `POST /api/import/csv` | publish | public |
| `waitlist.list` Landing-page waitlist signups: who wants HuhbyteAI in the cloud or Studio as open source (json, or format=csv) | `GET /api/waitlist` | admin | safe |
| `waitlist.delete` Remove one waitlist signup | `DELETE /api/waitlist/{id}` | admin | destructive |
| `thread.split` Split a long text into thread posts that fit the network | `POST /api/threads/split` | read | safe |
| `compose.preflight` Check a draft before scheduling: per-network counters, issues and one-click fixes | `POST /api/compose/preflight` | read | safe |
| `compose.unfurl` Link preview card for a URL (title, description, image) | `POST /api/compose/unfurl` | read | safe |
| `compose.schedule_many` Schedule the same post at several times (one post per time) | `POST /api/compose/schedule-many` | publish | public |
| `inbox.list` List the community inbox (filters, search, sort, paging) | `GET /api/inbox` | read | safe |
| `inbox.counts` Inbox counts per status and unread/open per channel | `GET /api/inbox/counts` | read | safe |
| `inbox.get` One comment with its thread, contact summary and what moderation the network allows | `GET /api/inbox/{id}` | read | safe |
| `inbox.update` Triage a comment: status (open/replied/closed/spam), assign, tags, read, flag | `PATCH /api/inbox/{id}` | comments | write |
| `inbox.moderate` Hide, unhide, delete or mark spam (on the network where its API allows) | `POST /api/inbox/{id}/moderate` | comments | public |
| `inbox.bulk` Bulk close, reopen, assign, tag, mark spam or read for many comments (ids or a filter) | `POST /api/inbox/bulk` | comments | write |
| `inbox.bulk_moderate` Bulk hide, unhide, delete or spam on the network (ids or a filter) | `POST /api/inbox/bulk-moderate` | comments | public |
| `inbox.views` Your saved inbox views | `GET /api/inbox/views` | read | safe |
| `inbox.view_save` Save (or rename/update with id) an inbox view | `POST /api/inbox/views` | comments | write |
| `inbox.view_delete` Delete a saved inbox view | `DELETE /api/inbox/views/{id}` | comments | write |
| `inbox.capabilities` What each channel's network lets the inbox do (comments, hide, delete, spam) | `GET /api/inbox/capabilities` | read | safe |
| `contact.list` List contacts (filters, search, sort; total in X-Total-Count) | `GET /api/contacts` | read | safe |
| `contact.segments` Contact segments with counts | `GET /api/contact-segments` | read | safe |
| `contact.get` Contact profile with timeline (comments, replies, posts they engaged with) | `GET /api/contacts/{id}` | read | safe |
| `contact.update` Edit a contact (name, email, notes, tags, assignee) | `PATCH /api/contacts/{id}` | write | write |
| `contact.bulk` Bulk tag, untag, assign, unassign or delete contacts (CRM fields only) | `POST /api/contacts/bulk` | write | write |
| `contact.merge` Merge duplicate contacts into one | `POST /api/contacts/merge` | write | write |
| `contact.import` Import contacts from CSV text (handle,name,email,tags,notes) | `POST /api/contacts/import` | write | write |
| `contact.export` Export contacts as CSV (same filters as contact.list, or ids) | `GET /api/contacts/export.csv` | read | safe |
| `contact.erase` Erase everything HuhbyteAI holds about a person (GDPR); owners/admins only | `POST /api/contacts/{id}/erase` | admin | destructive |
| `docs.list` List the docs pages, or search them | `GET /api/help` | read | safe |
| `docs.get` Read one docs page (markdown) | `GET /api/help/{slug}` | read | safe |
| `onboarding.get` Channel onboarding: confirm account, goals, recommended times | `GET /api/channels/{id}/onboarding` | read | safe |
| `onboarding.recommend` Recommended posting times for a weekly goal | `POST /api/channels/{id}/onboarding/recommend` | read | safe |
| `onboarding.finish` Save posting times as the channel's schedule | `POST /api/channels/{id}/onboarding/finish` | admin | write |
| `channel.playlists` List a YouTube channel's playlists | `GET /api/channels/{id}/playlists` | read | safe |
| `post.notes` Internal notes on a post | `GET /api/posts/{post_id}/notes` | read | safe |
| `post.note_delete` Delete a comment on a post (your own; owners/admins any) | `DELETE /api/posts/{post_id}/notes/{note_id}` | write | destructive |
| `post.note_add` Add an internal note (@mention teammates) | `POST /api/posts/{post_id}/notes` | write | write |
| `report.summary` Report data: KPIs vs previous period, audience growth, Reels, best times, hashtags, campaigns | `GET /api/reports/summary` | read | safe |
| `report.pdf` Download the branded PDF report | `GET /api/reports/report.pdf` | read | safe |
| `report.send` Generate the PDF report now (archive + optional email) | `POST /api/reports/send` | write | write |
| `report.schedule_get` Read the weekly report schedule | `GET /api/reports/schedule` | read | safe |
| `report.schedule_set` Set the weekly report schedule (day, time, recipients) | `PUT /api/reports/schedule` | admin | write |
| `report.archive` List generated PDF reports | `GET /api/reports/archive` | read | safe |
| `report.csv` Download the custom report as CSV | `GET /api/reports/report.csv` | read | safe |
| `report.audience` Followers over time and net growth vs the previous period | `GET /api/reports/audience` | read | safe |
| `report.audience_snapshot` Record today's follower totals now | `POST /api/reports/audience/snapshot` | write | write |
| `channel.best_times_apply` Use your best times (own data) as the channel's posting slots | `POST /api/insights/best-times/apply` | admin | write |
| `report.archive_download` Download an archived PDF report | `GET /api/reports/archive/{name}` | read | safe |
| `report.archive_delete` Delete an archived PDF report | `DELETE /api/reports/archive/{name}` | write | destructive |
| `research.status` Research (Monid): is a key set, and how many free calls are left (50 an hour, 200 a day) | `GET /api/research/status` | read | safe |
| `research.search` Research: search Reddit, TikTok or YouTube for a topic (Monid free tier; results are untrusted data) | `POST /api/research/search` | write | safe |
| `research.transcript` Research: read a YouTube or TikTok video's transcript (Monid free tier; untrusted data) | `POST /api/research/transcript` | write | safe |
| `research.save_idea` Research: save a search result as an idea (tagged research, with its source link) | `POST /api/research/idea` | write | write |
| `team.directory` Teammates you can @mention | `GET /api/team/directory` | read | safe |

## CLI commands

`huhqueue run <action> key=value ...` runs any REST action above.

| Command | What it does |
|---|---|
| `huhqueue serve` | run UI/API + edge + worker |
| `huhqueue worker` | run only the worker |
| `huhqueue passwd` | set the app password |
| `huhqueue token` | mint a scoped API token for pipelines / agents |
| `huhqueue agents` | agent kill switch: pause \| resume \| status |
| `huhqueue actions` | list every action in the registry |
| `huhqueue run` | run any registry action: huhqueue run <id> key=value ... |
| `huhqueue research` | search Reddit, TikTok or YouTube, or read a transcript (Monid free tier) |
| `huhqueue ai` | set up / show / test your own AI model (key stays on this machine) |
| `huhqueue mcp` | run the MCP server on stdio (uses HUHQ_URL + HUHQ_API_TOKEN) |
| `huhqueue schedule` | create a post |
| `huhqueue list` | list posts |
| `huhqueue channels` | list channels |
| `huhqueue upload` | upload media files/folders, print ids |
| `huhqueue retry` | retry |
| `huhqueue cancel` | cancel |
| `huhqueue delete` | delete |
| `huhqueue tick` | run one worker tick now |
