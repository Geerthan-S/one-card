import os
import sqlite3
from contextlib import contextmanager

SCHEMA = """
CREATE TABLE IF NOT EXISTS departments(id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL, text TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS cards(id INTEGER PRIMARY KEY, area TEXT NOT NULL,
  department_id INTEGER REFERENCES departments(id), closed TEXT);
CREATE TABLE IF NOT EXISTS complaints(id INTEGER PRIMARY KEY, card_id INTEGER NOT NULL REFERENCES cards(id),
  text TEXT NOT NULL, script TEXT NOT NULL, vector BLOB NOT NULL, created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE INDEX IF NOT EXISTS complaints_card ON complaints(card_id);
CREATE TABLE IF NOT EXISTS vector_cache(key TEXT PRIMARY KEY, vector BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS model_calls(id INTEGER PRIMARY KEY, created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  purpose TEXT NOT NULL, texts INTEGER NOT NULL, ms INTEGER NOT NULL, result TEXT NOT NULL);
"""


@contextmanager
def connect(write=False):
    """One connection per use. write=True takes the write lock first, so read-then-write steps cannot interleave."""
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
    with connect() as con:
        con.executescript(SCHEMA)
