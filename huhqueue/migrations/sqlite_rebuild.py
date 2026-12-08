"""Make existing SQLite tables match the models' DDL (constraints SQLite can only add by rebuilding a table).

The SQLite "12-step" table rebuild, made safe for live data. Per table, inside the caller's transaction, with foreign
keys OFF (the migration runner's FOREIGN_KEYS_OFF):

1. repair rows that the new constraints would reject - never silently:
   - DATETIME values that are not naive-UTC text ("...T...", "Z", "+01:00", unix numbers) are converted to naive UTC;
   - a value failing a single-column CHECK (ck_<table>_<column>) gets the column's fallback (FALLBACK, else the column
     default; JSON arrays [] and objects {});
   - NULL in a NOT NULL column gets the same fallback;
   - an orphan foreign key is set NULL when the FK is ON DELETE SET NULL; when it is CASCADE the row is removed, as if
     the delete had cascaded;
   - a duplicate under a new unique key: the oldest row (lowest rowid) stays, later ones follow DUPLICATES
     ("quarantine" = removed, "suffix" / "clear" / "regen" = the value is changed);
   a row that has no safe fallback is removed. Every change and every removed row is written to `migration_quarantine`
   (the full row as JSON for removals), so nothing is lost and an operator can review or restore it;
2. create `_new_<table>` from the models' CREATE TABLE (plus any extra live columns the models no longer have, so no
   column is ever dropped), copy every row, check the row count, drop the old table, rename, create the model indexes.

A table whose live DDL already equals the models' (a fresh install, or a second run) is left alone; only its indexes
are synced. Indexes named ix_/uq_ that the models no longer declare are dropped (they were replaced by composites).

SQL here is built with f-strings only for identifiers, which come from models.py / sqlite_master and are quoted by _q;
every value is a bound parameter (hence the `# nosec B608` markers).
"""
from __future__ import annotations

import json
import re
import secrets
from datetime import datetime, timezone

from sqlalchemy import CheckConstraint, ForeignKeyConstraint, UniqueConstraint, text
from sqlalchemy.schema import CreateIndex, CreateTable

QUARANTINE = object()   # FALLBACK value: no safe replacement, the row is removed (and kept in migration_quarantine)

QUARANTINE_DDL = (
    "CREATE TABLE IF NOT EXISTS migration_quarantine ("
    "id INTEGER PRIMARY KEY AUTOINCREMENT, version INTEGER NOT NULL, table_name TEXT NOT NULL, "
    "row_key TEXT NOT NULL DEFAULT '', column_name TEXT NOT NULL DEFAULT '', "
    "reason TEXT NOT NULL CHECK (reason IN ('coerced', 'filled_null', 'normalised_datetime', 'unparsed_datetime', "
    "'orphan_nulled', 'orphan_removed', 'duplicate_removed', 'duplicate_changed', 'invalid_removed', 'null_removed')), "
    "old_value TEXT, row_json TEXT, at TEXT NOT NULL)")

_CANON = "[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9] [0-9][0-9]:[0-9][0-9]:[0-9][0-9]*"
_DT_TYPES = ("UTCDateTime", "DateTime")


