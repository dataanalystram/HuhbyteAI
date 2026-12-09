"""Database schema hardening (migration 0020, docs/DATABASE.md): constraints, keys, indexes, UTC, JSON, pragmas, and an
upgrade of a database that main's scripts/demo_seed.py filled (tests/fixtures/main_demo_seed.sql) with every row kept."""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from sqlalchemy import delete, select, text
from sqlalchemy.exc import IntegrityError

from huhqueue import models as M
from huhqueue.db import Database
from huhqueue.migrations import applied, head
from huhqueue.migrations.sqlite_rebuild import canonical_dt

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests" / "fixtures" / "main_demo_seed.sql"
REMOVED = ("orphan_removed", "duplicate_removed", "invalid_removed", "null_removed")


def _old_db(path: Path, extra_sql: str = "") -> Path:
    con = sqlite3.connect(path)
    con.executescript(FIXTURE.read_text())
    if extra_sql:
        con.executescript(extra_sql)
    con.commit()
    con.close()
    return path


def _counts(path: Path) -> dict:
    con = sqlite3.connect(path)
    try:
        names = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'")]
        return {n: con.execute(f'SELECT count(*) FROM "{n}"').fetchone()[0] for n in names}
    finally:
        con.close()


def _schema(engine) -> dict:
    """Comparable schema: per table the normalised CREATE body, plus every named index's definition."""
    out = {}
    with engine.connect() as c:
        for name, typ, sql in c.exec_driver_sql("SELECT name, type, sql FROM sqlite_master WHERE sql IS NOT NULL "
                                                "AND name NOT LIKE 'sqlite_%' AND name NOT IN ('schema_migrations', "
                                                "'migration_quarantine', 'sqlite_stat1')"):
            body = re.sub(r"\s+", " ", sql[sql.index("(") if typ == "table" else sql.index(" ON "):]).strip()
            out[(typ, name)] = body.replace('"', "")
    return out


# A pre-0020 database also had rows the new constraints reject: every one must be repaired or kept in the quarantine
LEGACY = """
INSERT INTO users (id, email, name, role, password_hash, totp_secret_enc, totp_enabled, recovery_hashes, invite_token_hash,
  channel_ids, channel_access, handle, invited_by, disabled, created_at) VALUES
  ('us_a', 'a@example.com', 'A', 'superuser', '', '', 0, '[]', 'samehash', '[]', '{}', 'a', '', 0, '2026-01-02T03:04:05+02:00'),
  ('us_b', 'b@example.com', 'B', 'editor', '', '', 0, '[]', 'samehash', '[]', '{}', 'b', '', 0, '2026-01-02 03:04:05');
INSERT INTO user_sessions (id, user_id, secret_hash, created_at, last_seen_at, ip, user_agent) VALUES
  ('ss_ok', 'us_b', 'h1', '2026-01-02 03:04:05', '2026-01-02 03:04:05', '', ''),
  ('ss_gone', 'us_deleted', 'h2', '2026-01-02 03:04:05', '2026-01-02 03:04:05', '', '');
INSERT INTO api_tokens (id, name, token_hash, prefix, scopes, tools, require_approval, rate_per_min, created_at, user_id) VALUES
  ('tk_1', 'one', 'hash1', 'hq_abcd', '["read"]', '[]', 1, 60, '2026-01-02 03:04:05', NULL),
  ('tk_2', 'two', 'hash2', 'hq_abcd', '["read"]', 'null', 1, 60, '2026-01-02 03:04:05', NULL),
  ('tk_3', 'orphan-user', 'hash3', 'hq_wxyz', '["read"]', '[]', 1, 60, '2026-01-02 03:04:05', 'us_deleted');
INSERT INTO events (at, level, kind, message, target_id, channel_id, notify, read, user_id) VALUES
  ('2026-01-02 03:04:05', 'loud', 'weird_kind', 'bad enums', NULL, NULL, 1, 0, NULL),
  ('2026-01-02 03:04:05', 'info', 'mention', 'for a removed user', NULL, NULL, 1, 0, 'us_deleted'),
  ('2026-01-02 03:04:05', 'info', 'sent', 'target gone', 'pt_deleted', NULL, 0, 0, NULL);
INSERT INTO revisions (post_id, rev, at, actor, snapshot) VALUES ('po_deleted', 1, '2026-01-02 03:04:05', 'x', '{}');
INSERT INTO link_clicks (link_id, at, referrer, ua_hash, device) VALUES ('ln_deleted', '2026-01-02 03:04:05', '', '', '');
INSERT INTO settings (key, value) VALUES ('broken', 'not json');
"""


