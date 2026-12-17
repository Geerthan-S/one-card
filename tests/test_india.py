"""The all-India map: placing, generated rows, grouping, the loader run twice, and what each page shows. No model call."""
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


def test_every_state_has_a_city_and_people_can_report_there():
    assert len({c["state"] for c in core.CITIES}) == 36
    assert "Patna, Bihar" in core.AREAS and "Domlur" in core.AREAS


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
    patna = next(p for p in india.points() if p["name"] == "Patna, Bihar")
    assert patna["real"] == 2 and patna["problems"] == 1 and patna["waiting"] == patna["generated"] == 1
    assert india.summary()["unplaced"] == 1


def test_citizens_see_counts_and_the_label_but_no_words(loaded):
    page = loaded.get("/app/map").text
    assert "Patna, Bihar" in page and india.GENERATED_LABEL in page and india.NOT_GROUPED in page
    assert "Big potholes" not in page


def test_console_map_and_list_are_for_officers(loaded):
    assert loaded.get("/console/india").status_code == 303
    sign_in_officer(loaded)
    page = loaded.get("/console/map").text
    assert "Leh, Ladakh" in page and india.GENERATED_LABEL in page
    assert "Leh, Ladakh" not in loaded.get("/console/map?urgency=urgent").text
    assert "Bihar" in loaded.get("/console/india").text
    listed = loaded.get("/console/india", params={"place": "Patna, Bihar"}).text
    assert "Big potholes in Patna" in listed and "CC BY 4.0" in listed and india.GENERATED_LABEL in listed
