"""v2 sign-in: Firebase ID tokens checked against Google-style certificates (a local test key here), citizen OTP login
with any phone and the location they allow, admin username + password, sessions, rate limits, CSRF, failing closed."""
import pytest

from onecard import auth, db, firebase
from onecard.app import app
from tests import helpers
from tests.helpers import Client, token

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


# The token check itself


def test_valid_token_gives_the_phone(anon):
    assert firebase.verify(token("+919876543210")) == "+919876543210"


@pytest.mark.parametrize("bad, message", [
    (dict(aud="another-project"), "Sign-in failed"),
    (dict(iss="https://securetoken.google.com/another-project"), "Sign-in failed"),
    (dict(iss="https://evil.example/one-card-test"), "Sign-in failed"),
    (dict(exp=-120), "expired"),
    (dict(phone=None), "no phone number"),
    (dict(key=helpers.OTHER_KEY), "Sign-in failed"),  # signed by a key Google never published
    (dict(kid="unknown-key"), "Sign-in failed"),
    (dict(auth_age=3600), "Sign-in failed"),  # signed in an hour ago: too old to start a session
    (dict(auth_age=-3600), "Sign-in failed"),  # signed in "in the future"
])
def test_bad_tokens_are_refused(anon, bad, message):
    with pytest.raises(firebase.BadToken, match=message):
        firebase.verify(token(**bad))


def test_non_rs256_and_garbage_are_refused(anon):
    import jwt
    hs = jwt.encode({"aud": helpers.PROJECT, "phone_number": "+919876543210"}, "secret", algorithm="HS256",
                    headers={"kid": helpers.KID})
    for bad in (hs, "x" * 40, None, ""):
        with pytest.raises(firebase.BadToken):
            firebase.verify(bad)


def test_certificates_are_kept_as_long_as_google_says(anon, monkeypatch):
    fetched = []
    monkeypatch.setattr(firebase, "fetch_certs", lambda: fetched.append(1) or ({helpers.KID: helpers.CERT_PEM}, 3600))
    firebase._certs.update(keys={}, until=0.0)
    firebase.verify(token())
    firebase.verify(token())
    assert fetched == [1]


# Citizen login


def verify(client, phone="+919876543210", next="/app/report", **kw):
    return client.post("/api/auth/verify", json={"id_token": token(phone, **kw), "next": next})


def test_first_login_asks_the_name_then_lets_the_citizen_in(anon):
    r = verify(anon)
    assert r.status_code == 200 and r.json()["next"] == "/app/name?next=%2Fapp%2Freport"
    cookie = r.headers["set-cookie"].lower()
    assert auth.CITIZEN_COOKIE in cookie and "httponly" in cookie and "samesite=lax" in cookie and "max-age=2592000" in cookie
    assert anon.get("/app/report").headers["location"].startswith("/app/name")  # no name yet
    for bad in ("A", " ", "x" * 61):
        assert anon.post("/app/name", data={"name": bad}).status_code == 422
    assert anon.post("/app/name", data={"name": "  Asha   Rao "}).status_code == 303
    with db.connect() as con:
        assert con.execute("SELECT name FROM citizens").fetchone()[0] == "Asha Rao"
    assert anon.get("/app/report").status_code == 200
    anon.cookies.clear()
    assert verify(anon).json()["next"] == "/app/report"  # second login: no name question


def test_each_login_gets_a_new_session_and_logout_ends_it(anon):
    verify(anon)
    first = anon.cookies.get(auth.CITIZEN_COOKIE)
    verify(anon)
    second = anon.cookies.get(auth.CITIZEN_COOKIE)
    assert first != second and auth.session("citizen", first) is None  # rotated: the old one is gone
    anon.post("/app/logout")
    assert auth.session("citizen", second) is None


def test_bad_token_makes_no_citizen(anon):
    assert verify(anon, aud="another-project").status_code == 401
    with db.connect() as con:
        assert con.execute("SELECT COUNT(*) FROM citizens").fetchone()[0] == 0


def test_start_checks_the_number(anon):
    assert anon.post("/api/auth/start", json={"phone": "98765 43210"}).json() == {"phone": "+919876543210"}
    assert anon.post("/api/auth/start", json={"phone": "+44 7400 123456"}).json() == {"phone": "+447400123456"}
    for bad in ("12345", "98765432101", None, "+12"):
        assert anon.post("/api/auth/start", json={"phone": bad}).status_code == 422


def test_a_number_outside_india_signs_in(anon):
    assert verify(anon, phone="+447400123456").status_code == 200