# ------------------------------------------------------------------------------------------------ upgrade path
def test_upgrade_demo_seed_keeps_every_row(tmp_path):
    old = _old_db(tmp_path / "huhqueue.db", LEGACY)
    before = _counts(old)
    assert before["post_targets"] == 12 and before["channels"] == 3 and "migration_quarantine" not in before
    db = Database(f"sqlite:///{old}")
    assert max(applied(db.engine)) == head() and 20 in applied(db.engine)
    after = _counts(old)
    with db.engine.connect() as c:
        q = c.exec_driver_sql("SELECT table_name, row_key, column_name, reason, old_value, row_json FROM migration_quarantine").all()
        removed = {}
        for t, *_rest in [r for r in q if r[3] in REMOVED]:
            removed[t] = removed.get(t, 0) + 1
        for t, n in before.items():
            if t == "schema_migrations":
                continue
            # nothing disappears: a row is either still there or kept in the quarantine
            assert after[t] + removed.get(t, 0) == n, (t, n, after[t], removed.get(t))
        reasons = {(r[0], r[2], r[3]) for r in q}
        assert ("users", "role", "coerced") in reasons and ("users", "created_at", "normalised_datetime") in reasons
        assert ("user_sessions", "user_id", "orphan_removed") in reasons
        assert ("api_tokens", "user_id", "orphan_removed") in reasons     # never NULL: that would be an owner token
        assert ("api_tokens", "prefix", "duplicate_changed") in reasons
        assert ("api_tokens", "tools", "coerced") in reasons             # JSON null in a list column -> []
        assert ("users", "invite_token_hash", "duplicate_changed") in reasons
        assert ("events", "user_id", "orphan_removed") in reasons        # never NULL: that would be a broadcast
        assert ("events", "target_id", "orphan_nulled") in reasons
        assert ("events", "kind", "coerced") in reasons and ("events", "level", "coerced") in reasons
        assert ("revisions", "post_id", "orphan_removed") in reasons and ("link_clicks", "link_id", "orphan_removed") in reasons
        assert ("settings", "value", "invalid_removed") in reasons
        kept = next(r for r in q if r[0] == "settings" and r[3] == "invalid_removed")
        assert json.loads(kept[5])["value"] == "not json"                 # the full row is kept
        assert c.exec_driver_sql("SELECT role, created_at FROM users WHERE id = 'us_a'").one() == \
            ("viewer", "2026-01-02 01:04:05.000000")
        assert c.exec_driver_sql("SELECT invite_token_hash FROM users ORDER BY id").scalars().all() == ["samehash", ""]
        assert c.exec_driver_sql("PRAGMA foreign_key_check").all() == []
        assert c.exec_driver_sql("PRAGMA integrity_check").scalar() == "ok"
        assert c.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1
        # the demo posts are all still there, with their channels, media and schedule
        assert c.exec_driver_sql("SELECT count(*) FROM post_targets pt JOIN posts p ON p.id = pt.post_id "
                                 "JOIN channels ch ON ch.id = pt.channel_id").scalar() == 12
        assert c.exec_driver_sql("SELECT count(*) FROM slots").scalar() == 42
    assert (tmp_path / "huhqueue.db.pre-0020.bak").exists()
    assert _counts(tmp_path / "huhqueue.db.pre-0020.bak")["users"] == before["users"]   # the untouched copy
    # the upgraded schema is exactly what a fresh install gets from the models
    fresh = Database(f"sqlite:///{tmp_path}/fresh.db")
    assert _schema(db.engine) == _schema(fresh.engine)
    # idempotent: opening again changes nothing
    n_q = len(q)
    Database(f"sqlite:///{old}")
    with db.engine.connect() as c:
        assert c.exec_driver_sql("SELECT count(*) FROM migration_quarantine").scalar() == n_q
    assert _counts(old) == after


