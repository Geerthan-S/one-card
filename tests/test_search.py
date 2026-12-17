from pathlib import Path
"""Ask in any language and the meaning map. Param 2 is replaced by a stand-in; no real model call is made."""

import numpy as np
import pytest
from tests.helpers import Client as TestClient, sign_in_citizen, sign_in_officer

from onecard import auth, core, db, embed
from onecard.app import app

KEY = "test-key-not-real"
OFFICER = {
    "OFFICER_USERNAME": "officer",
    "OFFICER_PASSWORD": "test-password-long",
    "SESSION_SECRET": "s" * 40,
}
# One axis per topic, with words from several scripts, so a question in one script finds reports in others.
WORDS = [
    ("water", "pipe", "தண்ணி", "पानी"),
    ("wire", "shock", "மின்"),
    ("garbage", "kachra", "कचरा", "குப்பை", "कचऱ्या"),
]


def fake_vectors(texts, key):
    """Stands in for Param 2 in tests only."""
    return [
        [float(any(w in t.lower() for w in group)) for group in WORDS] + [0.05]
        for t in texts
    ]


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
    with TestClient(app) as c:
        sign_in_officer(c)
        sign_in_citizen(c)
        yield c


def calls(purpose=None):
    with db.connect() as con:
        if purpose:
            return con.execute(
                "SELECT COUNT(*) FROM model_calls WHERE purpose=?", (purpose,)
            ).fetchone()[0]
        return con.execute("SELECT COUNT(*) FROM model_calls").fetchone()[0]


def garbage_and_water():
    core.add_complaint("कचरा तीन दिन से नहीं उठा", "Domlur")
    core.add_complaint("குப்பை எடுக்கவில்லை", "Adugodi")
    core.add_complaint("Garbage not collected on 5th cross", "Domlur")
    core.add_complaint("No water since Monday", "Domlur")
    core.add_complaint("live wire hanging, shock risk", "Adugodi")


def test_question_in_one_script_finds_reports_in_others(client):
    garbage_and_water()
    found = core.search("kachra nahi utha")["results"]
    top = {r["text"] for r in found[:3]}
    assert top == {
        "कचरा तीन दिन से नहीं उठा",
        "குப்பை எடுக்கவில்லை",
        "Garbage not collected on 5th cross",
    }
    assert {r["script"] for r in found[:3]} == {"Devanagari", "Tamil", "Latin"}
    assert found[0]["score"] > found[-1]["score"]
    assert all(r["card"] and r["area"] for r in found)


def test_one_call_per_new_question_and_none_for_stored_reports(client):
    garbage_and_water()
    before = calls()
    core.search("kachra nahi utha")
    assert calls() == before + 1 and calls("search") == 1
    core.search(
        "kachra nahi utha", area="Domlur"
    )  # same question, new filter: cached, no call
    core.search("kachra nahi utha", department="waiting")
    assert calls() == before + 1


def test_question_is_masked_before_the_model_reads_it(client, monkeypatch):
    seen = []
    monkeypatch.setattr(
        embed,
        "request_vectors",
        lambda texts, key: seen.extend(texts) or fake_vectors(texts, key),
    )
    core.search("garbage near 9876543210 call me")
    assert seen == ["garbage near [number] call me"]


def test_filters_by_area_and_department(client):
    garbage_and_water()
    only = core.search("garbage", area="Adugodi")["results"]
    assert {r["area"] for r in only} == {"Adugodi"} and len(only) == 2
    assert core.search("garbage", department="No such department")["results"] == []
    assert (
        len(core.search("garbage", department="waiting")["results"]) == 5
    )  # no departments in this test


def test_daily_cap_stops_a_search_with_a_clear_message(client, monkeypatch):
    garbage_and_water()
    monkeypatch.setenv("PARAM_DAILY_CAP", str(calls()))
    r = client.post("/console/search", data={"question": "kachra nahi utha"})
    assert r.status_code == 503 and "limit" in r.text
    assert "Meaning map" in r.text


def test_projection_is_fixed_and_keeps_meanings_apart():
    rng = np.random.default_rng(0)
    vectors = np.vstack(
        [rng.normal([5, 0, 0, 0], 0.1, (10, 4)), rng.normal([0, 5, 0, 0], 0.1, (10, 4))]
    ).astype(np.float32)
    centre, axes = core.projection(vectors)
    again = core.projection(vectors[::-1].copy())
    assert np.allclose(axes, again[1], atol=1e-5) and np.allclose(
        centre, again[0], atol=1e-5
    )
    flat = (vectors - centre) @ axes.T
    assert (
        abs(flat[:10, 0].mean() - flat[10:, 0].mean()) > 5
    )  # the two topics land far apart
    assert np.allclose(np.linalg.norm(axes, axis=1), 1, atol=1e-5)


def test_projection_of_one_report():
    _, axes = core.projection(np.ones((1, 3), np.float32))
    assert axes.shape == (2, 3)


