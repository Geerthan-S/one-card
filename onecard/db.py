"""SQLite on your own machine, Postgres when DATABASE_URL is set (hosting has no lasting files)."""
import os
import re
import shutil
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone

import psycopg

SCHEMA = """
CREATE TABLE IF NOT EXISTS departments(id {key}, name TEXT UNIQUE NOT NULL, text TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS cards(id {key}, area TEXT NOT NULL,
  department_id INTEGER REFERENCES departments(id), closed TEXT);
CREATE TABLE IF NOT EXISTS complaints(id {key}, card_id INTEGER NOT NULL REFERENCES cards(id),
  text TEXT NOT NULL, script TEXT NOT NULL, vector {blob} NOT NULL, created TEXT NOT NULL DEFAULT {now},
  urgency TEXT, urgency_why TEXT, handle_ms INTEGER, fresh INTEGER, decision TEXT);
CREATE INDEX IF NOT EXISTS complaints_card ON complaints(card_id);
CREATE TABLE IF NOT EXISTS tracking(number TEXT PRIMARY KEY,
  complaint_id INTEGER UNIQUE NOT NULL REFERENCES complaints(id) ON DELETE CASCADE);
CREATE TABLE IF NOT EXISTS corrections(id {key}, complaint_id INTEGER NOT NULL REFERENCES complaints(id) ON DELETE CASCADE,
  created TEXT NOT NULL DEFAULT {now}, field TEXT NOT NULL, old TEXT, new TEXT);
CREATE INDEX IF NOT EXISTS corrections_complaint ON corrections(complaint_id);
CREATE TABLE IF NOT EXISTS flags(id {key}, complaint_id INTEGER NOT NULL REFERENCES complaints(id) ON DELETE CASCADE,
  created TEXT NOT NULL DEFAULT {now}, reason TEXT NOT NULL, note TEXT NOT NULL DEFAULT '', handled TEXT);
CREATE INDEX IF NOT EXISTS flags_complaint ON flags(complaint_id);
CREATE TABLE IF NOT EXISTS case_events(id {key}, card_id INTEGER NOT NULL,
  complaint_id INTEGER REFERENCES complaints(id) ON DELETE CASCADE, created TEXT NOT NULL,
  officer TEXT NOT NULL, kind TEXT NOT NULL, text TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS case_events_card ON case_events(card_id);
CREATE INDEX IF NOT EXISTS case_events_complaint ON case_events(complaint_id);
CREATE TABLE IF NOT EXISTS vector_cache(key TEXT PRIMARY KEY, vector {blob} NOT NULL);
CREATE TABLE IF NOT EXISTS model_calls(id {key}, created TEXT NOT NULL DEFAULT {now},
  purpose TEXT NOT NULL, texts INTEGER NOT NULL, ms INTEGER NOT NULL, result TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS attempts(sender TEXT NOT NULL, created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS citizens(id {key}, phone_e164 TEXT NOT NULL, name TEXT,
  created_at TEXT NOT NULL DEFAULT {now}, last_login_at TEXT);
CREATE TABLE IF NOT EXISTS card_supporters(card_id INTEGER NOT NULL REFERENCES cards(id) ON DELETE CASCADE,
  citizen_id INTEGER NOT NULL REFERENCES citizens(id) ON DELETE CASCADE, added_at TEXT NOT NULL DEFAULT {now},
  PRIMARY KEY(card_id, citizen_id));
CREATE INDEX IF NOT EXISTS card_supporters_citizen ON card_supporters(citizen_id);
CREATE TABLE IF NOT EXISTS officers(id {key}, username TEXT UNIQUE NOT NULL, created_at TEXT NOT NULL DEFAULT {now});
CREATE TABLE IF NOT EXISTS sessions(token_hash TEXT PRIMARY KEY, kind TEXT NOT NULL, subject TEXT NOT NULL,
  created TEXT NOT NULL, expires TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS security_events(id {key}, created TEXT NOT NULL DEFAULT {now}, kind TEXT NOT NULL,
  officer TEXT, text TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS photos(complaint_id INTEGER PRIMARY KEY REFERENCES complaints(id) ON DELETE CASCADE,
  mime TEXT NOT NULL, data {blob} NOT NULL);
CREATE TABLE IF NOT EXISTS india_reports(id {key}, ref TEXT UNIQUE NOT NULL, source TEXT NOT NULL,
  is_generated INTEGER NOT NULL DEFAULT 0, label TEXT NOT NULL, licence TEXT NOT NULL, url TEXT NOT NULL, text TEXT NOT NULL,
  language TEXT NOT NULL, script TEXT NOT NULL, category TEXT NOT NULL, state TEXT, district TEXT, place TEXT,
  lat {float}, lng {float}, grp INTEGER, vector {blob});
CREATE INDEX IF NOT EXISTS india_reports_place ON india_reports(place);
CREATE INDEX IF NOT EXISTS india_reports_state ON india_reports(state);
CREATE TABLE IF NOT EXISTS group_actions(id {key}, created TEXT NOT NULL DEFAULT {now}, officer TEXT NOT NULL,
  kind TEXT NOT NULL, department_id INTEGER, cards TEXT NOT NULL, undone TEXT);
CREATE TABLE IF NOT EXISTS demo_posts(id {key}, created TEXT NOT NULL DEFAULT {now}, handle TEXT NOT NULL,
  text TEXT NOT NULL, norm TEXT NOT NULL, verdict TEXT NOT NULL, checks TEXT NOT NULL, reply TEXT,
  complaint_id INTEGER REFERENCES complaints(id) ON DELETE SET NULL, card_id INTEGER, number TEXT);
CREATE INDEX IF NOT EXISTS demo_posts_handle ON demo_posts(handle, created);
"""
# Times are stored as UTC text "YYYY-MM-DD HH:MM:SS" in both databases, so text comparisons and ago() agree.
SQLITE = {"key": "INTEGER PRIMARY KEY", "blob": "BLOB", "now": "CURRENT_TIMESTAMP", "float": "REAL",
          "bool": "INTEGER NOT NULL DEFAULT 0"}