def test_upgraded_demo_db_serves_the_app(tmp_path, monkeypatch):
    """The upgraded demo database still works through the app: queue, posts, media and comments read back."""
    _old_db(tmp_path / "huhqueue.db")
    for k in ("HUHQ_SECRET_KEY",):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("HUHQ_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("HUHQ_ENABLE_FAKE", "1")
    from huhqueue.core import Core
    core = Core()
    with core.db.session() as s:
        t = s.scalars(select(M.PostTarget).where(M.PostTarget.status == "scheduled")).first()
        assert t.channel.provider in ("instagram", "tiktok", "youtube") and t.post.caption
        assert isinstance(t.options, dict) and isinstance(t.post.tags, list)
        assert s.scalar(select(M.Media).limit(1)).public_token


@pytest.mark.skipif(not __import__("shutil").which("ffmpeg"), reason="demo_seed makes its demo clips with ffmpeg")
def test_demo_seed_runs_on_new_schema(tmp_path):
    import os
    import subprocess
    import sys
    # the real PATH: the skipif above found ffmpeg on it (Homebrew installs it in /opt/homebrew/bin, not /usr/bin)
    env = {"HUHQ_DATA_DIR": str(tmp_path), "HUHQ_ENABLE_FAKE": "1", "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
           "PYTHONPATH": str(ROOT)}
    r = subprocess.run([sys.executable, "-W", "ignore", str(ROOT / "scripts" / "demo_seed.py")], env=env,
                       capture_output=True, text=True, timeout=300)
    if "died with <Signals.SIGKILL" in r.stderr:   # ffmpeg killed by the sandbox's memory limit, not a schema problem
        pytest.skip("ffmpeg was killed by the environment")
    assert r.returncode == 0, r.stderr[-2000:]
    n = _counts(tmp_path / "huhqueue.db")
    assert n["post_targets"] == 12 and n["comments"] == 4 and n["ideas"] == 4


def test_minimal_legacy_table_upgrades(tmp_path):
    """A very old database (a 3-column channels table) still upgrades: NULLs get defaults, nothing is dropped."""
    old = tmp_path / "old.db"
    con = sqlite3.connect(old)
    con.executescript("CREATE TABLE channels (id TEXT PRIMARY KEY, provider TEXT, external_id TEXT, legacy_note TEXT);"
                      "INSERT INTO channels VALUES ('ch_1', 'fake', 'e1', 'keep me');")
    con.close()
    db = Database(f"sqlite:///{old}")
    with db.engine.connect() as c:
        row = c.exec_driver_sql("SELECT status, meta, daily_limit, legacy_note FROM channels").one()
        assert row == ("active", "{}", 2, "keep me")   # an unknown column is kept, never dropped


def test_failed_migration_rolls_back(tmp_path, monkeypatch):
    old = _old_db(tmp_path / "huhqueue.db")
    from huhqueue.migrations import sqlite_rebuild
    real = sqlite_rebuild.Rebuilder.rebuild
    calls = []

    def boom(self, table, tables):
        calls.append(table.name)
        if len(calls) == 5:
            raise RuntimeError("disk on fire")
        return real(self, table, tables)
    # The reference is the schema as it stands right before 0020 runs: create_all + add-missing-columns commit first
    # and add the tables/columns of the branches merged before 0020 (notification_reads, comments.assignee_id, ...).
    import huhqueue.migrations as migs
    monkeypatch.setattr(migs, "migrate_after", lambda engine: [])
    Database(f"sqlite:///{old}").engine.dispose()
    monkeypatch.undo()
    monkeypatch.setattr(sqlite_rebuild.Rebuilder, "rebuild", boom)
    before_sql = sqlite3.connect(old).execute("SELECT group_concat(sql, ';') FROM sqlite_master").fetchone()[0]
    assert "notification_reads" in before_sql and '"assignee_id"' in before_sql
    with pytest.raises(RuntimeError, match="disk on fire"):
        Database(f"sqlite:///{old}")
    con = sqlite3.connect(old)
    assert con.execute("SELECT group_concat(sql, ';') FROM sqlite_master").fetchone()[0] == before_sql
    assert 20 not in [r[0] for r in con.execute("SELECT version FROM schema_migrations")]
    assert con.execute("PRAGMA foreign_keys").fetchone()[0] == 0   # a fresh sqlite3 connection: default off
    con.close()
    monkeypatch.setattr(sqlite_rebuild.Rebuilder, "rebuild", real)
    db = Database(f"sqlite:///{old}")                                # and the next start finishes the job
    assert 20 in applied(db.engine)


def test_two_processes_migrate_once(tmp_path):
    old = _old_db(tmp_path / "huhqueue.db")
    errors, dbs = [], []

    def start():
        try:
            dbs.append(Database(f"sqlite:///{old}"))
        except Exception as e:  # pragma: no cover - the assertion below shows it
            errors.append(e)
    th = [threading.Thread(target=start) for _ in range(3)]
    [t.start() for t in th]
    [t.join(120) for t in th]
    assert not errors and len(dbs) == 3
    con = sqlite3.connect(old)
    assert con.execute("SELECT count(*) FROM schema_migrations WHERE version = 20").fetchone()[0] == 1
    assert con.execute("PRAGMA integrity_check").fetchone()[0] == "ok"


def test_fresh_install_is_stamped(tmp_path):
    db = Database(f"sqlite:///{tmp_path}/fresh.db")
    assert applied(db.engine) == [v for v, _, _ in __import__("huhqueue.migrations", fromlist=["available"]).available()]
    with db.engine.connect() as c:
        assert not c.exec_driver_sql("SELECT name FROM sqlite_master WHERE name = 'migration_quarantine'").all()



# The 0021/0022 clauses a database that ran 0020 on its own lacks: those columns/tables came from create_all and
# add-missing-columns of the time (nullable, no FK, no CHECK), and these indexes did not exist yet
_POST_0020 = {
    "notification_reads": ("fk_notification_reads_event_id",),
    "comments": ("fk_comments_assignee_id", "ck_comments_tags", "ck_comments_sentiment"),
    "contacts": ("fk_contacts_assignee_id", "ck_contacts_aliases", "ck_contacts_source"),
}
_POST_0020_INDEXES = ("ix_comments_assignee_id", "ix_comments_unread", "ix_contacts_assignee_id")


def _as_of_0020(path: Path) -> None:
    """Turn a head database into what 0020 left: strip the 0021/0022 constraints and indexes, unstamp 21 and 22."""
    con = sqlite3.connect(path)   # a plain sqlite3 connection: foreign keys off, as the 0020-era app wrote them
    con.isolation_level = None
    con.execute("BEGIN")
    for idx in _POST_0020_INDEXES:
        con.execute(f'DROP INDEX "{idx}"')
    for table, names in _POST_0020.items():
        sql = con.execute("SELECT sql FROM sqlite_master WHERE type = 'table' AND name = ?", (table,)).fetchone()[0]
        head_, body = sql.split("(", 1)
        parts = [p for p in re.split(r",\s*\n", body.rsplit(")", 1)[0]) if not any(n in p for n in names)]
        if table == "contacts":   # email was nullable before 0022
            parts = [p.replace("email VARCHAR NOT NULL", "email VARCHAR") for p in parts]
        indexes = [r[0] for r in con.execute("SELECT sql FROM sqlite_master WHERE type = 'index' AND tbl_name = ? "
                                             "AND sql IS NOT NULL", (table,))]
        con.execute(f'CREATE TABLE "_old_{table}" (' + ",\n".join(parts) + "\n)")
        con.execute(f'INSERT INTO "_old_{table}" SELECT * FROM "{table}"')  # nosec B608 - test identifiers
        con.execute(f'DROP TABLE "{table}"')
        con.execute(f'ALTER TABLE "_old_{table}" RENAME TO "{table}"')
        for ix in indexes:
            con.execute(ix)
    con.execute("DELETE FROM schema_migrations WHERE version IN (21, 22)")
    con.execute("COMMIT")
    con.close()


def test_upgrade_from_0020_adds_0021_0022_constraints_and_keeps_rows(tmp_path):
    path = tmp_path / "huhqueue.db"
    db = Database(f"sqlite:///{path}")
    with db.session() as s:
        u = M.User(email="ed@example.com", name="Ed")
        s.add(u)
        ch = _channel(s)
        s.flush()
        e_keep, e_gone = M.Event(message="kept", notify=True), M.Event(message="pruned later", notify=True)
        s.add_all([e_keep, e_gone])
        s.flush()
        s.add_all([M.NotificationRead(user_key="_owner", event_id=e_keep.id),
                   M.NotificationRead(user_key=u.id, event_id=e_gone.id)])
        s.add_all([M.Comment(id=f"cm_{i}", channel_id=ch.id, external_id=f"x{i}", tags=[]) for i in range(5)])
        s.add_all([M.Contact(id=f"ct_{i}", handle=f"h{i}") for i in range(4)])
        uid, gone_event = u.id, e_gone.id
    db.engine.dispose()
    _as_of_0020(path)
    con = sqlite3.connect(path)
    # what the 0020-era app could write: no FK, no CHECK on these columns
    con.executescript(f"""
        DELETE FROM events WHERE id = {gone_event};
        UPDATE comments SET assignee_id = '{uid}', sentiment = 'positive', tags = '["vip"]' WHERE id = 'cm_0';
        UPDATE comments SET assignee_id = '' WHERE id = 'cm_1';
        UPDATE comments SET assignee_id = 'us_removed' WHERE id = 'cm_2';
        UPDATE comments SET sentiment = 'angry' WHERE id = 'cm_3';
        UPDATE comments SET tags = 'not json' WHERE id = 'cm_4';
        UPDATE contacts SET assignee_id = '{uid}', aliases = '["old"]', source = 'import' WHERE id = 'ct_0';
        UPDATE contacts SET source = 'csv', aliases = '{{' WHERE id = 'ct_1';
        UPDATE contacts SET email = NULL, assignee_id = 'us_removed' WHERE id = 'ct_2';
        UPDATE contacts SET assignee_id = '' WHERE id = 'ct_3';
    """)
    con.close()
    con = sqlite3.connect(path)
    assert not [r for r in con.execute("PRAGMA foreign_key_list(notification_reads)")]
    versions = {r[0] for r in con.execute("SELECT version FROM schema_migrations")}
    assert 20 in versions and not {21, 22} & versions
    con.close()
    before = _counts(path)

    db = Database(f"sqlite:///{path}")
    assert {21, 22} <= set(applied(db.engine)) and max(applied(db.engine)) == head()
    after = _counts(path)
    with db.engine.connect() as c:
        q = c.exec_driver_sql("SELECT version, table_name, row_key, column_name, reason FROM migration_quarantine").all()
        removed = {}
        for _v, t, *_rest in [r for r in q if r[4] in REMOVED]:
            removed[t] = removed.get(t, 0) + 1
        for t, n in before.items():   # no row is lost: still there, or kept in the quarantine
            if t not in ("schema_migrations", "migration_quarantine"):
                assert after[t] + removed.get(t, 0) == n, (t, n, after[t], removed.get(t))
        assert removed == {"notification_reads": 1}   # only the read marker of the pruned event (CASCADE)
        assert after["comments"] == 5 and after["contacts"] == 4 and after["notification_reads"] == 1
        reasons = {(v, t, col, why) for v, t, _k, col, why in q}
        assert (21, "notification_reads", "event_id", "orphan_removed") in reasons
        assert (22, "comments", "assignee_id", "orphan_nulled") in reasons
        assert (22, "comments", "sentiment", "coerced") in reasons and (22, "comments", "tags", "coerced") in reasons
        assert (22, "contacts", "source", "coerced") in reasons and (22, "contacts", "aliases", "coerced") in reasons
        assert (22, "contacts", "email", "filled_null") in reasons
        # the constraints are there now
        fks = {t: {(r[3], r[2], r[6]) for r in c.exec_driver_sql(f"PRAGMA foreign_key_list({t})")} for t in _POST_0020}
        assert ("event_id", "events", "CASCADE") in fks["notification_reads"]
        assert ("assignee_id", "users", "SET NULL") in fks["comments"]
        assert ("assignee_id", "users", "SET NULL") in fks["contacts"]
        ddl = {t: c.exec_driver_sql("SELECT sql FROM sqlite_master WHERE name = ?", (t,)).scalar() for t in _POST_0020}
        for t, names in _POST_0020.items():
            assert all(n in ddl[t] for n in names), t
        assert "email VARCHAR NOT NULL" in ddl["contacts"]
        idx = {r[0] for r in c.exec_driver_sql("SELECT name FROM sqlite_master WHERE type = 'index'")}
        assert set(_POST_0020_INDEXES) <= idx
        # the repaired values
        cm = dict(c.exec_driver_sql("SELECT id, assignee_id FROM comments").all())
        assert cm == {"cm_0": uid, "cm_1": None, "cm_2": None, "cm_3": None, "cm_4": None}
        assert c.exec_driver_sql("SELECT sentiment, tags FROM comments WHERE id = 'cm_0'").one() == ("positive", '["vip"]')
        assert c.exec_driver_sql("SELECT sentiment FROM comments WHERE id = 'cm_3'").scalar() is None
        assert c.exec_driver_sql("SELECT tags FROM comments WHERE id = 'cm_4'").scalar() == "[]"
        ct = {r[0]: r[1:] for r in c.exec_driver_sql("SELECT id, assignee_id, source, aliases, email FROM contacts")}
        assert ct["ct_0"] == (uid, "import", '["old"]', "")
        assert ct["ct_1"][1:3] == ("comments", "[]")
        assert ct["ct_2"][0] is None and ct["ct_2"][3] == "" and ct["ct_3"][0] is None
        assert c.exec_driver_sql("PRAGMA foreign_key_check").all() == []
        assert c.exec_driver_sql("PRAGMA integrity_check").scalar() == "ok"
        # and the FKs act: removing the teammate unassigns, deleting the event drops its read marker
        c.exec_driver_sql("PRAGMA foreign_keys=ON")
        c.exec_driver_sql(f"DELETE FROM users WHERE id = '{uid}'")
        c.exec_driver_sql("DELETE FROM events")
        assert c.exec_driver_sql("SELECT count(*) FROM comments WHERE assignee_id IS NOT NULL").scalar() == 0
        assert c.exec_driver_sql("SELECT count(*) FROM contacts WHERE assignee_id IS NOT NULL").scalar() == 0
        assert c.exec_driver_sql("SELECT count(*) FROM notification_reads").scalar() == 0
        c.rollback()
    assert (tmp_path / "huhqueue.db.pre-0021.bak").exists() and (tmp_path / "huhqueue.db.pre-0022.bak").exists()
    fresh = Database(f"sqlite:///{tmp_path}/fresh.db")
    assert _schema(db.engine) == _schema(fresh.engine)   # the upgraded schema is what a fresh install gets
    n_q = len(q)
    Database(f"sqlite:///{path}")                         # idempotent
    with db.engine.connect() as c:
        assert c.exec_driver_sql("SELECT count(*) FROM migration_quarantine").scalar() == n_q


# ------------------------------------------------------------------------------------------------ pragmas
def test_pragmas(core):
    with core.db.engine.connect() as c:
        assert c.exec_driver_sql("PRAGMA journal_mode").scalar() == "wal"
        assert c.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1
        assert c.exec_driver_sql("PRAGMA busy_timeout").scalar() == 30000
        assert c.exec_driver_sql("PRAGMA synchronous").scalar() == 1   # NORMAL


# ------------------------------------------------------------------------------------------------ constraints
def _channel(s, **kw):
    ch = M.Channel(provider="fake", external_id=kw.pop("external_id", "e1"), **kw)
    s.add(ch)
    s.flush()
    return ch


@pytest.mark.parametrize("model,field,value", [
    (M.User, "role", "superuser"), (M.PostTarget, "status", "published"), (M.PostTarget, "schedule_mode", "later"),
    (M.Channel, "status", "zombie"), (M.Comment, "status", "deleted"), (M.Event, "kind", "nope"),
    (M.Event, "level", "loud"), (M.WebhookDelivery, "status", "maybe"), (M.Automation, "kind", "cron"),
    (M.Slot, "weekday", 7), (M.Slot, "time", "25:99"), (M.Media, "kind", "gif")])
def test_enum_checks(core, model, field, value):
    with pytest.raises(IntegrityError, match="CHECK constraint failed"):
        with core.db.session() as s:
            ch = _channel(s)
            base = {M.User: dict(email="x@example.com"), M.PostTarget: dict(post=M.Post(), channel_id=ch.id),
                    M.Channel: dict(provider="fake", external_id="e2"), M.Comment: dict(channel_id=ch.id, external_id="c"),
                    M.Event: dict(message="m"), M.WebhookDelivery: dict(webhook_id=_wh(s)),
                    M.Automation: dict(kind="rss"), M.Slot: dict(channel_id=ch.id, weekday=1, time="09:00"),
                    M.Media: dict(filename="a", stored_name="a", mime="image/png", kind="image")}[model]
            s.add(model(**{**base, field: value}))


def _wh(s):
    w = M.Webhook(url="https://example.com/h")
    s.add(w)
    s.flush()
    return w.id


def test_json_checks_and_typed_json(core):
    with core.db.session() as s:
        p = M.Post(caption="x", tags=None, media_ids=None)   # None in a list column is stored as [], never JSON null
        s.add(p)
        s.flush()
        assert s.execute(text("SELECT tags, media_ids FROM posts WHERE id = :i"), {"i": p.id}).one() == ("[]", "[]")
    with pytest.raises(IntegrityError, match="ck_posts_tags"):
        with core.db.session() as s:
            s.add(M.Post(caption="x", tags={"not": "a list"}))
    with pytest.raises(IntegrityError, match="ck_channels_meta"):
        with core.db.session() as s:
            s.execute(text("INSERT INTO channels (id, provider, external_id, username, display_name, avatar_url, scopes, "
                           "status, status_detail, timezone, daily_limit, paused, meta, created_at, updated_at) VALUES "
                           "('ch_j', 'fake', 'j', '', '', '', '', 'active', '', 'UTC', 2, 0, 'nope{', '2026-01-01', '2026-01-01')"))


def test_unique_keys(core):
    with pytest.raises(IntegrityError, match="UNIQUE"):
        with core.db.session() as s:   # one channel per network account
            _channel(s, external_id="dup")
            _channel(s, external_id="dup")
    with pytest.raises(IntegrityError, match="UNIQUE"):
        with core.db.session() as s:
            s.add_all([M.User(email="a@example.com", invite_token_hash="h"), M.User(email="b@example.com", invite_token_hash="h")])
    with core.db.session() as s:   # an empty invite hash is not a key
        s.add_all([M.User(email="c@example.com", invite_token_hash=""), M.User(email="d@example.com", invite_token_hash="")])
    with pytest.raises(IntegrityError, match="UNIQUE"):
        with core.db.session() as s:
            s.add_all([M.ApiToken(token_hash="x1", prefix="hq_same"), M.ApiToken(token_hash="x2", prefix="hq_same")])
    with pytest.raises(IntegrityError, match="UNIQUE"):
        with core.db.session() as s:
            ch = _channel(s, external_id="slots")
            s.add_all([M.Slot(channel_id=ch.id, weekday=1, time="09:00"), M.Slot(channel_id=ch.id, weekday=1, time="09:00")])
    with pytest.raises(IntegrityError, match="UNIQUE"):
        with core.db.session() as s:
            s.add_all([M.Media(filename="a", stored_name="a", mime="image/png", kind="image", public_token="t"),
                       M.Media(filename="b", stored_name="b", mime="image/png", kind="image", public_token="t")])


def test_foreign_keys_and_on_delete(core):
    with core.db.session() as s:
        ch = _channel(s)
        u = M.User(email="ana@example.com", role="editor")
        s.add(u)
        p = M.Post(caption="x")
        t = M.PostTarget(post=p, channel_id=ch.id)
        s.add_all([p, t])
        s.flush()
        s.add_all([M.UserSession(user_id=u.id, secret_hash="s1"), M.ApiToken(token_hash="th", prefix="hq_fk", user_id=u.id),
                   M.Event(message="personal", notify=True, user_id=u.id), M.Event(message="on target", target_id=t.id),
                   M.Revision(post_id=p.id, rev=1), M.PostNote(post_id=p.id, author_id=u.id, text="hi")])
        ln = M.Link(code="abc", url="https://example.com")
        s.add(ln)
        s.flush()
        s.add(M.LinkClick(link_id=ln.id))
        uid, pid, tid, lid = u.id, p.id, t.id, ln.id
    with core.db.session() as s:
        s.execute(delete(M.User).where(M.User.id == uid))   # sessions, tokens, personal notifications go with the user
        assert not s.scalars(select(M.UserSession).where(M.UserSession.user_id == uid)).all()
        assert not s.scalars(select(M.ApiToken).where(M.ApiToken.user_id == uid)).all()
        assert not s.scalars(select(M.Event).where(M.Event.message == "personal")).all()
        assert s.scalar(select(M.PostNote.author_id).where(M.PostNote.post_id == pid)) is None   # the note stays
        s.execute(delete(M.PostTarget).where(M.PostTarget.id == tid))
        assert s.scalar(select(M.Event).where(M.Event.message == "on target")).target_id is None   # timeline stays
        s.execute(delete(M.Post).where(M.Post.id == pid))
        assert not s.scalars(select(M.Revision).where(M.Revision.post_id == pid)).all()
        assert not s.scalars(select(M.PostNote).where(M.PostNote.post_id == pid)).all()
        s.execute(delete(M.Link).where(M.Link.id == lid))
        assert not s.scalars(select(M.LinkClick).where(M.LinkClick.link_id == lid)).all()
    with pytest.raises(IntegrityError, match="FOREIGN KEY"):
        with core.db.session() as s:
            s.add(M.UserSession(user_id="us_nobody", secret_hash="s2"))


def test_every_foreign_key_column_is_indexed():
    for t in M.Base.metadata.sorted_tables:
        leading = {list(ix.columns)[0].name for ix in t.indexes}
        leading |= {list(c.columns)[0].name for c in t.constraints if c.__class__.__name__ in ("UniqueConstraint", "PrimaryKeyConstraint") and c.columns}
        for fk in t.foreign_keys:
            assert fk.parent.name in leading, f"{t.name}.{fk.parent.name} has no index"


# ------------------------------------------------------------------------------------------------ UTC
def test_datetimes_stored_as_naive_utc(core):
    aware = datetime(2026, 6, 1, 12, 0, tzinfo=timezone(timedelta(hours=2)))
    with core.db.session() as s:
        e = M.Event(message="tz", at=aware)
        s.add(e)
        s.flush()
        raw = s.execute(text("SELECT at FROM events WHERE id = :i"), {"i": e.id}).scalar()
        assert raw.startswith("2026-06-01 10:00:00")
        # a comparison with an aware bound is converted too
        assert s.scalar(select(M.Event.id).where(M.Event.id == e.id, M.Event.at >= aware)) == e.id
    assert canonical_dt("2026-01-01T10:00:00Z") == "2026-01-01 10:00:00.000000"
    assert canonical_dt("2026-01-01 10:00:00-05:00") == "2026-01-01 15:00:00.000000"
    assert canonical_dt(0) == "1970-01-01 00:00:00.000000"
    assert canonical_dt("garbage") is None


# ------------------------------------------------------------------------------------------------ hot queries
PLANS = {
    "ix_post_targets_queue": "SELECT id FROM post_targets WHERE channel_id = 'c' AND status IN ('scheduled', 'sent')",
    "ix_post_targets_due": "SELECT post_targets.id FROM post_targets JOIN channels ON channels.id = post_targets.channel_id "
                           "WHERE post_targets.status = 'scheduled' AND post_targets.scheduled_at <= '2026' "
                           "ORDER BY post_targets.scheduled_at",
    "ix_post_targets_sent": "SELECT id FROM post_targets WHERE status = 'sent' AND published_at >= '2026'",
    "ix_events_bell": "SELECT id FROM events WHERE notify = 1 AND read = 0 AND user_id = 'u'",
    "ix_media_live": "SELECT id FROM media WHERE deleted_at IS NULL ORDER BY created_at DESC LIMIT 500",
    "ix_media_folder_live": "SELECT id FROM media WHERE deleted_at IS NULL AND folder = 'f' ORDER BY created_at DESC",
    "uq_media_public_token": "SELECT id FROM media WHERE public_token = 't'",
    "ix_audit_log_token_at": "SELECT count(*) FROM audit_log WHERE token_id = 't' AND at >= '2026' AND status < 400",
    "ix_audit_log_at": "SELECT id FROM audit_log WHERE at >= '2026' AND at < '2027'",
    "ix_comments_inbox": "SELECT id FROM comments WHERE is_own = 0 AND status = 'open' ORDER BY at DESC LIMIT 50",
    "ix_comments_channel_inbox": "SELECT id FROM comments WHERE channel_id = 'c' AND is_own = 0 ORDER BY at DESC",
    "ix_webhook_deliveries_due": "SELECT id FROM webhook_deliveries WHERE status = 'pending' AND next_attempt_at <= '2026'",
    "ix_automations_due": "SELECT id FROM automations WHERE active = 1 AND next_run_at <= '2026'",
    "ix_link_clicks_link_at": "SELECT at FROM link_clicks WHERE link_id = 'l' AND at >= '2026'",
}


@pytest.mark.parametrize("index", sorted(PLANS))
def test_hot_queries_use_their_index(core, index):
    with core.db.engine.connect() as c:
        plan = " ; ".join(r[3] for r in c.exec_driver_sql("EXPLAIN QUERY PLAN " + PLANS[index]))
    assert f"INDEX {index} " in plan + " ", plan


def test_bell_query_is_an_index_search(core):
    with core.db.engine.connect() as c:
        plan = " ; ".join(r[3] for r in c.exec_driver_sql(
            "EXPLAIN QUERY PLAN SELECT id FROM events WHERE notify = 1 AND (user_id IS NULL OR user_id = 'u') "
            "ORDER BY id DESC LIMIT 200"))
    assert "ix_events_bell" in plan and "SCAN events" not in plan, plan


# ------------------------------------------------------------------------------------------------ code <-> schema enums
def test_enum_lists_match_the_code():
    from huhqueue import teams
    from huhqueue.services import growth, posts
    from huhqueue.services.events import NOTIFY_KINDS
    assert M.ROLES == teams.ROLES
    assert M.AUTOMATION_KINDS == growth.KINDS
    assert set(NOTIFY_KINDS) <= set(M.EVENT_KINDS)
    assert {"queue", "custom", "now", "draft"} == set(M.SCHEDULE_MODES) and "prioritize" in posts.WHEN
    src = "\n".join(p.read_text() for p in (ROOT / "huhqueue").rglob("*.py"))
    recorded = set(re.findall(r"(?:record|notify_user)\([^)]*?kind=\"([a-z_]+)\"", src, re.S))
    assert recorded and recorded <= set(M.EVENT_KINDS), recorded - set(M.EVENT_KINDS)


def test_unknown_event_kind_is_stored_as_log(core):
    from huhqueue.services.events import record
    with core.db.session() as s:
        ev = record(core, s, "x", kind="brand_new_kind", level="shouty")
        s.flush()
        assert (ev.kind, ev.level) == ("log", "info")


# ------------------------------------------------------------------------------------------------ secrets at rest
def test_secrets_never_plaintext(core, api):
    raw = api.post("/api/tokens", json={"name": "t1", "scopes": ["read"]}).json()["token"]
    with core.db.engine.connect() as c:
        dump = "\n".join(str(r) for t in ("api_tokens", "channels", "users", "user_sessions", "webhooks", "settings")
                         for r in c.exec_driver_sql(f"SELECT * FROM {t}"))
    assert raw not in dump and hashlib.sha256(raw.encode()).hexdigest() in dump
    with core.db.session() as s:
        tk = s.scalar(select(M.ApiToken).where(M.ApiToken.name == "t1"))
        assert tk.prefix == raw[:11] and len(tk.prefix) == 11


def test_token_prefix_collision_is_redrawn(core, monkeypatch):
    import secrets as _secrets
    with core.db.session() as s:
        s.add(M.ApiToken(token_hash="old", prefix="hq_AAAAAAAA"))
    seq = iter(["AAAAAAAAzzzz", "BBBBBBBByyyy"])
    monkeypatch.setattr(_secrets, "token_urlsafe", lambda n=32: next(seq))
    row, raw = _mint(core)
    assert row.prefix == "hq_BBBBBBBB" and raw.startswith("hq_BBBBBBBB")


def _mint(core):
    from huhqueue.security import Auth
    return Auth(core).mint_token("t2")


def test_recovery_codes_are_keyed_and_legacy_codes_still_work(core):
    from huhqueue import teams
    codes, hashes = teams.new_recovery_codes(core)
    assert all(h.startswith("h1$") for h in hashes)
    assert hashlib.sha256(codes[0].encode()).hexdigest() not in hashes   # not the unkeyed hash
    legacy = "abc123-def456"
    with core.db.session() as s:
        u = M.User(email="r@example.com", role="editor", totp_enabled=True,
                   recovery_hashes=hashes + [hashlib.sha256(legacy.encode()).hexdigest()])
        s.add(u)
        s.flush()
        assert teams.verify_totp(core, s, u, codes[0].upper())
        assert not teams.verify_totp(core, s, u, codes[0])                  # one-time
        assert teams.verify_totp(core, s, u, legacy)                        # issued before the upgrade
        assert len(u.recovery_hashes) == len(hashes) - 1


def test_notify_user_for_removed_teammate_is_skipped(core):
    from huhqueue import teams
    with core.db.session() as s:
        teams.notify_user(s, "us_gone", "hello")                            # no FK error, no broadcast
        teams.notify_user(s, ["not", "a", "string"], "hello")
        assert not s.scalars(select(M.Event).where(M.Event.message == "hello")).all()


# ------------------------------------------------------------------------------------------------ API mapping
def test_constraint_errors_map_to_4xx(core, app):
    from fastapi.testclient import TestClient
    from huhqueue.api.app import integrity_status

    def err(msg):
        return IntegrityError("stmt", {}, Exception(msg))
    assert integrity_status(err("FOREIGN KEY constraint failed"))[0] == 404
    assert integrity_status(err("UNIQUE constraint failed: users.email"))[0] == 409
    st, msg, extra = integrity_status(err("CHECK constraint failed: ck_users_role"))
    assert (st, extra["field"]) == (400, "role") and "users" not in msg
    assert integrity_status(err("CHECK constraint failed: ck_post_targets_status"))[2]["field"] == "status"
    assert integrity_status(err("NOT NULL constraint failed: posts.caption"))[0] == 400

    assert IntegrityError in app.exception_handlers   # wired into create_app


def test_trashed_media_hidden_from_agent_context(core, api):
    with core.db.session() as s:
        s.add_all([M.Media(id="md_live", filename="live.png", stored_name="l", mime="image/png", kind="image"),
                   M.Media(id="md_trash", filename="trash.png", stored_name="t", mime="image/png", kind="image",
                           deleted_at=datetime.utcnow())])
    body = json.dumps(api.get("/api/context?page=library").json())
    assert "md_live" in body and "md_trash" not in body


def test_database_doc_is_current():
    import subprocess
    import sys
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "schema_doc.py"), "--check"], capture_output=True, text=True)
    assert r.returncode == 0, "docs/DATABASE.md table reference is stale: run python scripts/schema_doc.py"
