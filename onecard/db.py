import os
import shutil
import sqlite3
from contextlib import contextmanager

SCHEMA = """
CREATE TABLE IF NOT EXISTS departments(id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL, text TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS cards(id INTEGER PRIMARY KEY, area TEXT NOT NULL,
  department_id INTEGER REFERENCES departments(id), closed TEXT);
CREATE TABLE IF NOT EXISTS complaints(id INTEGER PRIMARY KEY, card_id INTEGER NOT NULL REFERENCES cards(id),
  text TEXT NOT NULL, script TEXT NOT NULL, vector BLOB NOT NULL, created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  urgency TEXT, urgency_why TEXT, handle_ms INTEGER, fresh INTEGER, decision TEXT);
CREATE INDEX IF NOT EXISTS complaints_card ON complaints(card_id);
CREATE TABLE IF NOT EXISTS tracking(number TEXT PRIMARY KEY,
  complaint_id INTEGER UNIQUE NOT NULL REFERENCES complaints(id) ON DELETE CASCADE);
CREATE TABLE IF NOT EXISTS corrections(id INTEGER PRIMARY KEY, complaint_id INTEGER NOT NULL REFERENCES complaints(id) ON DELETE CASCADE,
  created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, field TEXT NOT NULL, old TEXT, new TEXT);
CREATE INDEX IF NOT EXISTS corrections_complaint ON corrections(complaint_id);
CREATE TABLE IF NOT EXISTS flags(id INTEGER PRIMARY KEY, complaint_id INTEGER NOT NULL REFERENCES complaints(id) ON DELETE CASCADE,
  created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, reason TEXT NOT NULL, note TEXT NOT NULL DEFAULT '', handled TEXT);
CREATE INDEX IF NOT EXISTS flags_complaint ON flags(complaint_id);
CREATE TABLE IF NOT EXISTS vector_cache(key TEXT PRIMARY KEY, vector BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS model_calls(id INTEGER PRIMARY KEY, created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  purpose TEXT NOT NULL, texts INTEGER NOT NULL, ms INTEGER NOT NULL, result TEXT NOT NULL);
"""

# Columns added after the first databases were made (urgency and the speed counter). Older databases get them here.
ADDED = {"complaints": [("urgency", "TEXT"), ("urgency_why", "TEXT"), ("handle_ms", "INTEGER"), ("fresh", "INTEGER"), ("decision", "TEXT")]}


def _add_columns(con):
    for table, columns in ADDED.items():
        have = {r[1] for r in con.execute(f"PRAGMA table_info({table})")}
        for name, kind in columns:
            if name not in have:
                con.execute(f"ALTER TABLE {table} ADD COLUMN {name} {kind}")


def path():
    """Where the database lives. On Vercel only /tmp can be written, so the default moves there."""
    return os.environ.get("DB_PATH") or ("/tmp/onecard.sqlite3" if os.environ.get("VERCEL") else "onecard.sqlite3")


def temporary():
    """True when reports are lost on a restart: on Vercel with the database in /tmp."""
    return bool(os.environ.get("VERCEL")) and path().startswith("/tmp/")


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
        con.executescript(SCHEMA)
        _add_columns(con)
        con.commit()
    finally:
        con.close()
    _ready.add(where)


@contextmanager
def connect(write=False):
    """One connection per use. write=True takes the write lock first, so read-then-write steps cannot interleave."""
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
    _ready.discard(path())  # tests reuse a path after deleting the file
    with connect() as con:
        con.executescript(SCHEMA)
        _add_columns(con)
