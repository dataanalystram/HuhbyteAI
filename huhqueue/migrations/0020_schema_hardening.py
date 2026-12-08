"""Schema hardening: foreign keys with explicit ON DELETE, CHECKs for every enum and JSON column, unique keys against
duplicates, composite indexes for the hot queries, naive-UTC datetimes everywhere. See docs/DATABASE.md.

SQLite can only add these by rebuilding each table (migrations/sqlite_rebuild.py). It runs after create_all (every
current column exists), with foreign keys off (a DROP TABLE must not cascade) and after an automatic backup
(`huhqueue.db.pre-0020.bak`). Rows the new constraints would reject are repaired or set aside, never silently lost:
every change is listed in `migration_quarantine`, removed rows with their full JSON.
"""
from __future__ import annotations

import logging

from .sqlite_rebuild import QUARANTINE, Rebuilder

AFTER_CREATE_ALL = True
FOREIGN_KEYS_OFF = True
BACKUP = True
VERSION = 20

log = logging.getLogger("huhqueue.migrations")

# A bad value in an enum column gets a safe value instead of the row being dropped
FALLBACK = {
    ("users", "role"): "'viewer'",                         # least privilege
    ("channels", "status"): "'needs_reconnect'",           # a person has to look at it
    ("channels", "daily_limit"): "0",                      # negative meant "no limit"; 0 means the same
    ("post_targets", "status"): "'needs_action'",          # never publishes by itself
    ("post_targets", "schedule_mode"): "'custom'",
    ("publish_attempts", "outcome"): "'interrupted'",
    ("events", "level"): "'info'",
    ("events", "kind"): "'log'",
    ("comments", "status"): "'open'",
    ("comments", "kind"): "'comment'",
    ("webhook_deliveries", "status"): "'failed'",
    ("media", "kind"): "CASE WHEN mime LIKE 'image/%' THEN 'image' WHEN mime LIKE 'video/%' THEN 'video' ELSE 'document' END",
    ("settings", "value"): QUARANTINE,                    # unreadable JSON: keep the text in the quarantine
    ("slots", "weekday"): QUARANTINE,
    ("slots", "time"): QUARANTINE,
    ("follower_snapshots", "day"): QUARANTINE,
    ("automations", "kind"): QUARANTINE,
}
# What happens to a later duplicate under a new unique key (the oldest row always keeps its value)
DUPLICATES = {
    "uq_api_tokens_prefix": "suffix",            # display-only; the token itself still works
    "uq_users_invite_token_hash": "clear",       # the invite has to be sent again
    "uq_media_public_token": "regen",            # a new unguessable media URL
    "uq_bio_pages_domain": "clear",              # the later page loses the custom domain
    # uq_slots_channel_time, uq_revisions_post_rev, uq_user_sessions_secret_hash: the later row is set aside
}


def up(conn) -> None:
    if conn.dialect.name != "sqlite":   # SQLite is the only supported store (config.db_url)
        raise RuntimeError("0020_schema_hardening supports SQLite only")
    from ..models import Base
    out = Rebuilder(conn, VERSION, FALLBACK, DUPLICATES).run(Base.metadata)
    conn.exec_driver_sql("ANALYZE")   # planner statistics for the new composite indexes
    repaired = {k: v for k, v in out.items() if k not in ("rebuilt", "index_created", "index_dropped")}
    (log.warning if repaired else log.info)("schema hardening: %s (details in migration_quarantine)", out)
