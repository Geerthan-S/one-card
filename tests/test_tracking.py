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

from onecard import core, db, places  # noqa: E402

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
        dept = con.execute("INSERT INTO departments(name, text) VALUES('Water supply', 'Handles water.') RETURNING id").fetchone()[0]
    core.set_department(card, dept)
    assert core.track(number)["department"] == "Water supply"

    core.set_fixed(card, True)
    assert core.track(number)["fixed"]
    core.set_fixed(card, False)  # an officer who undoes it is shown too
    assert core.track(number)["fixed"] is None


def test_status_shows_own_words_but_no_other_citizens_words(city):
    _, number = core.file_complaint("no water at 4th cross", "Domlur")
    core.file_complaint("water missing near the temple, my house", "Domlur")
    status = core.track(number)
    assert status["text"] == "no water at 4th cross"
    assert "temple" not in str(status)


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
PAGES.filters["script"] = core.script_label  # registered in onecard/app.py too
PAGES.filters["place"] = places.full
PAGES.globals["place_form"] = places.form


def render(name, temporary=False, **context):
    request = SimpleNamespace(state=SimpleNamespace(officer=None))
    context.setdefault("reasons", core.FLAG_REASONS)
    return PAGES.get_template(name).render(request=request, temporary_storage=temporary, sample_data=False,
                                           missing_label=core.MISSING, **context)


def test_track_page_shows_each_status(city):
    card, number = core.file_complaint("no water", "Domlur")
    html = render("track.html", number=number, report=core.track(number))
    assert number in html and "no one else has reported" in html and "waiting for an officer" in html and "not yet." in html
    core.file_complaint("पानी नहीं", "Domlur")
    with db.connect(write=True) as con:
        dept = con.execute("INSERT INTO departments(name, text) VALUES('Water supply', 'Handles water.') RETURNING id").fetchone()[0]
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


# The citizen sees their own report, can fix its area, and can flag anything else for an officer.

def water_department():
    with db.connect(write=True) as con:
        return con.execute("INSERT INTO departments(name, text) VALUES('Water supply', 'Handles water.') RETURNING id").fetchone()[0]


def test_citizen_sees_own_words_area_department_and_earlier_count(city):
    core.file_complaint("no water since Monday", "Domlur")
    card, number = core.file_complaint("पानी नहीं आ रहा", "Domlur")
    core.file_complaint("தண்ணி வரல", "Domlur")
    core.set_department(card, water_department())
    status = core.track(number)
    assert (status["text"], status["area"], status["department"], status["earlier"], status["others"]) == \
        ("पानी नहीं आ रहा", "Domlur", "Water supply", 1, 2)
    html = render("sent.html", report=status)
    assert "पानी नहीं आ रहा" in html and "Water supply" in html and "Earlier complaints about the same problem in Karnataka › Bengaluru Urban › Bengaluru city (BBMP wards) › Domlur: <strong>1</strong>" in html
    assert "1 since yours" in html and "Monday" not in html and "தண்ணி" not in html


def test_area_fix_moves_the_report_and_keeps_the_original_for_the_officer(city):
    first, number = core.file_complaint("no water", "Domlur")
    core.file_complaint("पानी नहीं", "Domlur")  # shares the card
    koramangala = core.add_complaint("water not coming", "Koramangala")
    assert core.correct_area(number, "Koramangala") is True
    status = core.track(number)
    assert status["area"] == "Koramangala" and status["others"] == 1  # joined the matching Adyar card
    assert [(c["old"], c["new"]) for c in status["corrections"]] == [("Domlur", "Koramangala")]
    assert core.corrections_on_card(koramangala)[next(iter(core.corrections_on_card(koramangala)))][0]["old"] == "Domlur"
    assert len(core.cards("cards.id=?", (first,))[0]["reports"]) == 1  # the other citizen stays in Domlur


def test_area_fix_alone_with_no_match_keeps_the_card_and_department(city):
    card, number = core.file_complaint("no water", "Domlur")
    core.set_department(card, water_department())
    core.correct_area(number, "Koramangala")
    found = core.cards()[0]
    assert (found["id"], found["area"], found["department"]) == (card, "Koramangala", "Water supply")


def test_area_fix_leaving_a_card_empty_removes_it(city):
    _, number = core.file_complaint("no water", "Domlur")
    koramangala = core.add_complaint("water not coming", "Koramangala")
    core.correct_area(number, "Koramangala")
    assert [c["id"] for c in core.cards()] == [koramangala]


