"""SQLite on your own machine, Postgres when DATABASE_URL is set (hosting has no lasting files)."""
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone

import psycopg

SCHEMA = """
CREATE TABLE IF NOT EXISTS departments(id {key}, name TEXT UNIQUE NOT NULL, text TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS cards(id {key}, area TEXT NOT NULL,
  department_id INTEGER REFERENCES departments(id), closed TEXT);
CREATE TABLE IF NOT EXISTS complaints(id {key}, card_id INTEGER NOT NULL REFERENCES cards(id),
  text TEXT NOT NULL, script TEXT NOT NULL, vector {blob} NOT NULL, created TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS complaints_card ON complaints(card_id);
CREATE TABLE IF NOT EXISTS vector_cache(key TEXT PRIMARY KEY, vector {blob} NOT NULL);
CREATE TABLE IF NOT EXISTS model_calls(id {key}, created TEXT NOT NULL,
  purpose TEXT NOT NULL, texts INTEGER NOT NULL, ms INTEGER NOT NULL, result TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS attempts(sender TEXT NOT NULL, created TEXT NOT NULL);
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


def rows_with_names(cursor):
    names = [c.name for c in cursor.description or []]
    return lambda values: Row(values, names)


@contextmanager
def connect(write=False):
    """One connection per use. write=True lets one writer in at a time, so read-then-write steps cannot interleave."""
    url = os.environ.get("DATABASE_URL")
    if url:
        with psycopg.connect(url, row_factory=rows_with_names, prepare_threshold=None, connect_timeout=10) as con:
            if write:
                con.execute("SELECT pg_advisory_xact_lock(1)")
            yield Postgres(con)  # leaving the block commits, or rolls back after an error
        return
    con = sqlite3.connect(os.environ.get("DB_PATH", "onecard.sqlite3"), timeout=10, isolation_level=None)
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
    if os.environ.get("DATABASE_URL"):
        with connect() as con:
            con.execute(SCHEMA.format(key="SERIAL PRIMARY KEY", blob="BYTEA"))
    else:
        with connect() as con:
            con.executescript(SCHEMA.format(key="INTEGER PRIMARY KEY", blob="BLOB"))