def test_location_allowed_at_sign_in_is_saved_on_the_citizen(anon):
    r = anon.post("/api/auth/verify", json={"id_token": token(), "location": {"lat": 12.9716, "lng": 77.5946,
                                                                                "accuracy_m": 18.4, "captured": 1}})
    assert r.status_code == 200
    with db.connect() as con:
        row = con.execute("SELECT lat, lng, accuracy_m, location_captured_at FROM citizens").fetchone()
    assert (row[0], row[1], row[2]) == (12.9716, 77.5946, 18.4) and row[3]  # an implausible phone time becomes ours


def test_sign_in_without_location_still_works_and_bad_location_is_dropped(anon):
    for place in (None, {"lat": "x", "lng": 1}, {"lat": 95, "lng": 10}, "nowhere"):
        anon.cookies.clear()
        assert anon.post("/api/auth/verify", json={"id_token": token(), "location": place}).status_code == 200
    with db.connect() as con:
        assert con.execute("SELECT lat FROM citizens").fetchone()[0] is None


def test_rate_limit_per_address_and_per_phone(anon, monkeypatch):
    codes = [anon.post("/api/auth/start", json={"phone": f"98765432{i:02d}"}).status_code for i in range(6)]
    assert codes == [200] * 5 + [429]
    # The same phone from other addresses is limited too.
    monkeypatch.setattr("onecard.guard.client_address", lambda r: f"10.0.0.{id(r) % 250}")
    phone_codes = []
    for i in range(6):
        monkeypatch.setattr("onecard.guard.client_address", lambda r, i=i: f"10.1.0.{i}")
        phone_codes.append(anon.post("/api/auth/start", json={"phone": "9000000001"}).status_code)
    assert phone_codes == [200] * 5 + [429]
    monkeypatch.setattr("onecard.guard.client_address", lambda r: "10.2.0.1")
    assert [verify(anon, aud="x").status_code for _ in range(6)][-1] == 429


def test_posts_without_the_form_token_are_refused(anon):
    assert anon.post("/api/auth/start", json={"phone": "9876543210"}, csrf=False).status_code == 403
    assert anon.post("/api/auth/start", json={"phone": "9876543210"}, csrf=False,
                     headers={"x-csrf-token": "forged"}).status_code == 403
    helpers.sign_in_citizen(anon)
    assert anon.post("/app/report", data={"text": "no water", "area": "Domlur"}, csrf=False).status_code == 403
    assert anon.post("/app/report", data={"text": "no water", "area": "Domlur", "csrf_token": "x"}, csrf=False).status_code == 403
    page = anon.get("/app/report").text
    assert f'name="csrf_token" value="{auth.csrf_token(anon.cookies.get(auth.CSRF_COOKIE))}"' in page


@pytest.mark.parametrize("missing", ["FIREBASE_API_KEY", "FIREBASE_AUTH_DOMAIN", "FIREBASE_PROJECT_ID", "SESSION_SECRET"])
def test_login_refuses_to_start_without_settings(anon, monkeypatch, missing):
    monkeypatch.delenv(missing)
    r = anon.get("/app/login")
    assert r.status_code == 503 and missing in r.text and "nobody can log in" in r.text
    assert anon.get("/console/login").status_code == (503 if missing == "SESSION_SECRET" else 200)
    assert anon.post("/api/auth/verify", json={"id_token": token()}, csrf=missing != "SESSION_SECRET").status_code in (403, 503)
    with db.connect() as con:
        assert con.execute("SELECT COUNT(*) FROM citizens").fetchone()[0] == 0


def test_login_page_loads_firebase_with_a_strict_policy(anon):
    r = anon.get("/app/login")
    assert r.status_code == 200 and '/static/otp.js' in r.text and helpers.PROJECT in r.text
    policy = r.headers["content-security-policy"]
    assert "frame-ancestors 'none'" in policy and "https://www.gstatic.com" in policy and "unsafe-eval" not in policy
    assert r.headers["x-frame-options"] == "DENY" and r.headers["referrer-policy"] == "same-origin"
    assert 'href="/app/privacy"' in r.text


# Admin login: username and password only, no SMS


def test_admin_login_needs_no_phone_or_firebase(anon, monkeypatch):
    for k in helpers.FIREBASE:
        monkeypatch.delenv(k)
    r = anon.post("/console/login", data={"username": "officer", "password": PASSWORD, "next": "/console/map"})
    assert r.status_code == 303 and anon.get("/console/map").status_code == 200
    assert anon.get("/app/login").status_code == 503  # citizens still need Firebase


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
