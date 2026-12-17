"""Fixes from the second test session: faked addresses, long reports, huge numbers, danger words, phone formats."""
import pytest
from tests.helpers import Client as TestClient, set_officer, sign_in_citizen, sign_in_officer

from onecard import auth, core, db, embed, guard, urgency
from onecard.app import app
from tests.test_urgency import fake_vectors

PASSWORD = "a-long-test-password"


@pytest.fixture
def client(tmp_path, monkeypatch):
    for k, v in {"DB_PATH": str(tmp_path / "t.sqlite3"), "PARAM_API_KEY": "not-a-real-key",
                 "OFFICER_PASSWORD": PASSWORD, "SESSION_SECRET": "s" * 40}.items():
        monkeypatch.setenv(k, v)
    for k in ("PARAM_DAILY_CAP", "VERCEL", "RAILWAY_ENVIRONMENT", "DATABASE_URL", "OFFICER_USERNAME"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(embed, "request_vectors", fake_vectors)
    auth._failures.clear()
    db.init()
    with TestClient(app) as c:
        yield c


def log_in(c, password=PASSWORD, **headers):
    """The password step of the officer login (the SMS step is tested in test_v2_auth.py)."""
    set_officer()
    return c.post("/console/login", data={"username": "officer", "password": password}, headers=headers, follow_redirects=False)


def test_a_faked_forwarded_address_does_not_reset_the_login_lockout(client):
    for i in range(auth.FAIL_LIMIT):
        assert log_in(client, "wrong-password-xx", **{"x-forwarded-for": f"10.0.0.{i}"}).status_code == 401
    assert log_in(client, **{"x-forwarded-for": "10.9.9.9", "x-real-ip": "10.9.9.8"}).status_code == 429


def test_on_vercel_the_address_is_the_one_vercel_sets(monkeypatch):
    class Request:
        headers = {"x-forwarded-for": "1.1.1.1, 2.2.2.2", "x-real-ip": "3.3.3.3"}
        client = None
    monkeypatch.setenv("VERCEL", "1")
    assert guard.client_address(Request) == "3.3.3.3"
    Request.headers = {"x-forwarded-for": "1.1.1.1, 2.2.2.2"}
    assert guard.client_address(Request) == "2.2.2.2"


def test_correct_logins_do_not_count(client):
    for _ in range(30):
        assert log_in(client).status_code == 303


def test_long_report_with_line_breaks(client):
    sign_in_citizen(client)
    fits = ("x" * 99 + "\r\n") * 20  # 2000 as the browser counts, 2020 as sent
    assert client.post("/app/report", data={"text": fits, "area": "Domlur"}, follow_redirects=False).status_code == 303
    r = client.post("/app/report", data={"text": "keep me " * 400, "area": "Domlur"})
    assert r.status_code == 422 and "keep me keep me" in r.text and "under 2000 characters" in r.text


def test_huge_and_odd_numbers_are_not_server_errors(client):
    sign_in_officer(client)
    huge = "99999999999999999999"
    assert client.get(f"/console/cards/{huge}").status_code == 404
    for path in (f"/console/cards/{huge}/fixed", f"/console/cards/{huge}/join", f"/console/reports/{huge}/split", f"/console/flags/{huge}/handled"):
        assert client.post(path, data={"fixed": "true", "other": "1"}).status_code == 404, path
    assert client.post("/console/cards/1/join", data={"other": huge}).status_code == 422
    for query in ("group=²", "card=²", f"group={huge}", f"card={huge}"):
        assert client.get(f"/console/map?{query}").status_code == 200, query


@pytest.mark.parametrize("text", ["A wire fallen near the park", "Wires hanging very low", "live wire on the road",
                                  "Gali mein bijli ka taar gira hai", "No accident yet but a fire in the shop"])
def test_fallen_wire_phrases_are_danger(text):
    assert urgency.danger_word(text)


@pytest.mark.parametrize("text", ["The fire hydrant is leaking", "No accident so far, please fix the signal"])
def test_harmless_pairs_are_not_danger(text):
    assert urgency.danger_word(text) is None


@pytest.mark.parametrize("phone", ["98765.43210", "(080) 2345-6789", "+91 98765.43210"])
def test_more_phone_formats_are_masked(phone):
    assert core.mask(f"call {phone} now") == "call [number] now"


def test_coordinates_are_not_masked():
    assert core.mask("at 12.97160, 77.59460") == "at 12.97160, 77.59460"


def test_a_repeated_department_name_costs_no_call(client):
    core.add_department("Parks", "Looks after public parks and their benches.")
    with pytest.raises(db.IntegrityError):
        core.add_department("Parks", "A different description that was never embedded before.")
    with db.connect() as con:
        assert con.execute("SELECT COUNT(*) FROM model_calls").fetchone()[0] == 1
