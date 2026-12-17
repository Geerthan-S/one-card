"""Track my complaint through the real routes. Needs fastapi, so it runs on the Mac (uv run pytest)."""
import pytest

pytest.importorskip("fastapi")

from fastapi.testclient import TestClient  # noqa: E402

from onecard import auth, core, embed  # noqa: E402
from onecard import app as web  # noqa: E402
from onecard.app import app  # noqa: E402

OFFICER = {"OFFICER_USERNAME": "officer", "OFFICER_PASSWORD": "a-long-test-password", "SESSION_SECRET": "x" * 40,
           "PARAM_API_KEY": "test-key-not-real"}


def fake_vectors(texts, key):
    """Stands in for Param 2 in tests only."""
    return [[1.0, float("water" in t or "पानी" in t)] for t in texts]


@pytest.fixture
def anon(tmp_path, monkeypatch):
    for k, v in {"DB_PATH": str(tmp_path / "t.sqlite3"), **OFFICER}.items():
        monkeypatch.setenv(k, v)
    monkeypatch.delenv("PARAM_DAILY_CAP", raising=False)
    monkeypatch.setattr(embed, "request_vectors", fake_vectors)
    monkeypatch.setattr(embed.time, "sleep", lambda _: None)
    auth._failures.clear()
    web._citizen_tries.clear()
    with TestClient(app, follow_redirects=False) as c:
        yield c


def send(client, text="no water here"):
    r = client.post("/report", data={"text": text, "area": "Domlur"})
    assert r.status_code == 303
    return r.headers["location"].removeprefix("/sent/")


def test_report_gives_a_tracking_number_on_the_confirmation_page(anon):
    number = send(anon)
    assert core.clean_number(number) == number
    page = anon.get(f"/sent/{number}")
    assert page.status_code == 200 and number in page.text and "/track?number=" in page.text


def test_confirmation_page_cannot_be_opened_by_counting(anon):
    send(anon)
    assert anon.get("/sent/1").status_code == 404


def test_track_page_is_public_and_shows_each_status(anon):
    number = send(anon)
    assert anon.get("/track").status_code == 200
    r = anon.get("/track", params={"number": number.lower()})
    assert r.status_code == 200 and "no one else has reported" in r.text and "not yet." in r.text
    send(anon, "पानी नहीं आ रहा")
    assert "1 other person reported the same problem" in anon.get("/track", params={"number": number}).text


def test_unknown_number_gives_a_clear_not_found(anon):
    r = anon.get("/track", params={"number": "OC-AAAA-AAAA"})
    assert r.status_code == 404 and "could not find this tracking number" in r.text


def test_officer_marking_fixed_shows_on_track_page(anon):
    number = send(anon)
    card = core.cards()[0]["id"]
    assert anon.post("/login", data={"username": "officer", "password": OFFICER["OFFICER_PASSWORD"]}).status_code == 303
    assert anon.post(f"/cards/{card}/fixed", data={"fixed": "true"}).status_code == 303
    anon.cookies.clear()  # the citizen is not logged in
    r = anon.get("/track", params={"number": number})
    assert r.status_code == 200 and "an officer marked it fixed on" in r.text


def log_in(client):
    assert client.post("/login", data={"username": "officer", "password": OFFICER["OFFICER_PASSWORD"]}).status_code == 303


def test_confirmation_page_shows_own_report_and_where_it_went(anon):
    send(anon, "no water here")
    number = send(anon, "पानी नहीं आ रहा")
    page = anon.get(f"/sent/{number}").text
    assert "पानी नहीं आ रहा" in page and "Domlur" in page and "no water here" not in page
    assert "Earlier complaints about the same problem in Karnataka › Bengaluru Urban › Bengaluru city (BBMP wards) › Domlur: <strong>1</strong>" in page


def test_citizen_fixes_the_area_with_the_number(anon):
    number = send(anon)
    r = anon.post("/track/correct", data={"number": number, "area": "Koramangala"})
    assert r.status_code == 303 and r.headers["location"].startswith("/track?number=")
    assert core.track(number)["area"] == "Koramangala"
    assert anon.post("/track/correct", data={"number": "OC-AAAA-AAAA", "area": "Domlur"}).status_code == 409


def test_citizen_flag_reaches_the_officer_dashboard_and_card(anon):
    number = send(anon)
    assert anon.post("/track/flag", data={"number": number, "reason": "new_kind", "note": "streetlight"}).status_code == 303
    assert anon.post("/track/flag", data={"number": number, "reason": "department"}).status_code == 303
    assert anon.post("/track/flag", data={"number": number, "reason": "nonsense"}).status_code == 409
    log_in(anon)
    home = anon.get("/").text
    assert "Citizen flags (2)" in home and "streetlight" in home and core.MISSING in home
    card = core.cards()[0]["id"]
    assert "Mark flag as handled" in anon.get(f"/cards/{card}").text
    flag_id = core.open_flags()[0]["id"]
    assert anon.post(f"/flags/{flag_id}/handled").status_code == 303
    assert "Citizen flags (1)" in anon.get("/").text


def test_only_officers_handle_flags(anon):
    number = send(anon)
    anon.post("/track/flag", data={"number": number, "reason": "other"})
    assert anon.post(f"/flags/{core.open_flags()[0]['id']}/handled").status_code == 401


def test_too_many_citizen_actions_from_one_device_wait(anon):
    number = send(anon)
    for _ in range(web.CITIZEN_TRIES):
        anon.post("/track/correct", data={"number": "OC-AAAA-AAAA", "area": "Domlur"})
    r = anon.post("/track/flag", data={"number": number, "reason": "other"})
    assert r.status_code == 429 and core.open_flags() == []


def test_report_fills_the_place_from_the_message(anon):
    r = anon.post("/report", data={"text": "Garbage not cleared for a week near the bus stand in Anekal, Bengaluru, at Adur village"})
    assert r.status_code == 303
    number = r.headers["location"].removeprefix("/sent/")
    assert core.track(number)["area"] == "Karnataka › Bengaluru Urban › Anekal › Adur"


def test_report_asks_in_red_for_what_the_message_does_not_say(anon):
    r = anon.post("/report", data={"text": "Garbage not cleared for a week near the bus stand in Madurai"})
    assert r.status_code == 422 and 'role="alert"' in r.text and "taluk and area" in r.text
    assert '<option selected>Tamil Nadu</option>' in r.text and '<option selected>Madurai</option>' in r.text
    r = anon.post("/report", data={"text": "No water since Monday"})
    assert r.status_code == 422 and "state, district, taluk and area" in r.text


def test_place_dropdowns_follow_the_choice_above(anon):
    assert "Karnataka" in anon.get("/places").json()
    assert "Bengaluru Urban" in anon.get("/places", params={"state": "Karnataka"}).json()
    taluks = anon.get("/places", params={"state": "Karnataka", "district": "Bengaluru Urban"}).json()
    assert "Anekal" in taluks and "Bengaluru city (BBMP wards)" in taluks
    assert "Domlur" in anon.get("/places", params={"state": "Karnataka", "district": "Bengaluru Urban",
                                                    "taluk": "Bengaluru city (BBMP wards)"}).json()
    assert anon.get("/places", params={"state": "Nowhere"}).json() == []


def test_place_guess_does_not_misfire():
    from onecard import places
    assert places.guess("Street light not working since Monday") == dict.fromkeys(places.LEVELS, "")
    assert places.guess("No water in Jayanagar for 3 days")["area"] == "Jayanagar"
    assert places.guess("Road damaged in Pune, Maharashtra")["district"] == "Pune"