POSTGRES = {"key": "SERIAL PRIMARY KEY", "blob": "BYTEA", "now": "(to_char(now() AT TIME ZONE 'utc', 'YYYY-MM-DD HH24:MI:SS'))",
            "float": "DOUBLE PRECISION", "bool": "BOOLEAN NOT NULL DEFAULT FALSE"}
# SQLite's date(time, '+330 minutes') for Postgres, so the same queries give the India day in both databases.
POSTGRES_DATE = """
CREATE OR REPLACE FUNCTION date(t text, shift text) RETURNS text LANGUAGE sql STABLE STRICT AS $$
  SELECT to_char((CASE WHEN t = 'now' THEN now() AT TIME ZONE 'utc' ELSE t::timestamp END) + shift::interval, 'YYYY-MM-DD')
$$;
"""

IntegrityError = (sqlite3.IntegrityError, psycopg.IntegrityError)


def ago(**time):
    """A UTC time as stored, e.g. ago(days=1). Times are text, so both databases compare them the same way."""
    return (datetime.now(timezone.utc) - timedelta(**time)).strftime("%Y-%m-%d %H:%M:%S")


def now():
    return ago()


class Row(tuple):
    """A result row readable by position or by column name, like sqlite3.Row."""
    def __new__(cls, values, names):
        row = super().__new__(cls, values)
        row.names = names
        return row

    def __getitem__(self, key):
        return super().__getitem__(self.names.index(key) if isinstance(key, str) else key)

    def keys(self):
        return self.names


class Postgres:
    """Takes the same SQL as sqlite3: ? marks values."""
    def __init__(self, con):
        self.con = con

    def execute(self, sql, args=()):
        return self.con.execute(sql.replace("?", "%s"), args)

    def executemany(self, sql, rows):
        with self.con.cursor() as cur:
            cur.executemany(sql.replace("?", "%s"), rows)

    def executescript(self, sql):
        self.con.execute(sql)


def rows_with_names(cursor):
    names = [c.name for c in cursor.description or []]
    return lambda values: Row(values, names)

# Columns added after the first databases were made. Older databases get them here, on every start (idempotent).
# Reports already in a database came from the city portal, so source defaults to city_portal; the citizen app
# writes citizen_app itself.
ADDED = {"complaints": [("urgency", "TEXT"), ("urgency_why", "TEXT"), ("handle_ms", "INTEGER"), ("fresh", "INTEGER"),
                        ("decision", "TEXT"), ("source", "TEXT NOT NULL DEFAULT 'city_portal'"), ("source_ref", "TEXT"),
                        ("imported_from_archive", "{bool}"), ("citizen_id", "INTEGER REFERENCES citizens(id)"),
                        ("lat", "{float}"), ("lng", "{float}"), ("accuracy_m", "{float}"), ("location_captured_at", "TEXT")],
         "cards": [("status", "TEXT NOT NULL DEFAULT 'New'"), ("assigned_to", "TEXT"), ("due_at", "TEXT"), ("escalated_at", "TEXT"),
                   ("sorted_by", "TEXT")],  # 'admin' when a person chose the department: those cards teach the next ones
         "india_reports": [("department", "TEXT")],
         "citizens": [("lat", "{float}"), ("lng", "{float}"), ("accuracy_m", "{float}"), ("location_captured_at", "TEXT")],
         "officers": [("role", "TEXT NOT NULL DEFAULT 'officer'"), ("department", "TEXT"), ("phone_e164", "TEXT")]}
AFTER = """
CREATE INDEX IF NOT EXISTS complaints_citizen ON complaints(citizen_id);
CREATE UNIQUE INDEX IF NOT EXISTS complaints_source_ref ON complaints(source, source_ref) WHERE source_ref IS NOT NULL;
UPDATE cards SET status='Resolved' WHERE closed IS NOT NULL AND status='New';
"""


