"""Command centre: the officer page's numbers and the "How this was decided" panel. Neither may make a model call."""

import pytest
from fastapi.testclient import TestClient
from onecard import auth, core, db, embed
from onecard.app import app

KEY = "test-key-not-real"
OFFICER = {
    "OFFICER_USERNAME": "officer",
    "OFFICER_PASSWORD": "test-password-long",
    "SESSION_SECRET": "s" * 40,
}
WORDS = [
    ("water", "pipe", "தண்ணி", "पानी"),
    ("wire", "shock", "மின்"),
    ("garbage", "कचरा"),
]


def fake_vectors(texts, key):
    """Stands in for Param 2 in tests only: one axis per topic."""
    return [
        [float(any(w in t.lower() for w in group)) for group in WORDS] + [0.05]
        for t in texts
    ]


def no_model(*_):
    raise AssertionError("this page must not call the model")


@pytest.fixture
def client(tmp_path, monkeypatch):
    for k, v in {
        "DB_PATH": str(tmp_path / "t.sqlite3"),
        "PARAM_API_KEY": KEY,
        **OFFICER,
    }.items():
        monkeypatch.setenv(k, v)
    monkeypatch.delenv("PARAM_DAILY_CAP", raising=False)
    monkeypatch.setattr(embed, "request_vectors", fake_vectors)
    monkeypatch.setattr(embed.time, "sleep", lambda _: None)
    auth._failures.clear()
    with TestClient(app) as c:
        assert (
            c.post(
                "/login",
                data={"username": "officer", "password": OFFICER["OFFICER_PASSWORD"]},
            ).status_code
            == 200
        )
        yield c


def decisions():
    with db.connect() as con:
        return [
            core.decision_of(r[0])
            for r in con.execute("SELECT decision FROM complaints ORDER BY id")
        ]


def test_filing_saves_why_a_report_went_where_it_went(client):
    core.add_department("Water", "Handles water supply and pipe leaks.")
    core.add_department("Power", "Handles every loose wire and shock risk.")
    first = core.add_complaint("No water since Monday", "Guindy")
    assert core.add_complaint("पानी नहीं आ रहा", "Guindy") == first
    new, joined = decisions()
    assert [name for name, _ in new["departments"]] == [
        "Water",
        "Power",
    ]  # closest first
    assert new["departments"][0][1] > new["department_limit"] > new["departments"][1][1]
    assert (
        new["card_score"] is None and new["joined"] is False
    )  # no open card in Guindy yet
    assert joined["joined"] is True and joined["card_score"] >= joined["card_limit"]


def test_a_report_that_fits_no_department_still_saves_its_scores(client):
    core.add_department("Power", "Handles every loose wire and shock risk.")
    core.add_complaint("garbage not collected", "Guindy")
    (d,) = decisions()
    assert (
        d["departments"][0][0] == "Power"
        and d["departments"][0][1] < d["department_limit"]
    )
    assert core.cards()[0]["department"] is None


def test_no_departments_yet_is_not_an_error(client):
    core.add_complaint("No water since Monday", "Guindy")
    assert decisions()[0]["departments"] == []


def test_saving_the_decision_adds_no_model_call(client):
    core.add_department("Water", "Handles water supply and pipe leaks.")
    core.add_complaint("No water since Monday", "Guindy")
    with db.connect() as con:
        before = con.execute("SELECT COUNT(*) FROM model_calls").fetchone()[0]
    core.add_complaint("pipe burst near the school", "Adyar")
    with db.connect() as con:
        assert (
            con.execute("SELECT COUNT(*) FROM model_calls").fetchone()[0] == before + 1
        )  # the report's own call only


def test_dashboard_numbers_come_from_the_database(client):
    core.add_department("Water", "Handles water supply and pipe leaks.")
    water = core.add_complaint("No water since Monday", "Guindy")
    core.add_complaint("पानी नहीं आ रहा", "Guindy")
    core.add_complaint("தண்ணி வரல", "Guindy")
    core.add_complaint("garbage not collected", "Adyar")
    wire = core.add_complaint("Live wire hanging, shock risk", "Adyar")
    core.set_fixed(wire, True)
    s = core.dashboard_stats()
    assert (s["open_cards"], s["open_reports"], s["folded"]) == (2, 4, 2)
    assert (s["routed"], s["waiting"]) == (1, 1)
    assert s["reports_today"] == 5 and s["fixed_today"] == 1
    assert set(s["scripts_today"]) == {"Latin", "Devanagari", "Tamil"}
    assert s["calls_today"] >= 5
    assert water in {c["id"] for c in core.cards("closed IS NULL")}


def test_empty_dashboard(client):
    s = core.dashboard_stats()
    assert (s["open_cards"], s["folded"], s["emergencies"], s["calls_today"]) == (
        0,
        0,
        0,
        0,
    )
    r = client.get("/")
    assert r.status_code == 200 and "No open cards" in r.text


def test_officer_page_shows_the_numbers_without_a_model_call(client, monkeypatch):
    core.add_complaint("No water since Monday", "Guindy")
    core.add_complaint("पानी नहीं आ रहा", "Guindy")
    monkeypatch.setattr(embed, "request_vectors", no_model)
    r = client.get("/")
    assert r.status_code == 200
    assert "messages became 1 card" in r.text and 'class="num">2<' in r.text
    assert 'aria-label="Today at a glance"' in r.text


def test_card_page_explains_the_decision_without_a_model_call(client, monkeypatch):
    core.add_department("Water", "Handles water supply and pipe leaks.")
    card = core.add_complaint("No water since Monday", "Guindy")
    core.add_complaint("पानी नहीं आ रहा", "Guindy")
    monkeypatch.setattr(embed, "request_vectors", no_model)
    r = client.get(f"/cards/{card}")
    assert r.status_code == 200
    assert "How this was decided" in r.text
    assert "Joined this card" in r.text and "Started this card" in r.text
    assert "Water" in r.text


def test_old_reports_say_scores_were_not_recorded(client):
    card = core.add_complaint("No water since Monday", "Guindy")
    with db.connect(write=True) as con:
        con.execute("UPDATE complaints SET decision=NULL")
    r = client.get(f"/cards/{card}")
    assert r.status_code == 200 and "Scores not recorded for this report" in r.text


def test_sent_page_says_where_the_report_went(client):
    core.add_department("Water", "Handles water supply and pipe leaks.")
    r = client.post(
        "/report",
        data={"text": "No water since Monday", "area": "Jayanagar"},
        follow_redirects=True,
    )
    assert r.status_code == 200 and "Water" in r.text


def test_repeated_text_says_no_new_call(client):
    card = core.add_complaint("No water since Monday", "Guindy")
    core.add_complaint("No water since Monday", "Guindy")
    page = client.get(f"/cards/{card}").text
    assert "One Param 2 call" in page and "No new Param 2 call" in page
