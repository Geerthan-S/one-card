"""Urgency: danger words in many languages, the example vectors, and no extra model call per report."""
import numpy as np
import pytest

from onecard import core, db, embed, urgency

KEY = "test-key-not-real"
# One axis per topic: danger, water, small repairs. Stands in for Param 2 in tests only.
TOPICS = [("wire", "fire", "trapped", "manhole", "gas", "injured", "hurt", "collapsed", "आग", "தீ", "flood", "करंट", "মিন", "আগুন", "மின்"),
          ("water", "पानी", "தண்ணி", "sewage", "சாக்கடை", "no electricity", "garbage", "pothole", "dogs", "mosquito", "streetlights"),
          ("paint", "bench", "trim", "dustbin", "flickers", "crack", "before the monsoon", "fogging", "झूले", "குப்பைத்")]


def fake_vectors(texts, key):
    return [[float(any(w in t.lower() for w in group)) for group in TOPICS] + [0.05] for t in texts]


@pytest.fixture
def ready(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "t.sqlite3"))
    monkeypatch.setenv("PARAM_API_KEY", KEY)
    monkeypatch.delenv("PARAM_DAILY_CAP", raising=False)
    monkeypatch.setattr(embed, "request_vectors", fake_vectors)
    monkeypatch.setattr(embed.time, "sleep", lambda _: None)
    db.init()


@pytest.mark.parametrize("text, word", [
    ("Live wire hanging near the bus stop", "live wire"),
    ("गली में आग लग गई है", "आग"),
    ("রাস্তায় আগুন লেগেছে", "আগুন"),
    ("दुकान के पास बिजली का झटका लगा", "बिजली का झटका"),
    ("Bachhe ko current laga hai", "current lag*"),
    ("ரோட்டில் விபத்து நடந்தது", "விபத்து*"),
    ("ఇక్కడ గ్యాస్ లీక్ అవుతోంది", "గ్యాస్ లీక్"),
    ("ગટરમાં એક બાળક ડૂબી ગયું", "ડૂબ*"),
    ("سڑک پر حادثہ ہوا ہے", "حادثہ"),
    ("ಇಲ್ಲಿ ಬೆಂಕಿ ಹತ್ತಿದೆ", "ಬೆಂಕಿ"),
    ("ଘରେ ନିଆଁ ଲାଗିଛି", "ନିଆଁ"),
    ("കടയിൽ തീപിടിത്തം ഉണ്ടായി", "തീപിടിത്ത*"),
    ("घरात आग लागली, एक जण जखमी", "आग"),
    ("FIRE!! near the market", "fire"),
])
def test_danger_words_in_many_languages(text, word):
    assert urgency.danger_word(text) == word


@pytest.mark.parametrize("text", [
    "आगे सड़क पर गड्ढा है",  # "ahead", not "fire"
    "குப்பை தீர்வு வேண்டும்",  # "solution", not "fire"
    "Please repaint the zebra crossing",
    "Firewood shop is blocking the footpath",
])
def test_no_danger_word_where_there_is_none(text):
    assert urgency.danger_word(text) is None


def test_examples_fit_in_one_model_call():
    assert len(urgency.EXAMPLE_TEXTS) <= embed.BATCH
    assert set(urgency.EXAMPLE_LEVELS) == set(urgency.LEVELS)


def test_every_top_ten_language_has_danger_words():
    assert {"hi", "bn", "mr", "te", "ta", "gu", "ur", "kn", "or", "ml"} <= set(urgency.DANGER_WORDS)


def test_a_level_below_its_limit_moves_down():
    best = {"routine": 0.5, "urgent": 0.7, "emergency": 0.8}
    assert urgency.pick(best, 0.0, 0.0) == "emergency"
    assert urgency.pick(best, 0.6, 0.9) == "urgent"
    assert urgency.pick(best, 0.75, 0.9) == "routine"


def test_highest_ignores_unrated():
    assert urgency.highest(["routine", None, "urgent"]) == "urgent"
    assert urgency.highest([None]) is None


