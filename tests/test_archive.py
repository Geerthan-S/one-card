"""Past complaints: searched on the Ask page only, and a preview never touches the live database."""
import os

import numpy as np
import pytest

from onecard import core, db


def unit(*x):
    v = np.array(x, np.float32)
    return v / np.linalg.norm(v)


ROWS = [("i_change_my_city", "Domlur", "Garbage", "bin not cleared", "Latin", unit(1, 0, 0)),
        ("i_change_my_city", "Hebbal", "Roads", "pothole on main road", "Latin", unit(0, 1, 0)),
        ("killer_roads", "", "", "flyover half built", "Latin", unit(0, .8, .2)),  # not from Bengaluru: stored, never shown
        ("i_change_my_city", "NULL", "", "street dogs", "Latin", unit(0, 0, 1))]


def check():
    core.archive_load(ROWS)
    assert core.archive_size() == 3
    assert [r["text"] for r in core.archive_search(unit(0, 1, 0), limit=2)] == ["pothole on main road", "bin not cleared"]
    assert [r["area"] for r in core.archive_search(unit(0, 1, 0), area="Domlur")] == ["Domlur"]
    assert [r["text"] for r in core.archive_search(unit(1, 0, 0), department="waiting")] == ["street dogs"]
    with db.connect() as con:
        assert con.execute("SELECT COUNT(*) FROM complaints").fetchone()[0] == 0


def test_archive_on_sqlite(tmp_path, monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("DB_PATH", str(tmp_path / "t.sqlite3"))
    db.init()
    assert core.archive_size() == 0 and core.archive_search(unit(1, 0, 0)) == []
    check()


@pytest.mark.skipif(not os.environ.get("TEST_PGVECTOR_URL"), reason="needs a throwaway Postgres with pgvector")
def test_archive_on_postgres(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", os.environ["TEST_PGVECTOR_URL"])
    db.init()
    check()


def test_a_preview_never_uses_the_live_database(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://live")
    monkeypatch.delenv("PREVIEW_DATABASE_URL", raising=False)
    monkeypatch.setenv("VERCEL_ENV", "preview")
    assert db.url() is None
    monkeypatch.setenv("PREVIEW_DATABASE_URL", "postgresql://test")
    assert db.url() == "postgresql://test"
    monkeypatch.setenv("VERCEL_ENV", "production")
    assert db.url() == "postgresql://live"