def _add_columns(con, postgres=False):
    kinds = POSTGRES if postgres else SQLITE
    for table, columns in ADDED.items():
        have = set() if postgres else {r[1] for r in con.execute(f"PRAGMA table_info({table})")}
        for name, kind in columns:
            kind = kind.format(**kinds)
            if postgres:
                con.execute(f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS {name} {kind}")
            elif name not in have:
                con.execute(f"ALTER TABLE {table} ADD COLUMN {name} {kind}")
    _allow_repeated_phones(con, postgres)
    for statement in filter(str.strip, AFTER.split(";")):
        con.execute(statement)


def _allow_repeated_phones(con, postgres):
    """Older databases let a phone number in once. Numbers are not checked now, so each sign-in is its own citizen."""
    if postgres:
        con.execute("ALTER TABLE citizens DROP CONSTRAINT IF EXISTS citizens_phone_e164_key")
        return
    sql = con.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='citizens'").fetchone()[0]
    if "UNIQUE" in sql:  # SQLite cannot drop the rule, so the table is copied without it
        con.execute(sql.replace(" UNIQUE", "").replace("citizens", "citizens_new", 1))
        con.execute("INSERT INTO citizens_new SELECT * FROM citizens")
        con.execute("DROP TABLE citizens")
        con.execute("ALTER TABLE citizens_new RENAME TO citizens")


def url():
    """The Postgres address, or None. A Vercel preview only ever uses PREVIEW_DATABASE_URL, never the live database."""
    return os.environ.get("PREVIEW_DATABASE_URL" if os.environ.get("VERCEL_ENV") == "preview" else "DATABASE_URL") or None


def postgres():
    return bool(url())


def path():
    """Where the database lives. On Vercel only /tmp can be written, so the default moves there."""
    return os.environ.get("DB_PATH") or ("/tmp/onecard.sqlite3" if os.environ.get("VERCEL") else "onecard.sqlite3")


def temporary():
    """True when reports are lost on a restart: on Vercel with the SQLite file in /tmp and no DATABASE_URL."""
    return not postgres() and bool(os.environ.get("VERCEL")) and path().startswith("/tmp/")


_ready = set()  # databases whose tables exist in this process


def _prepare(where):
    """Creates the tables once per process, starting from DB_SEED if it is set and the database is new.

    On Vercel a new server instance starts with an empty /tmp, and lifespan startup is not
    guaranteed to have run first, so every first connection checks.
    """
    seed = os.environ.get("DB_SEED")
    if seed and not os.path.exists(where):
        shutil.copyfile(seed, where)
    con = sqlite3.connect(where, timeout=10)
    try:
        con.executescript(SCHEMA.format(**SQLITE))
        _add_columns(con)
        con.commit()
    finally:
        con.close()
    _ready.add(where)


def _prepare_postgres(url):
    """Creates the tables and the date() helper once per process. Safe to run on every cold start."""
    with psycopg.connect(url, prepare_threshold=None, connect_timeout=10) as con:
        con.execute("SELECT pg_advisory_xact_lock(2)")  # two cold starts at once must not race on CREATE
        if not _up_to_date(con):  # changing tables locks them and can deadlock with a visitor's request
            con.execute(SCHEMA.format(**POSTGRES))
            con.execute(POSTGRES_DATE)
            _add_columns(con, postgres=True)
    _ready.add(url)


def _up_to_date(con):
    """True when this Postgres database already has every table, index and column, so a cold start changes nothing."""
    names = re.findall(r"(?:TABLE|INDEX) IF NOT EXISTS (\w+)", SCHEMA + AFTER)
    have = {tuple(r) for r in con.execute("SELECT table_name, column_name FROM information_schema.columns WHERE table_schema=current_schema()").fetchall()}
    return (con.execute("SELECT bool_and(to_regclass(n) IS NOT NULL) FROM unnest(%s::text[]) AS n", (names,)).fetchone()[0]
            and all((table, name) in have for table, columns in ADDED.items() for name, _ in columns)
            and con.execute("SELECT to_regprocedure('date(text,text)') IS NOT NULL").fetchone()[0]
            and not con.execute("SELECT 1 FROM pg_constraint WHERE conname='citizens_phone_e164_key'").fetchone())


@contextmanager
def connect(write=False):
    """One connection per use. write=True lets one writer in at a time, so read-then-write steps cannot interleave.

    Postgres when DATABASE_URL is set (hosting keeps no files); otherwise a SQLite file (DB_PATH).
    """
    address = url()
    if address:
        if address not in _ready:
            _prepare_postgres(address)
        with psycopg.connect(address, row_factory=rows_with_names, prepare_threshold=None, connect_timeout=10) as con:
            if write:
                con.execute("SELECT pg_advisory_xact_lock(1)")
            yield Postgres(con)  # leaving the block commits, or rolls back after an error
        return
    where = path()
    if where not in _ready:
        _prepare(where)
    con = sqlite3.connect(where, timeout=10, isolation_level=None)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    try:
        if write:
            con.execute("BEGIN IMMEDIATE")
        yield con
        if write:
            con.execute("COMMIT")
    finally:
        con.close()  # an unfinished transaction rolls back here


def init():
    """Makes sure the tables exist. Tests call it again after deleting the file or dropping the tables."""
    _ready.discard(url() or path())
    with connect():
        pass