def test_reports_are_rated_and_cost_no_extra_call(ready):
    core.add_complaint("No water since Monday", "Domlur")  # the 30 examples ride along in this report's one call
    core.add_complaint("Live wire fell near the school", "Domlur")
    core.add_complaint("Please repaint the bench in the park", "Domlur")
    with db.connect() as con:
        calls = [tuple(c) for c in con.execute("SELECT purpose, texts FROM model_calls ORDER BY id")]
        rated = dict(con.execute("SELECT text, urgency FROM complaints").fetchall())
    assert calls == [("complaint + urgency examples", len(urgency.EXAMPLE_TEXTS) + 1), ("complaint", 1), ("complaint", 1)]
    assert rated == {"No water since Monday": "urgent", "Live wire fell near the school": "emergency",
                     "Please repaint the bench in the park": "routine"}


def test_card_takes_its_most_pressing_report_and_emergencies_come_first(ready):
    small = core.add_complaint("Please repaint the bench", "Domlur")
    core.add_complaint("Please repaint the bench near gate 2", "Domlur")
    danger = core.add_complaint("Gas smell, gas leak near the bakery", "Domlur")
    order = [c["id"] for c in core.most_pressing_first(core.cards())]
    assert order[0] == danger and small in order
    assert {c["id"]: c["urgency"] for c in core.cards()}[danger] == "emergency"


def test_older_reports_are_rated_from_saved_vectors(ready):
    core.add_complaint("Live wire on the road", "Domlur")
    with db.connect(write=True) as con:
        con.execute("UPDATE complaints SET urgency=NULL, urgency_why=NULL")
    with db.connect() as con:
        before = con.execute("SELECT COUNT(*) FROM model_calls").fetchone()[0]
    assert core.rate_unrated() == 1
    with db.connect() as con:
        assert con.execute("SELECT COUNT(*) FROM model_calls").fetchone()[0] == before  # examples were cached
        assert con.execute("SELECT urgency FROM complaints").fetchone()[0] == "emergency"


def test_old_database_gets_the_new_columns(tmp_path, monkeypatch):
    import sqlite3
    old = tmp_path / "old.sqlite3"
    con = sqlite3.connect(old)
    con.executescript("""CREATE TABLE cards(id INTEGER PRIMARY KEY, area TEXT NOT NULL, department_id INTEGER, closed TEXT);
        CREATE TABLE complaints(id INTEGER PRIMARY KEY, card_id INTEGER NOT NULL, text TEXT NOT NULL, script TEXT NOT NULL,
        vector BLOB NOT NULL, created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);""")
    con.close()
    monkeypatch.setenv("DB_PATH", str(old))
    db.init()
    with db.connect() as con:
        have = {r[1] for r in con.execute("PRAGMA table_info(complaints)")}
    assert {"urgency", "urgency_why", "handle_ms", "fresh"} <= have


def test_speed_counter_uses_measured_times_only(ready):
    assert core.speed() == {"reports": None, "cached": None, "batches": None}
    core.add_complaint("No water since Monday", "Domlur")
    core.add_complaint("No water since Monday", "Adyar")  # same text: from the cache
    found = core.speed()
    assert found["reports"]["reports"] == 1 and found["cached"]["reports"] == 1
    assert found["batches"] is None or found["batches"]["calls"] == 1
    with db.connect() as con:
        ms = [r[0] for r in con.execute("SELECT handle_ms FROM complaints ORDER BY id")]
    assert all(m is not None and m >= 0 for m in ms)
    assert found["reports"]["average_ms"] == round(ms[0], 1)
    if ms[0]:
        assert found["reports"]["per_second"] == round(1000 / ms[0], 2)
    with db.connect(write=True) as con:
        con.execute("UPDATE model_calls SET ms=500 WHERE texts > 1")  # the first call; the stand-in model answers in ~0 ms
    texts = len(urgency.EXAMPLE_TEXTS) + 1
    assert core.speed()["batches"] == {"calls": 1, "texts": texts, "per_second": round(texts * 2, 1)}


def test_a_database_from_the_first_version_still_takes_reports(ready):
    with db.connect(write=True) as con:  # the first version's table: created had no default
        con.execute("DROP TABLE tracking")
        con.execute("DROP TABLE complaints")
        con.execute("CREATE TABLE complaints(id INTEGER PRIMARY KEY, card_id INTEGER NOT NULL, text TEXT NOT NULL, "
                    "script TEXT NOT NULL, vector BLOB NOT NULL, created TEXT NOT NULL)")
    db._ready.clear()
    db.init()
    core.add_complaint("No water since Monday", "Domlur")
    with db.connect() as con:
        assert con.execute("SELECT created FROM complaints").fetchone()[0]
