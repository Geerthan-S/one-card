"""v2 sign-in: the citizen form (name, number, the location they allow; no code), admin username + password,
sessions, rate limits, CSRF, failing closed."""
import pytest

from onecard import auth, db
from onecard.app import app
from tests import helpers
from tests.helpers import Client

PASSWORD = "a-long-test-password"
SETTINGS = {"OFFICER_USERNAME": "officer", "OFFICER_PASSWORD": PASSWORD, "SESSION_SECRET": "z" * 40,
            "PARAM_API_KEY": "test-key-not-real"}


@pytest.fixture
def anon(tmp_path, monkeypatch):
    for k, v in {"DB_PATH": str(tmp_path / "t.sqlite3"), **SETTINGS}.items():
        monkeypatch.setenv(k, v)
    auth._failures.clear()
    with Client(app, follow_redirects=False) as c:
        yield c


# Citizen sign-in: name, number and the location they allow


def login(client, **data):
    return client.post("/app/login", data={"name": "Asha Rao", "phone": "98765 43210", **data})


def citizens():
    with db.connect() as con:
        return [tuple(r) for r in con.execute("SELECT name, phone_e164, lat, lng, accuracy_m FROM citizens ORDER BY id")]


def test_details_and_location_let_the_citizen_in(anon):
    assert anon.get("/app/report").headers["location"] == "/app/login?next=%2Fapp%2Freport"
    page = anon.get("/app/login?next=/app/mine")
    assert page.status_code == 200 and "/static/login.js" in page.text and 'value="/app/mine"' in page.text
    r = login(anon, name="  Asha   Rao ", next="/app/mine", lat="12.9716", lng="77.5946", accuracy_m="18.4", captured="1")
    assert r.status_code == 303 and r.headers["location"] == "/app/mine"
    cookie = r.headers["set-cookie"].lower()
    assert auth.CITIZEN_COOKIE in cookie and "httponly" in cookie and "samesite=lax" in cookie and "max-age=2592000" in cookie
    assert citizens() == [("Asha Rao", "+919876543210", 12.9716, 77.5946, 18.4)]
    assert anon.get("/app/report").status_code == 200
    assert anon.get("/app/login").headers["location"] == "/app/report"  # already in: no second account


def test_no_location_or_a_bad_one_still_lets_them_in(anon):
    for place in ({}, {"lat": "x", "lng": "1"}, {"lat": "95", "lng": "10"}):
        anon.cookies.clear()
        assert login(anon, **place).status_code == 303
    assert [c[2] for c in citizens()] == [None] * 3


@pytest.mark.parametrize("bad", [{"name": "A"}, {"name": " "}, {"name": "x" * 61}, {"phone": "12345"}, {"phone": ""}])
def test_bad_details_are_refused_and_kept_on_the_form(anon, bad):
    r = login(anon, **bad)
    assert r.status_code == 422 and 'role="alert"' in r.text and "set-cookie" not in r.headers
    assert citizens() == []


def test_typing_someone_elses_number_does_not_open_their_complaints(anon, monkeypatch):
    from onecard import core, embed
    monkeypatch.setattr(embed, "request_vectors", lambda texts, key: [[1.0, 0.0] for _ in texts])
    login(anon)
    with db.connect() as con:
        owner = con.execute("SELECT id FROM citizens").fetchone()[0]
    _, number = core.file_complaint("no water here", "Domlur", owner)
    assert number in anon.get("/app/mine").text and "no water here" in anon.get(f"/app/c/{number}").text
    anon.cookies.clear()
    assert login(anon).status_code == 303  # the same name and number on another phone
    assert number not in anon.get("/app/mine").text and "no water here" not in anon.get(f"/app/c/{number}").text


def test_logout_ends_the_session(anon):
    login(anon)
    cookie = anon.cookies.get(auth.CITIZEN_COOKIE)
    assert auth.session("citizen", cookie)
    anon.post("/app/logout")
    assert auth.session("citizen", cookie) is None
    assert anon.get("/app/report").headers["location"].startswith("/app/login")


def test_next_stays_on_this_site(anon):
    assert login(anon, next="https://evil.example/").headers["location"] == "/app/report"


def test_sign_ins_are_limited_per_address(anon):
    from onecard import citizen
    codes = []
    for _ in range(citizen.LOGIN_TRIES + 1):
        anon.cookies.pop(auth.CITIZEN_COOKIE, None)
        codes.append(login(anon).status_code)
    assert codes == [303] * citizen.LOGIN_TRIES + [429]


def test_posts_without_the_form_token_are_refused(anon):
    data = {"name": "Asha Rao", "phone": "9876543210"}
    assert anon.post("/app/login", data=data, csrf=False).status_code == 403
    assert anon.post("/app/login", data={**data, "csrf_token": "forged"}, csrf=False).status_code == 403
    assert citizens() == []
    helpers.sign_in_citizen(anon)
    assert anon.post("/app/report", data={"text": "no water", "area": "Domlur"}, csrf=False).status_code == 403
    page = anon.get("/app/report").text
    assert f'name="csrf_token" value="{auth.csrf_token(anon.cookies.get(auth.CSRF_COOKIE))}"' in page


def test_login_refuses_to_start_without_the_session_secret(anon, monkeypatch):
    monkeypatch.delenv("SESSION_SECRET")
    r = anon.get("/app/login")
    assert r.status_code == 503 and "SESSION_SECRET" in r.text and "nobody can log in" in r.text
    assert anon.get("/console/login").status_code == 503
    assert anon.post("/app/login", data={"name": "Asha Rao", "phone": "9876543210"}, csrf=False).status_code == 403
    assert citizens() == []


# Admin login: username and password only


def test_admin_login(anon):
    r = anon.post("/console/login", data={"username": "officer", "password": PASSWORD, "next": "/console/map"})
    assert r.status_code == 303 and anon.get("/console/map").status_code == 200


def test_admin_sees_full_citizen_number_on_the_complaint_page_and_masked_in_lists(anon, monkeypatch):
    from onecard import core, embed
    monkeypatch.setattr(embed, "request_vectors", lambda texts, key: [[1.0, 0.0] for _ in texts])
    citizen = helpers.sign_in_citizen(anon, phone="+919876543210")
    card, _ = core.file_complaint("no water here", "Domlur", citizen)
    helpers.sign_in_officer(anon)
    assert "+919876543210" in anon.get(f"/console/cards/{card}").text
    assert "9876543210" not in anon.get("/console").text


# Phones


@pytest.mark.parametrize("typed, phone", [("98765 43210", "+919876543210"), ("09876543210", "+919876543210"),
                                          ("+91 98765-43210", "+919876543210"), ("+44 7400 123456", "+447400123456"),
                                          ("0044 7400 123456", "+447400123456"), ("+1 (415) 555-0100", "+14155550100"),
                                          ("5876543210", "+915876543210")])
def test_any_mobile_number_is_accepted(typed, phone):
    assert auth.phone_e164(typed) == phone


@pytest.mark.parametrize("typed", ["12345", "+0123456789", "+12", "98765432101", "abc", "", None])
def test_impossible_numbers_are_refused(typed):
    assert auth.phone_e164(typed) is None


def test_phone_masking():
    assert auth.mask_phone("+919876543210") == "+91 98xxxxxx10"
    assert auth.mask_phone("+447400123456") == "+4474xxxxxx56"
