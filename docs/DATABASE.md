# HuhQueue database

The single source of truth for the schema is `huhqueue/models.py` (SQLAlchemy 2.0). This document explains it; the
table reference at the end is generated from the models (`python scripts/schema_doc.py`, checked by
`tests/test_db_schema.py`), so it cannot drift.

## Store

| | |
|---|---|
| Engine | **SQLite only.** `config.db_url` is always `sqlite:///$HUHQ_DATA_DIR/huhqueue.db` (default `./data`). There is no Postgres option today: the engine is built with SQLite-only `connect_args`, the pragmas and migration runner are SQLite-specific, and migration 0020 refuses other dialects. Adding Postgres would need a `HUHQ_DATABASE_URL`, dialect-neutral migrations (or Alembic), and `JSONB` + native `CHECK`s; the constraints below are written so they translate 1:1. |
| File layout | `data/huhqueue.db` (+ `-wal`, `-shm`), media files in `data/media/`, the Fernet key in `data/secret.key` (or `HUHQ_SECRET_KEY`). Back up the key with the database, or encrypted columns become unreadable. |
| Connection pragmas (`db.py`, every pooled connection) | `journal_mode=WAL` (readers never block the writer), `foreign_keys=ON` (SQLite's default is OFF), `busy_timeout=30000` + driver `timeout=30` (a second writer waits instead of failing), `synchronous=NORMAL` (safe in WAL: a power cut can lose only the last commit, never corrupt). Checked by `test_pragmas`. |
| Processes | `huhqueue serve` (API + worker thread) and optionally `huhqueue worker` share the file. SQLite allows one writer at a time; WAL + busy_timeout make that a short wait. |

## Entity relationships

```mermaid
erDiagram
    channels ||--o{ slots : "CASCADE"
    channels ||--o{ post_targets : "CASCADE"
    channels ||--o{ comments : "CASCADE"
    channels ||--o{ follower_snapshots : "CASCADE"
    channels ||--o{ story_snapshots : "CASCADE"
    channels ||--o{ publish_attempts : "CASCADE"
    channels ||--o{ events : "CASCADE"
    posts ||--o{ post_targets : "CASCADE"
    posts ||--o{ revisions : "CASCADE"
    posts ||--o{ post_notes : "CASCADE"
    ideas |o--o{ posts : "SET NULL"
    post_targets ||--o{ publish_attempts : "CASCADE"
    post_targets |o--o{ events : "SET NULL"
    users ||--o{ user_sessions : "CASCADE"
    users ||--o{ api_tokens : "CASCADE"
    users ||--o{ events : "CASCADE (personal)"
    users |o--o{ post_notes : "SET NULL (author)"
    users |o--o{ users : "SET NULL (invited_by)"
    links ||--o{ link_clicks : "CASCADE"
    webhooks ||--o{ webhook_deliveries : "CASCADE"
    bio_pages ||--o{ bio_subscribers : "CASCADE"
```

Rules behind the ON DELETE choices:
- **CASCADE** where the child has no meaning without the parent (a channel's slots, a post's targets, a user's sessions).
- **SET NULL** where the child is history worth keeping (a timeline event after its post target is deleted, a note
  after its author leaves).
- **Never SET NULL where NULL means something else**: `events.user_id` NULL is a broadcast to every teammate and
  `api_tokens.user_id` NULL is an owner-scope token, so both CASCADE (a removed teammate's notifications and tokens go
  with them, instead of becoming everyone's / gaining owner scope).
- **No FK on purpose**: `audit_log.token_id` (the audit trail outlives tokens and is append-only), `links.post_id` /
  `links.target_id` (`''` means "none"), id lists inside JSON (`posts.media_ids`, `channel_groups.channel_ids`,
  `automations.channel_ids`, `users.channel_access` keys) - the services resolve and filter those, and a missing id
  answers 404 (`safety.scope_refs`).
- Every FK column leads an index (`test_every_foreign_key_column_is_indexed`), so a parent delete never scans a child table.

Who owns each row is listed per table in the reference below.

## Conventions

- **Ids**: text primary keys `<prefix>_<12 hex>` (`ch_`, `po_`, `pt_`, `md_`, `us_`, ...; `models.new_id`), integer
  autoincrement for logs (`events`, `audit_log`, `publish_attempts`, `slots`, `link_clicks`, `revisions`, snapshots).
- **Timestamps**: every DATETIME is **naive UTC** text `YYYY-MM-DD HH:MM:SS.ffffff`. `models.UTCDateTime` converts an
  aware value to UTC before writing or comparing, so an offset can never be stored as if it were UTC (before: an aware
  datetime lost its offset silently, e.g. the audit `since=...+01:00` filter). Channel-local time exists only in the
  scheduling code (`services/scheduling.py`). `follower_snapshots.day` / campaign dates are `YYYY-MM-DD` text (CHECKed),
  `schema_migrations.applied_at` is ISO-8601 with `+00:00`.
- **JSON**: `JSONList` / `JSONDict` columns store `[]` / `{}` for None (never JSON `null`) and carry
  `CHECK (json_valid(c) AND json_type(c) = 'array'|'object')`. Nullable JSON (`post_targets.media_override`) accepts
  NULL / JSON null / an array. `settings.value` must be valid JSON of any type.
- **Enums** are text with a `CHECK (c IN (...))`; the value lists live in `models.py` (`ROLES`, `TARGET_STATUSES`,
  `SCHEDULE_MODES`, `CHANNEL_STATUSES`, `ATTEMPT_OUTCOMES`, `EVENT_LEVELS`, `EVENT_KINDS`, `COMMENT_STATUSES`,
  `COMMENT_KINDS`, `DELIVERY_STATUSES`, `AUTOMATION_KINDS`, `MEDIA_KINDS`), and a test keeps them equal to the code
  (`teams.ROLES`, `growth.KINDS`, every literal `kind=` the code records). `events.record()` / `teams.notify_user()`
  store an unknown kind as `log` (with a warning) so a new notification type can never break a transaction.
- **Soft delete**: only `media` (`deleted_at` = library trash). Every library/agent read filters `deleted_at IS NULL`
  (`ix_media_live`, `ix_media_folder_live`); the edge `/m/{token}` route and trash purge are completed by PR #15. Every
  other table hard-deletes, with FKs doing the cascade.
- **Constraint errors in the API**: `IntegrityError` answers **400** (CHECK / NOT NULL, naming the column only),
  **404** (FOREIGN KEY: an id that does not exist) or **409** (UNIQUE), never a 500 with SQL in it
  (`api/app.py integrity_status`). Services still validate first; this is the backstop.

### Secrets at rest

| Data | Storage | Verdict |
|---|---|---|
| OAuth access/refresh tokens (`channels.*_token_enc`) | Fernet (AES-128-CBC + HMAC), key outside the DB | OK |
| App keys, AI provider keys (`settings`) | Fernet | OK |
| Webhook signing secret (`webhooks.secret_enc`), TOTP secret (`users.totp_secret_enc`) | Fernet | OK |
| Waitlist email/note | Fernet + keyed HMAC for uniqueness | OK |
| App password, teammate passwords | scrypt (n=2^14, r=8, salt) | OK |
| API tokens (`api_tokens.token_hash`) | SHA-256 of a 256-bit random token; lookup by unique hash | OK (a slow hash adds nothing at 256 bits of entropy); display prefix widened to 8 random chars + unique |
| Session cookies (`user_sessions.secret_hash`), invite tokens (`users.invite_token_hash`) | SHA-256 of 192-bit random secrets | OK; both now unique |
| 2FA recovery codes (`users.recovery_hashes`) | was **unkeyed SHA-256 of a 48-bit code** (brute-forceable from a DB leak) → now `h1$` + HMAC-SHA256 keyed from the instance secret | **Fixed**; codes issued before the upgrade still verify (dual check) until used or regenerated |
| OAuth PKCE verifier (`oauth_states.code_verifier`) | plaintext, 10-minute one-time rows, swept by `created_at` (indexed) | Acceptable (useless without the auth code) |
| Media capability tokens (`media.public_token`) | plaintext (they are the URL) | Acceptable; now unique + indexed |
| `bio_subscribers.email` | plaintext PII | Not a secret; flagged for a follow-up (encrypt like the waitlist) |
| Backups `huhqueue.db.pre-NNNN.bak` | file mode 0600, same content as the DB | Delete once the upgrade is verified |

## Migration policy

Code: `huhqueue/migrations/` (runner in `__init__.py`, SQLite rebuild helper in `sqlite_rebuild.py`).

1. **Versioned and forward-only.** Files are `NNNN_name.sql` or `NNNN_name.py` (`def up(conn)`); the version is
   written to `schema_migrations` in the same transaction as the change. There are no down-migrations: roll back by
   restoring the automatic backup.
2. **Atomic and exactly once.** Each migration runs in an explicit `BEGIN IMMEDIATE` transaction (pysqlite would
   otherwise auto-commit every DDL statement, so a failure could leave a half-migrated schema). The write lock also
   serialises concurrent starts (`serve` + `worker`): the second process waits, re-reads `schema_migrations`, skips.
   Tested by `test_failed_migration_rolls_back` and `test_two_processes_migrate_once`.
3. **Order of a start-up** (`db.Database`): `migrate()` (pre-create_all migrations) → `create_all` (new tables) →
   add-missing-columns (new nullable columns with their scalar default) → `migrate_after()` (migrations with
   `AFTER_CREATE_ALL = True`, e.g. data moves and table rebuilds that need every current column).
4. **Fresh installs** are built by `create_all` from the models and stamped at head. Therefore **every migration must
   leave an existing database exactly equal to what `create_all` makes**; `test_upgrade_demo_seed_keeps_every_row`
   compares the full schema (tables, constraints, indexes) of an upgraded database with a fresh one.
5. **Constraint changes on SQLite** (FKs, CHECKs, NOT NULL, table-level UNIQUE) need a table rebuild: use
   `sqlite_rebuild.Rebuilder` from a migration with `AFTER_CREATE_ALL`, `FOREIGN_KEYS_OFF` (a DROP TABLE must not fire
   cascades; `PRAGMA foreign_key_check` must be clean before COMMIT) and `BACKUP` (online copy to
   `<db>.pre-NNNN.bak` when the DB holds data). The rebuilder repairs instead of failing and **never loses data**:
   bad enum → a safe fallback, NULL in NOT NULL → the default, non-UTC datetime → UTC, orphan FK → NULL (SET NULL) or
   set aside (CASCADE), later duplicate → set aside or changed (display prefix suffixed, invite cleared, media token
   re-drawn). Every change and every set-aside row (as JSON) is written to `migration_quarantine` (version, table,
   rowid, column, reason, old value, row). It also keeps any live column the models no longer declare.
6. **Indexes only**: `CREATE INDEX IF NOT EXISTS` in a plain migration, or declare them in the models (the rebuilder
   syncs `ix_*`/`uq_*` indexes of every table).
7. **Idempotent**: re-running is a no-op (version check, and the rebuilder skips tables whose DDL already matches).
8. **Every migration ships a test** that upgrades a database with old-schema data and checks it survives.
   `tests/fixtures/main_demo_seed.sql` is `scripts/demo_seed.py` run on main before 0020 (regenerate it the same way
   for a future baseline).
9. **Operators**: upgrades run on start. Check the log line `schema hardening: {...}` and, if it lists repairs,
   `SELECT * FROM migration_quarantine` before deleting `huhqueue.db.pre-0020.bak`.

| Version | What |
|---|---|
| 0001 `baseline` | The schema when the migration system started (Oct 2026); existing databases are marked, not run. |
| 0010 `teams_bootstrap_owner` | The single app password becomes the Owner user. |
| 0020 `schema_hardening` | FKs + ON DELETE, enum/JSON/range CHECKs, unique keys, hot-query and FK indexes, UTC normalisation (this PR). |

## Hot queries and their indexes

Found by reading the queries; plans verified with `EXPLAIN QUERY PLAN` in `test_hot_queries_use_their_index`.

| Query (code) | Index |
|---|---|
| Channel queue, day counts, reflow, dedup (`scheduling.day_count/reflow`, `posts.dedup`, channel pages) | `ix_post_targets_queue (channel_id, status, scheduled_at)` |
| Worker due + missed posts (`worker._due_ids`, `requeue_missed`) | `ix_post_targets_due (status, scheduled_at)` |
| Posts by status: sent in a window (reports, insights, digest, bio), failed list | `ix_post_targets_sent (status, published_at)` |
| Calendar / post list by date | `ix_post_targets_scheduled_at` |
| Bell: mine + broadcast, unread, newest first (`/api/notifications`) | `ix_events_bell (notify, user_id, read, id)` (covering) |
| Post timeline (`/api/posts/{id}/events`) | `ix_events_target_id` |
| Library list (+ folder) newest first | `ix_media_live (deleted_at, created_at)`, `ix_media_folder_live (folder, deleted_at, created_at)` |
| Edge media by token `/m/{token}` | `uq_media_public_token` |
| Media dedup by content hash | `ix_media_sha256` |
| Per-token daily caps (`safety.usage`) | `ix_audit_log_token_at (token_id, at)` |
| Audit list by time / risk | `ix_audit_log_at`, `ix_audit_log_risk` (newest-first pages walk the rowid) |
| Community inbox, home counts, insights | `ix_comments_inbox (is_own, status, at)`; per channel `ix_comments_channel_inbox (channel_id, is_own, at)`; replies `ix_comments_parent` |
| Webhook delivery queue | `ix_webhook_deliveries_due (status, next_attempt_at)` |
| Automations due | `ix_automations_due (active, next_run_at)` |
| Short-link stats | `ix_link_clicks_link_at (link_id, at)` (covering) |
| Sessions of a user | `ix_user_sessions_user_id` |
| OAuth state sweep | `ix_oauth_states_created_at` |

Dropped as redundant (a composite now leads with the same column): `ix_post_targets_status`,
`ix_post_targets_channel_id`, `ix_link_clicks_link_id`, `ix_media_folder`.

There is no media owner column on main ("media by owner" has nothing to index); libraries are per instance.

## Table reference

<!-- AUTOGEN:tables (scripts/schema_doc.py) -->

### `api_tokens`

Scoped API tokens (agents, MCP, CLI). Only the SHA-256 of the token is stored.

| column | type | null | key / default |
|---|---|---|---|
| `id` | VARCHAR | no | PK |
| `name` | VARCHAR | no | default `''` |
| `token_hash` | VARCHAR | no | unique |
| `prefix` | VARCHAR | no | default `''` |
| `scopes` | JSON array | no |  |
| `tools` | JSON array | no |  |
| `require_approval` | BOOLEAN | no | default `True` |
| `rate_per_min` | INTEGER | no | default `60` |
| `created_at` | DATETIME (UTC) | no |  |
| `last_used_at` | DATETIME (UTC) | yes |  |
| `expires_at` | DATETIME (UTC) | yes |  |
| `allowed_origins` | JSON array | yes |  |
| `user_id` | VARCHAR | yes | FK → users.id ON DELETE CASCADE |
| `max_public_per_day` | INTEGER | yes | default `0` |
| `max_actions_per_day` | INTEGER | yes | default `0` |
| `allowed_channel_ids` | JSON array | yes |  |
| `auto_confirm` | BOOLEAN | yes | default `False` |

- index `ix_api_tokens_user_id` (user_id)
- unique index `uq_api_tokens_prefix` (prefix) WHERE prefix <> ''
- check `ck_api_tokens_allowed_channel_ids`: `json_valid(allowed_channel_ids) AND json_type(allowed_channel_ids) = 'array'`
- check `ck_api_tokens_allowed_origins`: `json_valid(allowed_origins) AND json_type(allowed_origins) = 'array'`
- check `ck_api_tokens_rate_per_min`: `rate_per_min >= 0`
- check `ck_api_tokens_scopes`: `json_valid(scopes) AND json_type(scopes) = 'array'`
- check `ck_api_tokens_tools`: `json_valid(tools) AND json_type(tools) = 'array'`

### `audit_log`

Append-only trail of every token request and non-GET call. No FKs on purpose: rows outlive tokens.

| column | type | null | key / default |
|---|---|---|---|
| `id` | INTEGER | no | PK |
| `at` | DATETIME (UTC) | no |  |
| `actor` | VARCHAR | no | default `''` |
| `token_id` | VARCHAR | yes |  |
| `tool` | VARCHAR | no | default `''` |
| `method` | VARCHAR | no | default `''` |
| `path` | VARCHAR | no | default `''` |
| `status` | INTEGER | no | default `0` |
| `detail` | TEXT | no | default `''` |
| `action` | VARCHAR | yes | default `''` |
| `risk` | VARCHAR | yes | default `''` |
| `input_hash` | VARCHAR | yes | default `''` |
| `created_ids` | JSON array | yes |  |
| `result` | VARCHAR | yes | default `''` |

- index `ix_audit_log_at` (at)
- index `ix_audit_log_risk` (risk)
- index `ix_audit_log_token_at` (token_id, at)
- check `ck_audit_log_created_ids`: `json_valid(created_ids) AND json_type(created_ids) = 'array'`

### `automations`

Recurring / evergreen / RSS / first-comment rules.

| column | type | null | key / default |
|---|---|---|---|
| `id` | VARCHAR | no | PK |
| `kind` | VARCHAR | no |  |
| `name` | VARCHAR | no | default `''` |
| `channel_ids` | JSON array | no |  |
| `config` | JSON object | no |  |
| `state` | JSON object | no |  |
| `active` | BOOLEAN | no | default `True` |
| `next_run_at` | DATETIME (UTC) | yes |  |
| `created_at` | DATETIME (UTC) | no |  |

- index `ix_automations_due` (active, next_run_at)
- check `ck_automations_channel_ids`: `json_valid(channel_ids) AND json_type(channel_ids) = 'array'`
- check `ck_automations_config`: `json_valid(config) AND json_type(config) = 'object'`
- check `ck_automations_kind`: `kind IN ('recurring', 'evergreen', 'rss', 'first_comment')`
- check `ck_automations_state`: `json_valid(state) AND json_type(state) = 'object'`

### `bio_pages`

Public link-in-bio pages /bio/{slug}.

| column | type | null | key / default |
|---|---|---|---|
| `id` | VARCHAR | no | PK |
| `slug` | VARCHAR | no | unique |
| `title` | VARCHAR | no | default `''` |
| `bio` | TEXT | no | default `''` |
| `avatar_url` | TEXT | no | default `''` |
| `theme` | JSON object | no |  |
| `blocks` | JSON array | no |  |
| `published` | BOOLEAN | no | default `True` |
| `views` | INTEGER | no | default `0` |
| `daily_views` | JSON object | no |  |
| `domain` | VARCHAR | no | default `''` |
| `settings` | JSON object | no |  |
| `created_at` | DATETIME (UTC) | no |  |
| `updated_at` | DATETIME (UTC) | no |  |

- unique index `uq_bio_pages_domain` (domain) WHERE domain <> ''
- check `ck_bio_pages_blocks`: `json_valid(blocks) AND json_type(blocks) = 'array'`
- check `ck_bio_pages_daily_views`: `json_valid(daily_views) AND json_type(daily_views) = 'object'`
- check `ck_bio_pages_settings`: `json_valid(settings) AND json_type(settings) = 'object'`
- check `ck_bio_pages_theme`: `json_valid(theme) AND json_type(theme) = 'object'`

### `bio_subscribers`

Email signups from a bio page block.

| column | type | null | key / default |
|---|---|---|---|
| `id` | VARCHAR | no | PK |
| `page_id` | VARCHAR | no | FK → bio_pages.id ON DELETE CASCADE |
| `block_id` | VARCHAR | no | default `''` |
| `email` | VARCHAR | no |  |
| `name` | VARCHAR | no | default `''` |
| `referrer` | VARCHAR | no | default `''` |
| `created_at` | DATETIME (UTC) | no |  |

- index `ix_bio_subscribers_page_id` (page_id)

### `campaigns`

Named campaigns (Post.campaign holds the name).

| column | type | null | key / default |
|---|---|---|---|
| `id` | VARCHAR | no | PK |
| `name` | VARCHAR | no | unique |
| `color` | VARCHAR | no | default `'#7C5CE0'` |
| `description` | TEXT | no | default `''` |
| `start_date` | VARCHAR | no | default `''` |
| `end_date` | VARCHAR | no | default `''` |
| `created_at` | DATETIME (UTC) | no |  |



### `channel_groups`

Saved sets of channels for the composer.

| column | type | null | key / default |
|---|---|---|---|
| `id` | VARCHAR | no | PK |
| `name` | VARCHAR | no |  |
| `channel_ids` | JSON array | no |  |
| `created_at` | DATETIME (UTC) | no |  |

- check `ck_channel_groups_channel_ids`: `json_valid(channel_ids) AND json_type(channel_ids) = 'array'`

### `channels`

A connected social account (OAuth). Created by the connect flow; deleted by disconnect / Meta data deletion.

| column | type | null | key / default |
|---|---|---|---|
| `id` | VARCHAR | no | PK |
| `provider` | VARCHAR | no |  |
| `external_id` | VARCHAR | no |  |
| `username` | VARCHAR | no | default `''` |
| `display_name` | VARCHAR | no | default `''` |
| `avatar_url` | TEXT | no | default `''` |
| `access_token_enc` | TEXT | yes |  |
| `refresh_token_enc` | TEXT | yes |  |
| `token_expires_at` | DATETIME (UTC) | yes |  |
| `refresh_expires_at` | DATETIME (UTC) | yes |  |
| `token_obtained_at` | DATETIME (UTC) | yes |  |
| `scopes` | TEXT | no | default `''` |
| `status` | VARCHAR | no | default `'active'` |
| `status_detail` | TEXT | no | default `''` |
| `timezone` | VARCHAR | no | default `'Europe/Dublin'` |
| `daily_limit` | INTEGER | no | default `2` |
| `paused` | BOOLEAN | no | default `False` |
| `rate_limited_until` | DATETIME (UTC) | yes |  |
| `meta` | JSON object | no |  |
| `created_at` | DATETIME (UTC) | no |  |
| `updated_at` | DATETIME (UTC) | no |  |

- unique `uq_channel_provider_ext` (provider, external_id)
- index `ix_channels_provider` (provider)
- check `ck_channels_daily_limit`: `daily_limit >= 0`
- check `ck_channels_meta`: `json_valid(meta) AND json_type(meta) = 'object'`
- check `ck_channels_status`: `status IN ('active', 'needs_reconnect', 'disconnected')`

### `comments`

Community inbox: comments/mentions pulled from the networks, plus our own replies (`is_own`).

| column | type | null | key / default |
|---|---|---|---|
| `id` | VARCHAR | no | PK |
| `channel_id` | VARCHAR | no | FK → channels.id ON DELETE CASCADE |
| `external_id` | VARCHAR | no |  |
| `parent_external_id` | VARCHAR | yes |  |
| `media_external_id` | VARCHAR | no | default `''` |
| `media_permalink` | TEXT | no | default `''` |
| `media_caption` | TEXT | no | default `''` |
| `author` | VARCHAR | no | default `''` |
| `text` | TEXT | no | default `''` |
| `at` | DATETIME (UTC) | yes |  |
| `like_count` | INTEGER | no | default `0` |
| `is_own` | BOOLEAN | no | default `False` |
| `status` | VARCHAR | no | default `'open'` |
| `kind` | VARCHAR | no | default `'comment'` |
| `flagged` | BOOLEAN | no | default `False` |
| `assignee` | VARCHAR | no | default `''` |
| `synced_at` | DATETIME (UTC) | no |  |
| `assignee_id` | VARCHAR | yes | FK → users.id ON DELETE SET NULL |
| `tags` | JSON | yes |  |
| `sentiment` | VARCHAR | yes |  |
| `has_question` | BOOLEAN | yes |  |
| `hidden` | BOOLEAN | no | default `False` |
| `read_at` | DATETIME (UTC) | yes |  |
| `closed_at` | DATETIME (UTC) | yes |  |

- unique `uq_comment_ext` (channel_id, external_id)
- index `ix_comments_assignee_id` (assignee_id)
- index `ix_comments_at` (at)
- index `ix_comments_channel_id` (channel_id)
- index `ix_comments_channel_inbox` (channel_id, is_own, at)
- index `ix_comments_inbox` (is_own, status, at)
- index `ix_comments_parent` (parent_external_id)
- index `ix_comments_unread` (channel_id, read_at)
- check `ck_comments_kind`: `kind IN ('comment', 'mention')`
- check `ck_comments_sentiment`: `sentiment IS NULL OR sentiment IN ('positive', 'neutral', 'negative')`
- check `ck_comments_status`: `status IN ('open', 'replied', 'resolved', 'spam')`
- check `ck_comments_tags`: `tags IS NULL OR (json_valid(tags) AND json_type(tags) IN ('null', 'array'))`

### `contacts`

People who comment, built from comments; notes/tags are the team's.

| column | type | null | key / default |
|---|---|---|---|
| `id` | VARCHAR | no | PK |
| `handle` | VARCHAR | no | unique |
| `name` | VARCHAR | no | default `''` |
| `notes` | TEXT | no | default `''` |
| `tags` | JSON array | no |  |
| `assignee` | VARCHAR | no | default `''` |
| `created_at` | DATETIME (UTC) | no |  |
| `aliases` | JSON | yes |  |
| `email` | VARCHAR | no | default `''` |
| `source` | VARCHAR | no | default `'comments'` |
| `assignee_id` | VARCHAR | yes | FK → users.id ON DELETE SET NULL |
| `updated_at` | DATETIME (UTC) | yes |  |

- index `ix_contacts_assignee_id` (assignee_id)
- check `ck_contacts_aliases`: `aliases IS NULL OR (json_valid(aliases) AND json_type(aliases) IN ('null', 'array'))`
- check `ck_contacts_source`: `source IN ('comments', 'import', 'manual')`
- check `ck_contacts_tags`: `json_valid(tags) AND json_type(tags) = 'array'`

### `events`

Timeline + notification bell. `user_id` NULL = broadcast to everyone, else one teammate.

| column | type | null | key / default |
|---|---|---|---|
| `id` | INTEGER | no | PK |
| `at` | DATETIME (UTC) | no |  |
| `level` | VARCHAR | no | default `'info'` |
| `kind` | VARCHAR | no | default `'log'` |
| `message` | TEXT | no |  |
| `target_id` | VARCHAR | yes | FK → post_targets.id ON DELETE SET NULL |
| `channel_id` | VARCHAR | yes | FK → channels.id ON DELETE CASCADE |
| `notify` | BOOLEAN | no | default `False` |
| `read` | BOOLEAN | no | default `False` |
| `user_id` | VARCHAR | yes | FK → users.id ON DELETE CASCADE |
| `sub` | VARCHAR | yes | default `''` |

- index `ix_events_at` (at)
- index `ix_events_bell` (notify, user_id, read, id)
- index `ix_events_channel_id` (channel_id)
- index `ix_events_target_id` (target_id)
- index `ix_events_user_id` (user_id)
- check `ck_events_kind`: `kind IN ('log', 'failed', 'notify', 'approval', 'reconnect', 'comment', 'mention', 'sent', 'automation', 'report', 'team', 'security', 'rate_guard', 'duplicate', 'empty_queue', 'daily_recap', 'missed', 'unconfirmed', 'token_expiring', 'connected', 'data_deletion')`
- check `ck_events_level`: `level IN ('info', 'success', 'warning', 'error')`

### `follower_snapshots`

One follower total per channel per UTC day (audience charts).

| column | type | null | key / default |
|---|---|---|---|
| `id` | INTEGER | no | PK |
| `channel_id` | VARCHAR | no | FK → channels.id ON DELETE CASCADE |
| `day` | VARCHAR | no |  |
| `followers` | INTEGER | yes |  |
| `media_count` | INTEGER | yes |  |
| `source` | VARCHAR | no | default `'profile'` |
| `created_at` | DATETIME (UTC) | no |  |

- unique `uq_follower_snapshot_day` (channel_id, day)
- index `ix_follower_snapshots_channel_id` (channel_id)
- index `ix_follower_snapshots_day` (day)
- check `ck_follower_snapshots_day`: `day GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'`

### `ideas`

Ideas board cards.

| column | type | null | key / default |
|---|---|---|---|
| `id` | VARCHAR | no | PK |
| `title` | VARCHAR | no | default `''` |
| `body` | TEXT | no | default `''` |
| `column` | VARCHAR | no | default `'unassigned'` |
| `tags` | JSON array | no |  |
| `media_ids` | JSON array | no |  |
| `position` | INTEGER | no | default `0` |
| `created_at` | DATETIME (UTC) | no |  |
| `updated_at` | DATETIME (UTC) | no |  |

- check `ck_ideas_media_ids`: `json_valid(media_ids) AND json_type(media_ids) = 'array'`
- check `ck_ideas_tags`: `json_valid(tags) AND json_type(tags) = 'array'`

### `link_clicks`

One row per short-link click (no cookies; user agent hashed).

| column | type | null | key / default |
|---|---|---|---|
| `id` | INTEGER | no | PK |
| `link_id` | VARCHAR | no | FK → links.id ON DELETE CASCADE |
| `at` | DATETIME (UTC) | no |  |
| `referrer` | VARCHAR | no | default `''` |
| `ua_hash` | VARCHAR | no | default `''` |
| `device` | VARCHAR | no | default `''` |

- index `ix_link_clicks_link_at` (link_id, at)

### `links`

Short links /l/{code} with UTM data.

| column | type | null | key / default |
|---|---|---|---|
| `id` | VARCHAR | no | PK |
| `code` | VARCHAR | no | unique |
| `url` | TEXT | no |  |
| `campaign` | VARCHAR | no | default `''` |
| `post_id` | VARCHAR | no | default `''` |
| `clicks` | INTEGER | no | default `0` |
| `title` | VARCHAR | no | default `''` |
| `source` | VARCHAR | no | default `'manual'` |
| `target_id` | VARCHAR | no | default `''` |
| `created_at` | DATETIME (UTC) | no |  |

- index `ix_links_campaign` (campaign)

### `media`

An uploaded file in the library (`data/media/<stored_name>`). `deleted_at` = in the trash.

| column | type | null | key / default |
|---|---|---|---|
| `id` | VARCHAR | no | PK |
| `filename` | VARCHAR | no |  |
| `stored_name` | VARCHAR | no |  |
| `public_token` | VARCHAR | no |  |
| `mime` | VARCHAR | no |  |
| `kind` | VARCHAR | no |  |
| `size` | INTEGER | no | default `0` |
| `width` | INTEGER | yes |  |
| `height` | INTEGER | yes |  |
| `jpeg_name` | VARCHAR | yes |  |
| `alt_text` | TEXT | no | default `''` |
| `endcard_name` | VARCHAR | yes |  |
| `sha256` | VARCHAR | no | default `''` |
| `duration` | FLOAT | yes |  |
| `created_at` | DATETIME (UTC) | no |  |
| `title` | VARCHAR | yes | default `''` |
| `tags` | JSON array | yes |  |
| `folder` | VARCHAR | yes | default `''` |
| `phash` | VARCHAR | yes | default `''` |
| `deleted_at` | DATETIME (UTC) | yes |  |

- index `ix_media_folder_live` (folder, deleted_at, created_at)
- index `ix_media_live` (deleted_at, created_at)
- index `ix_media_sha256` (sha256)
- unique index `uq_media_public_token` (public_token)
- check `ck_media_kind`: `kind IN ('image', 'video', 'document')`
- check `ck_media_size`: `size >= 0`
- check `ck_media_tags`: `json_valid(tags) AND json_type(tags) = 'array'`

### `notification_reads`



| column | type | null | key / default |
|---|---|---|---|
| `id` | INTEGER | no | PK |
| `user_key` | VARCHAR | no |  |
| `event_id` | INTEGER | no | FK → events.id ON DELETE CASCADE |
| `at` | DATETIME (UTC) | no |  |

- unique `uq_notification_read` (user_key, event_id)
- index `ix_notification_reads_event_id` (event_id)

### `oauth_states`

Short-lived OAuth state + PKCE verifier (10 min, one-time).

| column | type | null | key / default |
|---|---|---|---|
| `state` | VARCHAR | no | PK |
| `provider` | VARCHAR | no |  |
| `code_verifier` | VARCHAR | no | default `''` |
| `redirect_uri` | TEXT | no | default `''` |
| `created_at` | DATETIME (UTC) | no |  |

- index `ix_oauth_states_created_at` (created_at)

### `post_notes`

Internal team notes on a post, with @mentions.

| column | type | null | key / default |
|---|---|---|---|
| `id` | VARCHAR | no | PK |
| `post_id` | VARCHAR | no | FK → posts.id ON DELETE CASCADE |
| `author` | VARCHAR | no | default `''` |
| `author_id` | VARCHAR | yes | FK → users.id ON DELETE SET NULL |
| `text` | TEXT | no | default `''` |
| `mentions` | JSON array | no |  |
| `at` | DATETIME (UTC) | no |  |

- index `ix_post_notes_author_id` (author_id)
- index `ix_post_notes_post_id` (post_id)
- check `ck_post_notes_mentions`: `json_valid(mentions) AND json_type(mentions) = 'array'`

### `post_targets`

One post on one channel: schedule, status, result, insights. The worker's unit of work.

| column | type | null | key / default |
|---|---|---|---|
| `id` | VARCHAR | no | PK |
| `post_id` | VARCHAR | no | FK → posts.id ON DELETE CASCADE |
| `channel_id` | VARCHAR | no | FK → channels.id ON DELETE CASCADE |
| `caption_override` | TEXT | yes |  |
| `media_override` | JSON | yes |  |
| `options` | JSON object | no |  |
| `schedule_mode` | VARCHAR | no | default `'queue'` |
| `prioritized` | BOOLEAN | no | default `False` |
| `scheduled_at` | DATETIME (UTC) | yes |  |
| `status` | VARCHAR | no | default `'draft'` |
| `override_rate_limit` | BOOLEAN | no | default `False` |
| `attempts` | INTEGER | no | default `0` |
| `next_attempt_at` | DATETIME (UTC) | yes |  |
| `last_error` | TEXT | no | default `''` |
| `provider_state` | JSON object | no |  |
| `external_id` | VARCHAR | no | default `''` |
| `permalink` | TEXT | no | default `''` |
| `published_at` | DATETIME (UTC) | yes |  |
| `insights` | JSON object | no |  |
| `insights_at` | DATETIME (UTC) | yes |  |
| `locked_at` | DATETIME (UTC) | yes |  |
| `approval` | JSON object | no |  |
| `created_at` | DATETIME (UTC) | no |  |
| `updated_at` | DATETIME (UTC) | no |  |

- index `ix_post_targets_due` (status, scheduled_at)
- index `ix_post_targets_post_id` (post_id)
- index `ix_post_targets_queue` (channel_id, status, scheduled_at)
- index `ix_post_targets_scheduled_at` (scheduled_at)
- index `ix_post_targets_sent` (status, published_at)
- check `ck_post_targets_approval`: `json_valid(approval) AND json_type(approval) = 'object'`
- check `ck_post_targets_attempts`: `attempts >= 0`
- check `ck_post_targets_insights`: `json_valid(insights) AND json_type(insights) = 'object'`
- check `ck_post_targets_media_override`: `media_override IS NULL OR (json_valid(media_override) AND json_type(media_override) IN ('null', 'array'))`
- check `ck_post_targets_options`: `json_valid(options) AND json_type(options) = 'object'`
- check `ck_post_targets_provider_state`: `json_valid(provider_state) AND json_type(provider_state) = 'object'`
- check `ck_post_targets_schedule_mode`: `schedule_mode IN ('queue', 'custom', 'now', 'draft')`
- check `ck_post_targets_status`: `status IN ('draft', 'pending_approval', 'scheduled', 'sending', 'processing', 'needs_action', 'sent', 'failed', 'cancelled')`

### `posts`

What the composer saves once; fans out into post_targets.

| column | type | null | key / default |
|---|---|---|---|
| `id` | VARCHAR | no | PK |
| `caption` | TEXT | no | default `''` |
| `media_ids` | JSON array | no |  |
| `tags` | JSON array | no |  |
| `note` | TEXT | no | default `''` |
| `topic_key` | VARCHAR | no | default `''` |
| `campaign` | VARCHAR | no | default `''` |
| `source` | VARCHAR | no | default `'ui'` |
| `idea_id` | VARCHAR | yes | FK → ideas.id ON DELETE SET NULL |
| `created_at` | DATETIME (UTC) | no |  |
| `updated_at` | DATETIME (UTC) | no |  |

- index `ix_posts_campaign` (campaign)
- index `ix_posts_idea_id` (idea_id)
- index `ix_posts_topic_key` (topic_key)
- check `ck_posts_media_ids`: `json_valid(media_ids) AND json_type(media_ids) = 'array'`
- check `ck_posts_tags`: `json_valid(tags) AND json_type(tags) = 'array'`

### `publish_attempts`

Delivery log: one row per publish/poll call of a target.

| column | type | null | key / default |
|---|---|---|---|
| `id` | INTEGER | no | PK |
| `target_id` | VARCHAR | no | FK → post_targets.id ON DELETE CASCADE |
| `channel_id` | VARCHAR | no | FK → channels.id ON DELETE CASCADE |
| `attempt` | INTEGER | no | default `1` |
| `started_at` | DATETIME (UTC) | no |  |
| `finished_at` | DATETIME (UTC) | yes |  |
| `outcome` | VARCHAR | no | default `'started'` |
| `error_code` | VARCHAR | no | default `''` |
| `error` | TEXT | no | default `''` |
| `retry_after` | INTEGER | yes |  |
| `http_status` | INTEGER | yes |  |

- index `ix_publish_attempts_channel_id` (channel_id)
- index `ix_publish_attempts_target_id` (target_id)
- check `ck_publish_attempts_outcome`: `outcome IN ('started', 'published', 'processing', 'inbox', 'retry', 'failed', 'auth', 'unconfirmed', 'interrupted')`

### `revisions`

Version history of a post.

| column | type | null | key / default |
|---|---|---|---|
| `id` | INTEGER | no | PK |
| `post_id` | VARCHAR | no | FK → posts.id ON DELETE CASCADE |
| `rev` | INTEGER | no | default `1` |
| `at` | DATETIME (UTC) | no |  |
| `actor` | VARCHAR | no | default `''` |
| `snapshot` | JSON object | no |  |

- unique `uq_revisions_post_rev` (post_id, rev)
- index `ix_revisions_post_id` (post_id)
- check `ck_revisions_snapshot`: `json_valid(snapshot) AND json_type(snapshot) = 'object'`

### `settings`

Key/value store: prefs, encrypted app keys, library collections, read watermarks, TOTP steps.

| column | type | null | key / default |
|---|---|---|---|
| `key` | VARCHAR | no | PK |
| `value` | JSON | no |  |

- check `ck_settings_value`: `json_valid(value)`

### `slots`

Weekly posting times of a channel (Settings > Posting schedule).

| column | type | null | key / default |
|---|---|---|---|
| `id` | INTEGER | no | PK |
| `channel_id` | VARCHAR | no | FK → channels.id ON DELETE CASCADE |
| `weekday` | INTEGER | no |  |
| `time` | VARCHAR | no |  |

- unique `uq_slots_channel_time` (channel_id, weekday, time)
- index `ix_slots_channel_id` (channel_id)
- check `ck_slots_time`: `time GLOB '[0-2][0-9]:[0-5][0-9]'`
- check `ck_slots_weekday`: `weekday BETWEEN 0 AND 6`

### `story_snapshots`

Last metrics of a story, kept after the network drops them (24 h).

| column | type | null | key / default |
|---|---|---|---|
| `id` | INTEGER | no | PK |
| `channel_id` | VARCHAR | no | FK → channels.id ON DELETE CASCADE |
| `external_id` | VARCHAR | no |  |
| `media_type` | VARCHAR | no | default `''` |
| `media_url` | TEXT | no | default `''` |
| `thumbnail_url` | TEXT | no | default `''` |
| `permalink` | TEXT | no | default `''` |
| `caption` | TEXT | no | default `''` |
| `posted_at` | DATETIME (UTC) | yes |  |
| `metrics` | JSON object | no |  |
| `reads` | INTEGER | no | default `0` |
| `last_read_at` | DATETIME (UTC) | yes |  |
| `created_at` | DATETIME (UTC) | no |  |

- unique `uq_story_snapshot` (channel_id, external_id)
- index `ix_story_snapshots_channel_id` (channel_id)
- index `ix_story_snapshots_external_id` (external_id)
- index `ix_story_snapshots_posted_at` (posted_at)
- check `ck_story_snapshots_metrics`: `json_valid(metrics) AND json_type(metrics) = 'object'`

### `user_sessions`

One signed-in browser; only the SHA-256 of the cookie secret is stored.

| column | type | null | key / default |
|---|---|---|---|
| `id` | VARCHAR | no | PK |
| `user_id` | VARCHAR | no | FK → users.id ON DELETE CASCADE |
| `secret_hash` | VARCHAR | no |  |
| `created_at` | DATETIME (UTC) | no |  |
| `last_seen_at` | DATETIME (UTC) | no |  |
| `ip` | VARCHAR | no | default `''` |
| `user_agent` | TEXT | no | default `''` |
| `revoked_at` | DATETIME (UTC) | yes |  |

- unique `uq_user_sessions_secret_hash` (secret_hash)
- index `ix_user_sessions_user_id` (user_id)

### `users`

Teammates (Owner first). Password scrypt, TOTP secret Fernet-encrypted, recovery codes HMAC'd.

| column | type | null | key / default |
|---|---|---|---|
| `id` | VARCHAR | no | PK |
| `email` | VARCHAR | no | unique |
| `name` | VARCHAR | no | default `''` |
| `role` | VARCHAR | no | default `'editor'` |
| `password_hash` | VARCHAR | no | default `''` |
| `totp_secret_enc` | TEXT | no | default `''` |
| `totp_enabled` | BOOLEAN | no | default `False` |
| `recovery_hashes` | JSON array | no |  |
| `invite_token_hash` | VARCHAR | no | default `''` |
| `channel_ids` | JSON array | no |  |
| `channel_access` | JSON object | no |  |
| `handle` | VARCHAR | no | default `''` |
| `invite_expires_at` | DATETIME (UTC) | yes |  |
| `invited_by` | VARCHAR | no | default `''` |
| `invited_by_id` | VARCHAR | yes | FK → users.id ON DELETE SET NULL |
| `accepted_at` | DATETIME (UTC) | yes |  |
| `disabled` | BOOLEAN | no | default `False` |
| `created_at` | DATETIME (UTC) | no |  |
| `last_login_at` | DATETIME (UTC) | yes |  |

- index `ix_users_handle` (handle)
- index `ix_users_invited_by_id` (invited_by_id)
- unique index `uq_users_invite_token_hash` (invite_token_hash) WHERE invite_token_hash <> ''
- check `ck_users_channel_access`: `json_valid(channel_access) AND json_type(channel_access) = 'object'`
- check `ck_users_channel_ids`: `json_valid(channel_ids) AND json_type(channel_ids) = 'array'`
- check `ck_users_recovery_hashes`: `json_valid(recovery_hashes) AND json_type(recovery_hashes) = 'array'`
- check `ck_users_role`: `role IN ('owner', 'admin', 'editor', 'contributor', 'client', 'viewer')`

### `waitlist_entries`

Landing waitlist; email and note Fernet-encrypted, `email_hash` keyed HMAC.

| column | type | null | key / default |
|---|---|---|---|
| `id` | VARCHAR | no | PK |
| `email_hash` | VARCHAR | no | unique |
| `email_enc` | TEXT | no |  |
| `cloud` | BOOLEAN | no | default `False` |
| `studio` | BOOLEAN | no | default `False` |
| `note_enc` | TEXT | yes |  |
| `referrer` | VARCHAR | no | default `''` |
| `created_at` | DATETIME (UTC) | no |  |
| `updated_at` | DATETIME (UTC) | no |  |

- unique index `ix_waitlist_entries_email_hash` (email_hash)

### `webhook_deliveries`

Queue + log of webhook deliveries (sent by the worker).

| column | type | null | key / default |
|---|---|---|---|
| `id` | VARCHAR | no | PK |
| `webhook_id` | VARCHAR | no | FK → webhooks.id ON DELETE CASCADE |
| `event` | VARCHAR | no | default `''` |
| `payload` | JSON object | no |  |
| `status` | VARCHAR | no | default `'pending'` |
| `attempts` | INTEGER | no | default `0` |
| `next_attempt_at` | DATETIME (UTC) | yes |  |
| `response_code` | INTEGER | no | default `0` |
| `created_at` | DATETIME (UTC) | no |  |

- index `ix_webhook_deliveries_due` (status, next_attempt_at)
- index `ix_webhook_deliveries_next_attempt_at` (next_attempt_at)
- index `ix_webhook_deliveries_webhook_id` (webhook_id)
- check `ck_webhook_deliveries_payload`: `json_valid(payload) AND json_type(payload) = 'object'`
- check `ck_webhook_deliveries_status`: `status IN ('pending', 'delivered', 'failed')`

### `webhooks`

Outgoing webhooks (Zapier/Make/n8n); signing secret Fernet-encrypted.

| column | type | null | key / default |
|---|---|---|---|
| `id` | VARCHAR | no | PK |
| `url` | TEXT | no |  |
| `secret_enc` | TEXT | no | default `''` |
| `events` | JSON array | no |  |
| `active` | BOOLEAN | no | default `True` |
| `failures` | INTEGER | no | default `0` |
| `created_at` | DATETIME (UTC) | no |  |

- check `ck_webhooks_events`: `json_valid(events) AND json_type(events) = 'array'`

<!-- /AUTOGEN:tables -->
