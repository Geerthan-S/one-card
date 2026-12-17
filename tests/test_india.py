"""Past public complaints: placing, generated rows, grouping, the loader run twice, and pages showing Bengaluru only. No model call."""
import numpy as np
import pytest

from onecard import core, db, embed, india
from scripts import load_india
from tests.helpers import sign_in_officer
from tests.test_v2_app import anon  # noqa: F401

SENTENCES = {c["lang"]: {"roads": ["{p} road"], "railways": ["{p} rail"]} for c in core.CITIES}


def corpus(text, source="killer_roads", **extra):
    return {"text": text, "source": source, "is_real": "true", "is_complaint": "unknown", "source_category": "", "licence": "CC BY 4.0",
            "url": "https://example.org", "language": "en", "department": "roads", **extra}


def rows():
    real = list(load_india.real_rows([corpus("Potholes in Patna"), corpus("Big potholes in Patna"), corpus("From Pune to Surat"),
                                      corpus("Not a complaint, Pune", is_complaint="false"), corpus("Dug road", "i_change_my_city")],
                                     {"Dug road": "Domlur"}))
    return real, real + list(load_india.generated_rows(real, SENTENCES))


def test_only_one_named_city_gives_a_place():
    patterns = load_india.city_patterns()
    assert load_india.city_of("No water in Bombay", patterns)["city"] == "Mumbai"
    assert load_india.city_of("Pune to Surat train late", patterns) is None
    assert load_india.city_of("Chennai Express has no water", patterns) is None
    assert load_india.city_of("sab chala gaya", patterns) is None


def test_reports_are_for_bengaluru_wards_only():
    assert "Domlur" in core.AREAS and "Patna, Bihar" not in core.AREAS


def test_generated_rows_fill_only_what_real_rows_leave_open():
    real, everything = rows()
    made = [r for r in everything if r["is_generated"]]
    assert len(real) == 4 and not any(r["place"] == "Patna, Bihar" and r["category"] == "roads" for r in made)
    assert {r["state"] for r in everything if r["state"]} == {c["state"] for c in core.CITIES}
    assert all(r["source"] == "generated" and r["label"] == india.GENERATED_LABEL for r in made)
    assert not any(r["place"].startswith("Kavaratti") and r["category"] == "railways" for r in made)


def load():
    real, everything = rows()
    vector = np.array([1, 0], np.float32)
    load_india.group(everything, {load_india.key(r): vector for r in real})
    return load_india.save(everything, [("2026-12-17 12:00:00", "india load", 192, 900, "ok")])


@pytest.fixture
def loaded(anon, monkeypatch):  # noqa: F811
    def no_call(*_):
        raise AssertionError("a page called Param 2")
    load()
    monkeypatch.setattr(embed, "request_vectors", no_call)
    return anon


def test_loading_twice_adds_nothing(loaded):
    with db.connect() as con:
        n, calls = (con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("india_reports", "model_calls"))
    assert load() == (0, 0) and n > 100 and calls == 1
    domlur = next(p for p in india.points() if p["name"] == "Domlur")
    assert domlur["real"] == domlur["problems"] == 1 and domlur["waiting"] == 0


def test_the_public_map_shows_bengaluru_counts_only(loaded):
    page = loaded.get("/app/map").text
    assert '"Domlur"' in page and "Patna" not in page and "All India" not in page and india.GENERATED_LABEL not in page
    assert "Dug road" not in page  # counts only, nobody's words


def test_console_map_and_past_list_are_bengaluru_only_and_for_officers(loaded):
    assert loaded.get("/console/past?place=Domlur").status_code == 303
    sign_in_officer(loaded)
    page = loaded.get("/console/map").text
    assert '"Domlur"' in page and "Patna" not in page and "All India" not in page
    assert '"past"' not in loaded.get("/console/map?urgency=urgent").text
    listed = loaded.get("/console/past", params={"place": "Domlur"}).text
    assert "Dug road" in listed and "CC BY 4.0" in listed
    assert "Big potholes" not in loaded.get("/console/past", params={"place": "Patna, Bihar"}).text


def test_the_old_read_them_address_still_works(loaded):
    sign_in_officer(loaded)
    r = loaded.get("/console/india", params={"place": "Domlur"})
    assert r.status_code == 303 and "Dug road" in loaded.get(r.headers["location"]).text
    assert loaded.get("/console/india").headers["location"] == "/console/map"