def test_area_fix_refuses_unknown_area_same_area_and_after_fixed(city):
    card, number = core.file_complaint("no water", "Domlur")
    with pytest.raises(core.CannotCorrect):
        core.correct_area(number, "Atlantis")
    assert core.correct_area(number, "Domlur") is False
    core.set_fixed(card, True)
    with pytest.raises(core.CannotCorrect, match="marked this problem fixed"):
        core.correct_area(number, "Koramangala")
    with pytest.raises(core.CannotCorrect, match="could not find"):
        core.correct_area("OC-AAAA-AAAA", "Koramangala")


def test_area_fix_has_a_limit_per_report(city):
    _, number = core.file_complaint("no water", "Domlur")
    for i in range(core.CORRECTION_LIMIT):
        core.correct_area(number, "Koramangala" if i % 2 == 0 else "Domlur")
    with pytest.raises(core.CannotCorrect, match="most allowed"):
        core.correct_area(number, "HSR Layout")
    assert core.track(number)["corrections_left"] == 0


def test_flags_go_to_officers_and_change_nothing_themselves(city):
    card, number = core.file_complaint("no water", "Domlur")
    core.flag(number, "department", "this is a streetlight, call +91 98765 43210")
    core.flag(number, "new_kind")
    found = core.cards()[0]
    assert (found["id"], found["department"]) == (card, None)  # nothing moved: an officer decides
    flags = core.open_flags()
    assert [f["reason_text"] for f in flags] == [core.FLAG_REASONS["new_kind"], core.FLAG_REASONS["department"]]
    assert flags[1]["note"] == "this is a streetlight, call [number]" and flags[0]["card"] == card
    assert [f["reason"] for f in core.track(number)["flags"]] == ["department", "new_kind"]


def test_flag_refuses_unknown_reason_wrong_number_and_too_many(city):
    _, number = core.file_complaint("no water", "Domlur")
    with pytest.raises(core.CannotCorrect):
        core.flag(number, "delete_everything")
    with pytest.raises(core.CannotCorrect):
        core.flag("OC-AAAA-AAAA", "other")
    for _ in range(core.FLAG_LIMIT):
        core.flag(number, "other", "x" * 1000)
    assert len(core.open_flags()[0]["note"]) == core.FLAG_NOTE_LENGTH
    with pytest.raises(core.CannotCorrect, match="most allowed"):
        core.flag(number, "other")


def test_officer_handles_a_flag_and_the_card_page_shows_it(city):
    card, number = core.file_complaint("no water", "Domlur")
    core.correct_area(number, "Koramangala")
    core.flag(number, "grouping", "two problems")
    items = next(iter(core.corrections_on_card(card).values()))
    assert [i["kind"] for i in items] == ["area", "flag"]
    assert core.handle_flag(items[1]["id"]) == card and core.open_flags() == []
    assert core.track(number)["flags"][0]["handled"]
    assert core.handle_flag(999) is None


def test_corrections_and_flags_make_no_model_call(city, monkeypatch):
    _, number = core.file_complaint("no water", "Domlur")
    core.add_complaint("water not coming", "Koramangala")
    monkeypatch.setattr(core, "embed", lambda *a: pytest.fail("citizen actions must not call the model"))
    core.correct_area(number, "Koramangala")
    core.flag(number, "other")
    core.open_flags()


def test_track_page_offers_area_fix_and_flag_but_no_department_or_text_edit(city):
    card, number = core.file_complaint("no water", "Domlur")
    html = render("track.html", number=number, report=core.track(number), areas=core.AREAS,
                  note_length=core.FLAG_NOTE_LENGTH)
    assert 'action="/track/correct"' in html and 'action="/track/flag"' in html
    assert 'name="department"' not in html and "<textarea" not in html
    for label in core.FLAG_REASONS.values():
        assert label in html
    core.set_fixed(card, True)
    html = render("track.html", number=number, report=core.track(number), areas=core.AREAS, note_length=300)
    assert 'action="/track/correct"' not in html and 'action="/track/flag"' in html


def test_cards_with_no_department_show_as_missing_other(city):
    core.file_complaint("no water", "Domlur")
    html = render("_card.html", card=core.cards()[0])
    assert core.MISSING in html
