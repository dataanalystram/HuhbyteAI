"""Versioned, forward-only migrations.

Files are `NNNN_name.sql` (statements split on ';') or `NNNN_name.py` with `def up(conn)` (a SQLAlchemy Connection).
Each runs in its own transaction and its version is recorded in `schema_migrations` in that same transaction. On SQLite
the transaction is an explicit `BEGIN IMMEDIATE` (pysqlite would otherwise auto-commit every DDL statement, so a failed
multi-statement migration could leave a half-changed schema); it also takes the write lock, so two processes starting at
once (`serve` + `worker`) apply each migration exactly once: the second one waits, re-reads `schema_migrations` and skips.

Database states:
- fresh (no tables): `create_all` builds the current schema from models.py and every migration is stamped as applied,
  so a migration must leave an existing database equal to what `create_all` makes (tests/test_db_schema.py checks it);
- existing with tables but no `schema_migrations` rows: marked at `0001_baseline` (the schema when the system started);
- otherwise: every newer migration runs in order.

A `.py` migration may set:
- `AFTER_CREATE_ALL = True`: run after `Base.metadata.create_all` (and the add-missing-columns step), for data moves into
  tables newer models add and for rebuilds that need every current column to exist;
- `FOREIGN_KEYS_OFF = True`: run with `PRAGMA foreign_keys=OFF` (SQLite table rebuilds: a DROP TABLE would otherwise
  fire ON DELETE CASCADE into child tables). `PRAGMA foreign_key_check` must come back empty before COMMIT;
- `BACKUP = True`: copy the database file to `<db>.pre-NNNN.bak` (SQLite online backup) before running, when it holds data.
"""
from __future__ import annotations

import importlib
import os
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import inspect, text

HERE = Path(__file__).resolve().parent
_NAME = re.compile(r"^(\d{4})_([a-z0-9_]+)\.(sql|py)$")


class MigrationError(RuntimeError):
    pass


def available() -> list[tuple[int, str, Path]]:
    out = []
    for p in sorted(HERE.iterdir()):
        m = _NAME.match(p.name)
        if m:
            out.append((int(m.group(1)), m.group(2), p))
    return out


def _ensure_table(conn) -> None:
    conn.execute(text("CREATE TABLE IF NOT EXISTS schema_migrations (version INTEGER PRIMARY KEY, name TEXT, applied_at TEXT)"))


def applied(engine) -> list[int]:
    with engine.begin() as conn:
        _ensure_table(conn)
        return [r[0] for r in conn.execute(text("SELECT version FROM schema_migrations ORDER BY version"))]


def _flag(path: Path, name: str) -> bool:
    if path.suffix != ".py":
        return False
    return bool(getattr(importlib.import_module(f"huhqueue.migrations.{path.stem}"), name, False))


def _after(path: Path) -> bool:
    return _flag(path, "AFTER_CREATE_ALL")


def _run(conn, path: Path) -> None:
    if path.suffix == ".sql":
        sql = "\n".join(l for l in path.read_text().splitlines() if not l.strip().startswith("--"))
        for stmt in (x.strip() for x in sql.split(";")):
            if stmt:
                conn.execute(text(stmt))
    else:
        importlib.import_module(f"huhqueue.migrations.{path.stem}").up(conn)


@contextmanager
def locked(engine, fk_off: bool = False):
    """One migration transaction. SQLite: BEGIN IMMEDIATE on an autocommit connection (optionally with foreign keys
    off, checked before COMMIT); other dialects: an ordinary engine.begin()."""
    if engine.dialect.name != "sqlite":
        with engine.begin() as conn:
            _ensure_table(conn)
            yield conn
        return
    with engine.connect() as raw:
        conn = raw.execution_options(isolation_level="AUTOCOMMIT")
        if fk_off:
            conn.exec_driver_sql("PRAGMA foreign_keys=OFF")
        try:
            conn.exec_driver_sql("BEGIN IMMEDIATE")
            try:
                _ensure_table(conn)
                yield conn
                if fk_off:
                    bad = conn.exec_driver_sql("PRAGMA foreign_key_check").fetchall()
                    if bad:
                        raise MigrationError(f"foreign key check failed after migration: {[tuple(b) for b in bad[:5]]}")
                conn.exec_driver_sql("COMMIT")
            except BaseException:
                conn.exec_driver_sql("ROLLBACK")
                raise
        finally:
            if fk_off:
                conn.exec_driver_sql("PRAGMA foreign_keys=ON")


def _user_tables(conn) -> list[str]:
    return [t for t in inspect(conn).get_table_names() if t != "schema_migrations"]


def backup(engine, version: int) -> Path | None:
    """Online copy of a file database before a destructive migration; None for memory/empty databases."""
    db = engine.url.database
    if engine.dialect.name != "sqlite" or not db or db == ":memory:" or db.startswith("file:"):
        return None
    src = Path(db)
    with engine.connect() as conn:
        if not any(conn.exec_driver_sql(f'SELECT 1 FROM "{t}" LIMIT 1').first() for t in _user_tables(conn)):  # nosec B608
            return None
    dst = src.with_name(f"{src.name}.pre-{version:04d}.bak")
    if dst.exists():
        return dst
    a, b = sqlite3.connect(src), sqlite3.connect(dst)
    try:
        a.backup(b)
    finally:
        b.close()
        a.close()
    try:
        os.chmod(dst, 0o600)   # same secrets as the database itself (encrypted tokens, hashes)
    except OSError:  # pragma: no cover - windows
        pass
    return dst


def _apply(engine, after: bool) -> list[int]:
    done = []
    if after and getattr(engine, "_hq_fresh_install", False):
        engine._hq_fresh_install = False
        with locked(engine) as conn:   # create_all just built the current schema: stamp every migration
            have = {r[0] for r in conn.execute(text("SELECT version FROM schema_migrations"))}
            for version, name, _ in available():
                if version not in have:
                    conn.execute(text("INSERT INTO schema_migrations VALUES (:v, :n, :t)"), {"v": version, "n": name, "t": _now()})
        return done
    if not after:
        with locked(engine) as conn:
            have = {r[0] for r in conn.execute(text("SELECT version FROM schema_migrations"))}
            if not have:
                tables = _user_tables(conn)
                if not tables:
                    engine._hq_fresh_install = True
                    return done
                if "channels" in tables:
                    conn.execute(text("INSERT INTO schema_migrations VALUES (1, 'baseline', :t)"), {"t": _now()})
    for version, name, path in available():
        if _after(path) != after:
            continue
        if version in applied(engine):
            continue
        if _flag(path, "BACKUP"):
            backup(engine, version)
        with locked(engine, fk_off=_flag(path, "FOREIGN_KEYS_OFF")) as conn:
            if conn.execute(text("SELECT 1 FROM schema_migrations WHERE version = :v"), {"v": version}).first():
                continue   # another process applied it while we waited for the lock
            _run(conn, path)
            conn.execute(text("INSERT INTO schema_migrations VALUES (:v, :n, :t)"), {"v": version, "n": name, "t": _now()})
        done.append(version)
    return done


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def migrate(engine) -> list[int]:
    return _apply(engine, after=False)


def migrate_after(engine) -> list[int]:
    return _apply(engine, after=True)


def head() -> int:
    return max((v for v, _, _ in available()), default=0)
