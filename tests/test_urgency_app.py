"""Urgency and the speed counter through the real pages. Needs fastapi, so it runs on the Mac (uv run pytest) or in CI."""
import pytest

pytest.importorskip("fastapi")

from tests.helpers import Client as TestClient, sign_in_citizen, sign_in_officer  # noqa: E402

from onecard import auth, core, db, embed  # noqa: E402
from onecard.app import app  # noqa: E402
from tests.test_urgency import fake_vectors  # noqa: E402

OFFICER = {"OFFICER_USERNAME": "officer", "OFFICER_PASSWORD": "a-long-test-password", "SESSION_SECRET": "x" * 40,
           "PARAM_API_KEY": "test-key-not-real"}


@pytest.fixture
def officer(tmp_path, monkeypatch):
    for k, v in {"DB_PATH": str(tmp_path / "t.sqlite3"), **OFFICER}.items():
        monkeypatch.setenv(k, v)
    monkeypatch.delenv("PARAM_DAILY_CAP", raising=False)
    monkeypatch.setattr(embed, "request_vectors", fake_vectors)
    monkeypatch.setattr(embed.time, "sleep", lambda _: None)
    with TestClient(app) as c:
        sign_in_officer(c)
        sign_in_citizen(c)
        yield c


def test_dashboard_puts_emergencies_first_and_filters_by_urgency(officer):
    for text in ["Please repaint the bench", "Please repaint the bench again", "Please repaint the old bench"]:
        core.add_complaint(text, "Domlur")
    core.add_complaint("Live wire fell on the road", "Domlur")
    page = officer.get("/console").text
    assert page.index("Live wire fell on the road") < page.index("Please repaint the bench")
    assert "Needs admin check <span class=\"count\">1</span>" in page and "Speed:" in page
    only = officer.get("/console", params={"urgency": "emergency"}).text
    assert "Live wire fell on the road" in only and "Please repaint the bench" not in only
    routine = officer.get("/console", params={"urgency": "routine"}).text
    assert "Live wire fell on the road" not in routine and "Please repaint the bench" in routine


def test_card_page_says_why(officer):
    card = core.add_complaint("गली में आग लग गई है", "Domlur")
    page = officer.get(f"/console/cards/{card}").text
    assert "emergency" in page and "danger word: आग" in page


def test_unrated_cards_say_so(officer):
    card = core.add_complaint("Please repaint the bench", "Domlur")
    with db.connect(write=True) as con:
        con.execute("UPDATE complaints SET urgency=NULL")
    assert "Not rated yet" in officer.get(f"/console/cards/{card}").text
    assert "Please repaint the bench" in officer.get("/console", params={"urgency": "unrated"}).text


def test_results_page_shows_the_measured_speed(officer):
    assert "not measured yet" in officer.get("/results").text
    core.add_complaint("No water since Monday", "Domlur")
    with db.connect(write=True) as con:
        con.execute("UPDATE complaints SET handle_ms=250")
    page = officer.get("/results").text
    assert "4.0 complaints handled per second" in page and "250.0 ms on average" in page
    assert "Often wrong:" in page  # urgency accuracy is not claimed


def test_results_page_calls_the_language_test_translation_matching(officer):
    assert "translation-matching check, not proof" in officer.get("/results").text


def test_how_decided_speaks_of_the_time_of_filing(officer):
    """The card may have a department by the time an officer reads this, so the panel must not say the report still waits."""
    core.add_department("Gardens", "Looks after trees and lawns. Cuts grass in public gardens.")
    card = core.add_complaint("No water since Monday", "Domlur")
    page = officer.get(f"/console/cards/{card}").text
    assert "so it was left for an admin to choose" in page


def test_queue_shows_10_a_page_with_a_size_choice(officer):
    for n in range(23):
        core.add_complaint("Pothole on the main road, please fix", list(core.AREAS)[n])  # one issue per ward
    page = officer.get("/console").text
    assert "Showing 1–10 of" in page and "Page 1 of" in page and "Next →" in page
    assert 'id="show"' in page
    assert "Showing 1–23 of 23" in officer.get("/console", params={"show": 25}).text
    last = officer.get("/console", params={"page": 99}).text  # past the end shows the last page
    assert "← Previous" in last and "Next →" not in last
