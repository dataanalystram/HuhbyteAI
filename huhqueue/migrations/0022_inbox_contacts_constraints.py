"""Community inbox v2 + contacts v2 columns get the 0020 conventions (docs/DATABASE.md).

On a database that already ran 0020 these columns arrived through add-missing-columns: nullable, no CHECK, no FK.
This rebuilds comments and contacts so that:
  * comments.assignee_id / contacts.assignee_id -> users.id ON DELETE SET NULL ('' and removed teammates become NULL);
  * comments.tags / contacts.aliases are JSON arrays (or NULL); comments.sentiment is positive|neutral|negative|NULL;
  * contacts.source is comments|import|manual (anything else becomes 'comments'), email is NOT NULL;
  * indexes for the FKs and the unread filter (channel_id, read_at).
Every repaired value is listed in migration_quarantine.
"""
from __future__ import annotations

from .sqlite_rebuild import Rebuilder

AFTER_CREATE_ALL = True
FOREIGN_KEYS_OFF = True
BACKUP = True
VERSION = 22
TABLES = ("comments", "contacts")
FALLBACK = {
    ("comments", "sentiment"): "NULL",          # recomputed by the local lexicon on the next sync / backfill
    ("comments", "tags"): "'[]'",
    ("contacts", "aliases"): "'[]'",
    ("contacts", "source"): "'comments'",
    ("contacts", "email"): "''",
}


def up(conn) -> None:
    if conn.dialect.name != "sqlite":
        raise RuntimeError("0022 supports SQLite only")
    from ..models import Base
    for t in TABLES:   # "unassigned" was '' before; it is NULL now (not an orphan worth a quarantine line)
        if conn.exec_driver_sql(f"SELECT 1 FROM pragma_table_info('{t}') WHERE name = 'assignee_id'").first():  # nosec B608 - fixed names
            conn.exec_driver_sql(f"UPDATE {t} SET assignee_id = NULL WHERE assignee_id = ''")  # nosec B608 - fixed names
    rb = Rebuilder(conn, VERSION, FALLBACK, {})
    live = rb.live_tables()
    for name in TABLES:
        rb.rebuild(Base.metadata.tables[name], live)