def test_meaning_map_makes_no_call_and_puts_same_problem_together(client):
    garbage_and_water()
    before = calls()
    picture = core.meaning_map()
    assert calls() == before and picture["question"] is None
    assert len(picture["points"]) == 5
    assert all(0 <= p["x"] <= 1 and 0 <= p["y"] <= 1 for p in picture["points"])
    at = {p["text"]: np.array([p["x"], p["y"]]) for p in picture["points"]}
    hindi, tamil, water = (
        at["कचरा तीन दिन से नहीं उठा"],
        at["குப்பை எடுக்கவில்லை"],
        at["No water since Monday"],
    )
    assert np.linalg.norm(hindi - tamil) < np.linalg.norm(hindi - water)


def test_meaning_map_places_the_question(client):
    garbage_and_water()
    found = core.search("kachra")
    picture = core.meaning_map(found["vector"])
    assert picture["question"] is not None and all(
        0 <= v <= 1 for v in picture["question"]
    )


def test_empty_map(client):
    assert core.meaning_map() == {"points": [], "question": None}


def test_page_is_for_officers_only(client):
    garbage_and_water()
    client.post("/console/logout")
    r = client.get("/console/search", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"].startswith("/console/login")
    assert client.post("/console/search", data={"question": "kachra"}).status_code == 401


def test_page_shows_results_and_map(client):
    garbage_and_water()
    before = calls()
    r = client.get("/console/search")
    assert (
        r.status_code == 200
        and "Ask in any language" in r.text
        and "Meaning map" in r.text
        and calls() == before
    )
    r = client.post("/console/search", data={"question": "kachra nahi utha", "area": "Domlur"})
    assert (
        r.status_code == 200 and "Closest reports (3)" in r.text and "/console/cards/" in r.text
    )  # the three Domlur reports
    assert r.text.index("नहीं उठा") < r.text.index("No water since Monday")
    assert calls() == before + 1


def test_page_refuses_empty_questions_and_other_sites(client):
    before = calls()
    assert client.post("/console/search", data={"question": " "}).status_code == 422
    assert (
        client.post(
            "/console/search", data={"question": "kachra", "area": "Nowhere"}
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/console/search",
            data={"question": "kachra"},
            headers={"origin": "https://evil.example"},
        ).status_code
        == 403
    )
    assert calls() == before


def test_report_text_cannot_break_out_of_the_map_script(client):
    core.add_complaint("</script><script>alert(1)</script> garbage", "Domlur")
    r = client.get("/console/search")
    assert "<script>alert(1)" not in r.text


def test_every_area_on_the_page_is_in_bengaluru(client, monkeypatch):  # noqa: F811
    import re
    row = {"source": "i_change_my_city", "department": "", "text": "street dogs", "script": "Latin", "score": .9}
    monkeypatch.setattr(core, "archive_size", lambda: 2)
    monkeypatch.setattr(core, "archive_search", lambda *_: [{**row, "area": "NULL"}, {**row, "area": "Other"}])
    page = client.post("/console/search", data={"question": "dogs"}).text
    listed = re.findall(r"<option[^>]*>([^<]+)", page.split('id="area"')[1].split("</select>")[0])
    assert listed == ["All", *sorted(core.WARDS)]
    assert page.count("Bengaluru, ward not given") == 2 and "<td>NULL" not in page and "<td>Other" not in page


def test_example_map_is_labelled_generated_and_makes_no_model_call(client, monkeypatch):
    monkeypatch.setattr(embed, "request_vectors", lambda *a: pytest.fail("the example map must not call the model"))
    r = client.get("/console/search")
    assert r.status_code == 200
    assert "Example: generated complaints, not real reports" in r.text
    assert "Generated test complaints, written from the perspective of how real citizen complaints read." in r.text
    assert "drawn from the ward field" in r.text
    template = (Path(core.__file__).parent / "templates" / "search.html").read_text()
    assert "`/console/cards/${p.card}`" in template and "`/cards/${p.card}`" not in template  # the meaning map's double-click
    assert calls() == 0


def test_example_map_data_covers_22_languages_and_groups_by_problem():
    from collections import Counter
    data = core.example_map()
    points = data["points"]
    assert len(points) == 400 and len({p["text"] for p in points}) == 400
    per_language = Counter(p["language"] for p in points)
    assert len(per_language) == 22 and set(per_language.values()) <= {18, 19}
    assert set(Counter(p["problem"] for p in points)) == set(data["problems"]) == {"water", "garbage", "roads", "power", "drains"}
    assert all(4 <= len({p["ward"] for p in points if p["problem"] == k}) <= 5 for k in data["problems"])
    assert data["label"] == "Generated test complaints, written from the perspective of how real citizen complaints read."
    assert data["purity"]["problem"] > 0.8 > data["purity"]["language"]
    assert {(r["problem"], r["ward"]) for r in data["rings"]} == {(p["problem"], p["ward"]) for p in points}
    assert all(0 <= p["x"] <= 1 and 0 <= p["y"] <= 1 for p in points)


def test_example_map_complaints_never_reach_the_queue(client):
    texts = {p["text"] for p in core.example_map()["points"]}
    with db.connect() as con:
        stored = {r[0] for r in con.execute("SELECT text FROM complaints")}
    assert not texts & stored
