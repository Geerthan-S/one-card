"""A citizen's complaint through the real routes: filing, the report's page, public status, area fix and flags."""
import pytest

from onecard import auth, core, embed
from onecard.app import app
from tests.helpers import Client as TestClient, sign_in_citizen, sign_in_officer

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
    with TestClient(app, follow_redirects=False) as c:
        yield c


@pytest.fixture
def citizen(anon):
    sign_in_citizen(anon)
    return anon


def send(client, text="no water here"):
    r = client.post("/app/report", data={"text": text, "area": "Domlur"})
    assert r.status_code == 303
    return r.headers["location"].removeprefix("/app/c/").removesuffix("?sent=1")


def test_report_gives_a_tracking_number_on_its_page(citizen):
    number = send(citizen)
    assert core.clean_number(number) == number
    page = citizen.get(f"/app/c/{number}?sent=1")
    assert page.status_code == 200 and number in page.text and "You are the first to report this in Domlur" in page.text


def test_old_addresses_move(anon):
    assert anon.get("/sent/OC-AAAA-AAAA").headers["location"] == "/app/c/OC-AAAA-AAAA"
    r = anon.get("/track?number=x")
    assert r.status_code == 301 and r.headers["location"] == "/app/track?number=x"
    assert anon.get("/report").headers["location"] == "/app/report"


def test_public_status_shows_no_words(citizen):
    number = send(citizen, "no water near my house")
    citizen.cookies.delete(auth.CITIZEN_COOKIE)
    assert citizen.get("/app/track", params={"number": number.lower()}).headers["location"] == f"/app/c/{number}"
    r = citizen.get(f"/app/c/{number}")
    assert r.status_code == 200 and "New" in r.text and "Received" in r.text
    assert "no water near my house" not in r.text and "on the phone they filed it from" in r.text


def test_another_citizen_sees_status_only(citizen):
    number = send(citizen, "no water near my house")
    sign_in_citizen(citizen, phone="+919000000001", name="Someone Else")
    r = citizen.get(f"/app/c/{number}")
    assert r.status_code == 200 and "no water near my house" not in r.text and "Only the person who filed it" in r.text
    assert citizen.post(f"/app/c/{number}/flag", data={"reason": "other"}).status_code == 403


def test_unknown_number_gives_a_clear_not_found(anon):
    r = anon.get("/app/track", params={"number": "OC-AAAA-AAAA"}, follow_redirects=True)
    assert r.status_code == 404 and "could not find this tracking number" in r.text


def test_officer_marking_fixed_shows_on_the_report_page(citizen):
    number = send(citizen)
    card = core.cards()[0]["id"]
    sign_in_officer(citizen)
    assert citizen.post(f"/console/cards/{card}/fixed", data={"fixed": "true"}).status_code == 303
    assert "Resolved" in citizen.get(f"/app/c/{number}").text


def test_own_page_shows_own_words_and_earlier_count(citizen):
    send(citizen, "no water here")
    number = send(citizen, "पानी नहीं आ रहा")
    page = citizen.get(f"/app/c/{number}").text
    assert "पानी नहीं आ रहा" in page and "Domlur" in page and "no water here" not in page
    assert "1 earlier report of the same problem" in page


def test_citizen_fixes_the_area(citizen):
    number = send(citizen)
    r = citizen.post(f"/app/c/{number}/correct", data={"area": "Koramangala"})
    assert r.status_code == 303 and r.headers["location"] == f"/app/c/{number}#yours"
    assert core.track(number)["area"] == "Koramangala"
    assert citizen.post("/app/c/OC-AAAA-AAAA/correct", data={"area": "Domlur"}).status_code == 403


def test_citizen_flag_reaches_the_officer_dashboard_and_card(citizen):
    number = send(citizen)
    assert citizen.post(f"/app/c/{number}/flag", data={"reason": "new_kind", "note": "streetlight"}).status_code == 303
    assert citizen.post(f"/app/c/{number}/flag", data={"reason": "department"}).status_code == 303
    assert citizen.post(f"/app/c/{number}/flag", data={"reason": "nonsense"}).status_code == 409
    sign_in_officer(citizen)
    home = citizen.get("/console").text
    assert "Citizen flags (2)" in home and "streetlight" in home and core.MISSING in home
    card = core.cards()[0]["id"]
    assert "Mark flag as handled" in citizen.get(f"/console/cards/{card}").text
    flag_id = core.open_flags()[0]["id"]
    assert citizen.post(f"/console/flags/{flag_id}/handled").status_code == 303
    assert "Citizen flags (1)" in citizen.get("/console").text


def test_only_officers_handle_flags(citizen):
    number = send(citizen)
    citizen.post(f"/app/c/{number}/flag", data={"reason": "other"})
    assert citizen.post(f"/console/flags/{core.open_flags()[0]['id']}/handled").status_code == 401


def test_too_many_citizen_changes_from_one_device_wait(citizen):
    number = send(citizen)
    for area in ["Koramangala", "Domlur"] * 5:
        citizen.post(f"/app/c/{number}/correct", data={"area": area})
    r = citizen.post(f"/app/c/{number}/flag", data={"reason": "other"})
    assert r.status_code == 429 and core.open_flags() == []


def test_own_page_offers_area_fix_and_flag_but_no_department_or_text_edit(citizen):
    number = send(citizen)
    html = citizen.get(f"/app/c/{number}").text
    assert f'action="/app/c/{number}/correct"' in html and f'action="/app/c/{number}/flag"' in html
    assert 'name="department"' not in html and "<textarea" not in html
    for label in core.FLAG_REASONS.values():
        assert label in html
    core.set_fixed(core.cards()[0]["id"], True)
    html = citizen.get(f"/app/c/{number}").text
    assert f'action="/app/c/{number}/correct"' not in html and f'action="/app/c/{number}/flag"' in html
