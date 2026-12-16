"""Track my complaint: the database and page side. Needs only numpy, jinja2 and pytest, so it runs without fastapi.

The page routes are tested in test_tracking_app.py, which needs fastapi (run it on the Mac).
"""
import sys
import types
from pathlib import Path
from types import SimpleNamespace

import jinja2
import numpy as np
import pytest

try:
    import httpx  # noqa: F401
except ImportError:  # httpx is only used for real Param 2 calls, which these tests never make
    stub = types.ModuleType("httpx")
    stub.HTTPError = type("HTTPError", (Exception,), {})
    stub.HTTPStatusError = type("HTTPStatusError", (stub.HTTPError,), {})
    sys.modules["httpx"] = stub

from onecard import core, db  # noqa: E402

TOPICS = [("water", "पानी", "தண்ணி"), ("wire",), ("garbage",)]


def fake_embed(texts, purpose):
    """Stands in for Param 2 in tests only: one direction per topic."""
    v = np.array([[float(any(w in t.lower() for w in g)) for g in TOPICS] + [0.05] for t in texts], np.float32)
    return v / np.linalg.norm(v, axis=1, keepdims=True)


@pytest.fixture
def city(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "t.sqlite3"))
    monkeypatch.setattr(core, "embed", fake_embed)
    db.init()


def test_each_report_gets_its_own_random_readable_number(city):
    first = core.file_complaint("no water since Monday", "Domlur")
    second = core.file_complaint("पानी नहीं आ रहा", "Domlur")
    assert first[0] == second[0]  # same card
    assert first[1] != second[1]  # but each citizen has their own number
    for _, number in (first, second):
        assert core.clean_number(number) == number and number.startswith("OC-") and len(number) == 12
        assert not set(number[3:].replace("-", "")) & set("01ILO")


def test_number_is_found_however_it_is_typed(city):
    _, number = core.file_complaint("no water", "Domlur")
    raw = number[3:].replace("-", "")
    for typed in (number, number.lower(), raw, f" oc {raw[:4]} {raw[4:]} ", f"OC{raw}"):
        assert core.track(typed)["number"] == number


@pytest.mark.parametrize("typed", ["", "OC-AAAA-AAAA", "hello", "1", "OC-ABCD-234", "' OR 1=1 --"])
def test_unknown_or_malformed_number_is_not_found(city, typed):
    core.file_complaint("no water", "Domlur")
    assert core.track(typed) is None


def test_status_moves_from_received_to_grouped_department_and_fixed(city):
    card, number = core.file_complaint("no water since Monday", "Domlur")
    status = core.track(number)
    assert status["received"] and status["others"] == 0 and status["department"] is None and status["fixed"] is None

    core.file_complaint("தண்ணி வரல", "Domlur")
    core.file_complaint("पानी नहीं", "Domlur")
    assert core.track(number)["others"] == 2

    with db.connect(write=True) as con:
        dept = con.execute("INSERT INTO departments(name, text) VALUES('Water supply', 'Handles water.')").lastrowid
    core.set_department(card, dept)
    assert core.track(number)["department"] == "Water supply"

    core.set_fixed(card, True)
    assert core.track(number)["fixed"]
    core.set_fixed(card, False)  # an officer who undoes it is shown too
    assert core.track(number)["fixed"] is None


def test_status_shows_no_other_citizens_words(city):
    _, number = core.file_complaint("no water at 4th cross", "Domlur")
    core.file_complaint("water missing near the temple, my house", "Domlur")
    status = core.track(number)
    assert set(status) == {"number", "area", "department", "received", "fixed", "others"}
    assert "temple" not in str(status) and "4th cross" not in str(status)


def test_number_follows_the_report_when_officers_join_or_split_cards(city):
    a, number = core.file_complaint("no water", "Domlur")
    b = core.add_complaint("live wire", "Domlur")
    assert core.join_cards(b, a)
    assert core.track(number)["others"] == 1
    with db.connect() as con:
        report = con.execute("SELECT complaint_id FROM tracking WHERE number=?", (number,)).fetchone()[0]
    new = core.split_report(report)
    core.set_fixed(new, True)
    assert core.track(number)["others"] == 0 and core.track(number)["fixed"]


def test_tracking_makes_no_model_call(city, monkeypatch):
    _, number = core.file_complaint("no water", "Domlur")
    monkeypatch.setattr(core, "embed", lambda *a: pytest.fail("tracking must not call the model"))
    assert core.track(number)


# The pages, rendered from the templates directly.

PAGES = jinja2.Environment(loader=jinja2.FileSystemLoader(Path(core.__file__).parent / "templates"), autoescape=True)


def render(name, temporary=False, **context):
    request = SimpleNamespace(state=SimpleNamespace(officer=None))
    return PAGES.get_template(name).render(request=request, temporary_storage=temporary, sample_data=False, **context)


def test_track_page_shows_each_status(city):
    card, number = core.file_complaint("no water", "Domlur")
    html = render("track.html", number=number, report=core.track(number))
    assert number in html and "no one else has reported" in html and "waiting for an officer" in html and "not yet." in html
    core.file_complaint("पानी नहीं", "Domlur")
    with db.connect(write=True) as con:
        dept = con.execute("INSERT INTO departments(name, text) VALUES('Water supply', 'Handles water.')").lastrowid
    core.set_department(card, dept)
    core.set_fixed(card, True)
    status = core.track(number)
    html = render("track.html", number=number, report=status)
    assert "1 other person reported the same problem" in html and "Water supply" in html
    assert f"marked it fixed on {status['fixed']}" in html and "पानी" not in html


def test_track_page_works_in_the_ten_languages_and_warns_on_the_test_site():
    html = render("track.html", number="", report=None, temporary=True)
    for lang in ("hi", "bn", "mr", "te", "ta", "gu", "ur", "kn", "or", "ml"):
        assert f'lang="{lang}"' in html
    assert "reset whenever the server restarts" in html


def test_confirmation_page_shows_the_number_and_links_to_tracking(city):
    _, number = core.file_complaint("no water", "Domlur")
    html = render("sent.html", report=core.track(number))
    assert number in html and f'href="/track?number={number}"' in html


def test_report_form_links_to_tracking():
    assert 'href="/track"' in render("report.html", areas={})