def _q(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def _norm(sql: str) -> str:
    body = sql[sql.index("("):] if sql and "(" in sql else (sql or "")
    return re.sub(r"\s+", " ", body).strip()


def _now_text() -> str:
    return datetime.now(timezone.utc).replace(tzinfo=None).strftime("%Y-%m-%d %H:%M:%S.%f")


def canonical_dt(value) -> str | None:
    """Any stored datetime representation -> naive UTC 'YYYY-MM-DD HH:MM:SS.ffffff'; None when it can't be parsed."""
    if isinstance(value, (int, float)):
        d = datetime.fromtimestamp(float(value), tz=timezone.utc)
    else:
        v = str(value).strip()
        try:
            d = datetime.fromisoformat(v[:-1] + "+00:00" if v.endswith("Z") else v)
        except ValueError:
            return None
    if d.tzinfo is not None:
        d = d.astimezone(timezone.utc).replace(tzinfo=None)
    return d.strftime("%Y-%m-%d %H:%M:%S.%f")


class Rebuilder:
    def __init__(self, conn, version: int, fallback: dict | None = None, duplicates: dict | None = None):
        self.conn, self.version = conn, version
        self.fallback = fallback or {}
        self.duplicates = duplicates or {}
        self.stats: dict[str, int] = {}
        self.rebuilt: list[str] = []
        self.dialect = conn.dialect
        self._qready = False

    # ------------------------------------------------------------------ helpers
    def x(self, sql: str, params: dict | None = None):
        return self.conn.execute(text(sql), params or {})

    def _bump(self, reason: str, n: int = 1) -> None:
        self.stats[reason] = self.stats.get(reason, 0) + n

    def log(self, table: str, reason: str, *, rowid=None, column: str = "", old=None, row: dict | None = None) -> None:
        if not self._qready:
            self.x(QUARANTINE_DDL)
            self._qready = True
        self.x("INSERT INTO migration_quarantine (version, table_name, row_key, column_name, reason, old_value, row_json, at) "
               "VALUES (:v, :t, :k, :c, :r, :o, :j, :at)",
               {"v": self.version, "t": table, "k": "" if rowid is None else str(rowid), "c": column, "r": reason,
                "o": None if old is None else str(old), "j": None if row is None else json.dumps(row, default=str),
                "at": _now_text()})
        self._bump(reason)

    def _row(self, table: str, rowid) -> dict:
        r = self.x(f"SELECT * FROM {_q(table)} WHERE rowid = :r", {"r": rowid}).mappings().first()  # nosec B608
        return dict(r) if r else {}

    def remove(self, table: str, rowid, reason: str, column: str = "", old=None) -> None:
        self.log(table, reason, rowid=rowid, column=column, old=old, row=self._row(table, rowid))
        self.x(f"DELETE FROM {_q(table)} WHERE rowid = :r", {"r": rowid})  # nosec B608

    def live_tables(self) -> set[str]:
        return {r[0] for r in self.x("SELECT name FROM sqlite_master WHERE type = 'table'")}

    def live_columns(self, table: str) -> dict[str, dict]:
        return {r[1]: {"type": r[2], "notnull": r[3], "pk": r[5]} for r in self.x(f"PRAGMA table_info({_q(table)})")}

    def model_sql(self, table) -> str:
        return str(CreateTable(table).compile(dialect=self.dialect)).strip()

    def fallback_for(self, table, col):
        key = (table.name, col.name)
        if key in self.fallback:
            return self.fallback[key]
        d = col.default
        if d is not None and getattr(d, "is_scalar", False):
            v = d.arg
            if isinstance(v, bool):
                return str(int(v))
            if isinstance(v, str):
                return "'" + v.replace("'", "''") + "'"
            return str(v)
        tname = type(col.type).__name__
        if tname == "JSONList":
            return "'[]'"
        if tname == "JSONDict":
            return "'{}'"
        if tname in _DT_TYPES and d is not None:
            return f"'{_now_text()}'"
        if col.nullable:
            return "NULL"
        return QUARANTINE

    # ------------------------------------------------------------------ repair steps
    def _datetimes(self, table, live) -> None:
        for col in table.columns:
            if type(col.type).__name__ not in _DT_TYPES or col.name not in live:
                continue
            c = _q(col.name)
            rows = self.x(f"SELECT rowid, {c} FROM {_q(table.name)} WHERE {c} IS NOT NULL AND (typeof({c}) <> 'text' "  # nosec B608
                          f"OR {c} NOT GLOB '{_CANON}' OR length({c}) > 26 OR {c} GLOB '*[TZ+]*')").all()
            for rowid, old in rows:
                new = canonical_dt(old)
                if new is None:
                    self.log(table.name, "unparsed_datetime", rowid=rowid, column=col.name, old=old)
                    continue
                if new != old:
                    self.x(f"UPDATE {_q(table.name)} SET {c} = :v WHERE rowid = :r", {"v": new, "r": rowid})  # nosec B608
                    self.log(table.name, "normalised_datetime", rowid=rowid, column=col.name, old=old)

    def _checks(self, table, live) -> None:
        for ck in table.constraints:
            if not isinstance(ck, CheckConstraint) or not str(ck.name or "").startswith(f"ck_{table.name}_"):
                continue
            cname = str(ck.name)[len(f"ck_{table.name}_"):]
            if cname not in live or cname not in table.c:
                continue
            col = table.c[cname]
            rows = self.x(f"SELECT rowid, {_q(cname)} FROM {_q(table.name)} WHERE NOT ({ck.sqltext})").all()  # nosec B608
            for rowid, old in rows:
                fb = self.fallback_for(table, col)
                if fb is QUARANTINE:
                    self.remove(table.name, rowid, "invalid_removed", cname, old)
                    continue
                self.x(f"UPDATE {_q(table.name)} SET {_q(cname)} = {fb} WHERE rowid = :r", {"r": rowid})  # nosec B608
                self.log(table.name, "coerced", rowid=rowid, column=cname, old=old)

    def _not_null(self, table, live) -> None:
        for col in table.columns:
            if col.nullable or col.primary_key or col.name not in live:
                continue
            c = _q(col.name)
            ids = [r[0] for r in self.x(f"SELECT rowid FROM {_q(table.name)} WHERE {c} IS NULL")]  # nosec B608
            if not ids:
                continue
            fb = self.fallback_for(table, col)
            if fb is QUARANTINE:
                for rowid in ids:
                    self.remove(table.name, rowid, "null_removed", col.name)
                continue
            self.x(f"UPDATE {_q(table.name)} SET {c} = {fb} WHERE {c} IS NULL")  # nosec B608
            self.log(table.name, "filled_null", column=col.name, old=f"{len(ids)} row(s)")

    def _foreign_keys(self, table, live, tables) -> None:
        for fk in table.constraints:
            if not isinstance(fk, ForeignKeyConstraint) or len(fk.columns) != 1:
                continue
            col = list(fk.columns)[0]
            ref_table, ref_col = fk.elements[0].target_fullname.split(".")
            if col.name not in live or ref_table not in tables:
                continue
            c = _q(col.name)
            rows = self.x(f"SELECT rowid, {c} FROM {_q(table.name)} WHERE {c} IS NOT NULL AND {c} NOT IN "  # nosec B608
                          f"(SELECT {_q(ref_col)} FROM {_q(ref_table)} WHERE {_q(ref_col)} IS NOT NULL)").all()
            for rowid, old in rows:
                if (fk.ondelete or "").upper() == "SET NULL" and col.nullable:
                    self.x(f"UPDATE {_q(table.name)} SET {c} = NULL WHERE rowid = :r", {"r": rowid})  # nosec B608
                    self.log(table.name, "orphan_nulled", rowid=rowid, column=col.name, old=old)
                else:
                    self.remove(table.name, rowid, "orphan_removed", col.name, old)

    def _unique_keys(self, table):
        keys = []
        for uc in table.constraints:
            if isinstance(uc, UniqueConstraint) and uc.columns:
                keys.append((uc.name or "_".join(c.name for c in uc.columns), [c.name for c in uc.columns], None))
        for col in table.columns:
            if col.unique:
                keys.append((f"{table.name}.{col.name}", [col.name], None))
        for ix in table.indexes:
            if ix.unique:
                where = ix.dialect_options["sqlite"].get("where")
                keys.append((ix.name, [c.name for c in ix.columns], None if where is None else str(where)))
        return keys

    def _duplicates(self, table, live) -> None:
        for name, cols, where in self._unique_keys(table):
            if not all(c in live for c in cols):
                continue
            cl = ", ".join(_q(c) for c in cols)
            cond = " AND ".join(f"{_q(c)} IS NOT NULL" for c in cols) + (f" AND ({where})" if where else "")
            groups = self.x(f"SELECT group_concat(rid) FROM (SELECT rowid AS rid, {cl} FROM {_q(table.name)} WHERE {cond} "  # nosec B608
                            f"ORDER BY rowid) GROUP BY {cl} HAVING count(*) > 1").all()
            mode = self.duplicates.get(name, "quarantine")
            for (ids,) in groups:
                for rowid in sorted(int(i) for i in str(ids).split(","))[1:]:   # the oldest row keeps the value
                    if mode == "quarantine":
                        self.remove(table.name, rowid, "duplicate_removed", ",".join(cols))
                        continue
                    c = _q(cols[0])
                    old = self.x(f"SELECT {c} FROM {_q(table.name)} WHERE rowid = :r", {"r": rowid}).scalar()  # nosec B608
                    new = {"suffix": f"{old}~{rowid}", "clear": "", "regen": secrets.token_urlsafe(24)}[mode]
                    self.x(f"UPDATE {_q(table.name)} SET {c} = :v WHERE rowid = :r", {"v": new, "r": rowid})  # nosec B608
                    self.log(table.name, "duplicate_changed", rowid=rowid, column=cols[0], old=old)

    # ------------------------------------------------------------------ rebuild
    def sync_indexes(self, table) -> None:
        want = {ix.name: ix for ix in table.indexes}
        have = {r[0] for r in self.x("SELECT name FROM sqlite_master WHERE type = 'index' AND tbl_name = :t "
                                     "AND sql IS NOT NULL", {"t": table.name})}
        for name in sorted(have - set(want)):
            if name.startswith(("ix_", "uq_")):
                self.x(f"DROP INDEX IF EXISTS {_q(name)}")
                self._bump("index_dropped")
        for name, ix in want.items():
            if name not in have:
                self.x(str(CreateIndex(ix).compile(dialect=self.dialect)))
                self._bump("index_created")

    def rebuild(self, table, tables: set[str]) -> bool:
        if table.name not in tables:
            return False
        live = self.live_columns(table.name)
        live_sql = self.x("SELECT sql FROM sqlite_master WHERE type = 'table' AND name = :t", {"t": table.name}).scalar()
        new_sql = self.model_sql(table)
        extra = [c for c in live if c not in table.c]
        self._datetimes(table, live)
        if _norm(live_sql) == _norm(new_sql) and not extra:
            self.sync_indexes(table)
            return False
        self._checks(table, live)
        self._not_null(table, live)
        self._foreign_keys(table, live, tables)
        self._duplicates(table, live)
        before = self.x(f"SELECT count(*) FROM {_q(table.name)}").scalar()  # nosec B608
        tmp = f"_new_{table.name}"
        self.x(f"DROP TABLE IF EXISTS {_q(tmp)}")
        self.x(f"CREATE TABLE {_q(tmp)} " + new_sql[new_sql.index("("):])
        for c in extra:   # never drop a column the models stopped declaring
            self.x(f"ALTER TABLE {_q(tmp)} ADD COLUMN {_q(c)} {live[c]['type'] or ''}")
        dst, src = [], []
        for col in table.columns:
            dst.append(_q(col.name))
            if col.name in live:
                src.append(_q(col.name))
            else:
                fb = self.fallback_for(table, col)
                src.append("NULL" if fb is QUARANTINE else fb)
        for c in extra:
            dst.append(_q(c))
            src.append(_q(c))
        self.x(f"INSERT INTO {_q(tmp)} ({', '.join(dst)}) SELECT {', '.join(src)} FROM {_q(table.name)} ORDER BY rowid")  # nosec B608
        after = self.x(f"SELECT count(*) FROM {_q(tmp)}").scalar()  # nosec B608
        if after != before:
            raise RuntimeError(f"rebuild of {table.name} copied {after} of {before} rows")
        self.x(f"DROP TABLE {_q(table.name)}")
        self.x(f"ALTER TABLE {_q(tmp)} RENAME TO {_q(table.name)}")
        for ix in table.indexes:
            self.x(str(CreateIndex(ix).compile(dialect=self.dialect)))
        self.rebuilt.append(table.name)
        return True

    def run(self, metadata) -> dict:
        tables = self.live_tables()
        for table in metadata.sorted_tables:   # parents first, so a removed parent row's children are orphans next
            self.rebuild(table, tables)
        return {"rebuilt": list(self.rebuilt), **self.stats}
