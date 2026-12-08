"""notification_reads.event_id -> events.id ON DELETE CASCADE (docs/DATABASE.md).

A database that already ran 0020 got the notification_reads table from create_all of the time, without the foreign key,
so read markers outlived pruned events. Rebuilds that one table with the shared helper (orphans go to
migration_quarantine) and drops the redundant user_key index (the unique (user_key, event_id) key leads with it).
"""
from __future__ import annotations

from .sqlite_rebuild import Rebuilder

AFTER_CREATE_ALL = True
FOREIGN_KEYS_OFF = True
BACKUP = True
VERSION = 21
TABLES = ("notification_reads",)


def up(conn) -> None:
    if conn.dialect.name != "sqlite":
        raise RuntimeError("0021 supports SQLite only")
    from ..models import Base
    rb = Rebuilder(conn, VERSION, {}, {})
    live = rb.live_tables()
    for name in TABLES:
        rb.rebuild(Base.metadata.tables[name], live)
