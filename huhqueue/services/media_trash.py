"""Library trash: bulk deletes move media to the trash first so the UI can offer Undo, then the worker purges.

A trashed item (Media.deleted_at set) is hidden from the library, answers 404 on every media route and on the public
edge link, and is removed from disk after UNDO_SECONDS. Worker-safe: no FastAPI imports here.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta

from sqlalchemy import select

from ..models import Media

log = logging.getLogger("huhqueue.media_trash")

UNDO_SECONDS = 600          # how long a bulk delete can be undone
PURGE_BATCH = 200           # rows purged per call (the worker calls this every tick)


def purge_file(core, m: Media) -> None:
    """Remove every file that belongs to one media row (original, JPEG copy, end-card renders)."""
    from . import media as media_svc
    media_svc.delete(core, m)
    for p in core.settings.media_dir.glob(f"{m.id}-endcard-*.mp4"):
        p.unlink(missing_ok=True)


def purge_due(core, now: datetime, limit: int = PURGE_BATCH) -> int:
    """Hard-delete trashed media whose undo window has passed. Returns how many rows were purged."""
    cutoff = now - timedelta(seconds=UNDO_SECONDS)
    n = 0
    with core.db.session() as s:
        rows = list(s.scalars(select(Media).where(Media.deleted_at.is_not(None), Media.deleted_at <= cutoff)
                              .order_by(Media.deleted_at).limit(limit)))
        for m in rows:
            try:
                purge_file(core, m)
            except OSError as e:   # a file we can't remove must not keep the row (and the rest) around forever
                log.warning("could not remove media file for %s: %s", m.id, e.__class__.__name__)
            s.delete(m)
            n += 1
    sweep_zips(core, now)
    return n


def sweep_zips(core, now: datetime, max_age: int = 3600) -> int:
    """Remove bulk-download zips a dropped connection left behind (normally deleted once sent)."""
    gone = 0
    for p in core.settings.media_dir.glob(".zip-out-*.zip"):
        try:
            if now.timestamp() - p.stat().st_mtime > max_age:
                p.unlink(missing_ok=True)
                gone += 1
        except OSError:
            continue
    return gone
