"""Settings that only matter on Vercel, where the disk is read-only apart from /tmp."""
import sqlite3

from onecard import db


def test_database_moves_to_tmp_on_vercel(monkeypatch):
    monkeypatch.delenv("DB_PATH", raising=False)
    monkeypatch.setenv("VERCEL", "1")
    assert db.path() == "/tmp/onecard.sqlite3" and db.temporary()
    monkeypatch.delenv("VERCEL")
    assert db.path() == "onecard.sqlite3" and not db.temporary()


def test_set_path_wins(monkeypatch):
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv("DB_PATH", "/data/kept.sqlite3")  # never opened here
    assert db.path() == "/data/kept.sqlite3" and not db.temporary()


def test_first_connection_makes_the_tables(monkeypatch, tmp_path):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "new.sqlite3"))
    monkeypatch.delenv("DB_SEED", raising=False)
    with db.connect() as con:  # no init() first, as on a fresh Vercel instance
        assert con.execute("SELECT COUNT(*) FROM complaints").fetchone()[0] == 0


def test_seed_is_copied_once(monkeypatch, tmp_path):
    seed = tmp_path / "seed.sqlite3"
    con = sqlite3.connect(seed)
    con.executescript(db.SCHEMA.format(**db.SQLITE) + "INSERT INTO departments(name, text) VALUES('Roads', 'Fixes potholes.');")
    con.commit()
    con.close()
    monkeypatch.setenv("DB_SEED", str(seed))
    monkeypatch.setenv("DB_PATH", str(tmp_path / "work.sqlite3"))
    with db.connect(write=True) as c:
        assert c.execute("SELECT name FROM departments").fetchone()[0] == "Roads"
        c.execute("INSERT INTO departments(name, text) VALUES('Drains', 'Clears drains.')")
    db._ready.clear()  # a later first connection must not copy over the working file
    with db.connect() as c:
        assert c.execute("SELECT COUNT(*) FROM departments").fetchone()[0] == 2
