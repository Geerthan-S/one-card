import pytest
from tests.helpers import Client as TestClient, sign_in_citizen, sign_in_officer
from onecard import auth, core, db, embed
from onecard.app import app

PASSWORD = "a-long-test-password"
SETTINGS = {
    "OFFICER_USERNAME": "officer",
    "OFFICER_PASSWORD": PASSWORD,
    "SESSION_SECRET": "x" * 40,
    "PARAM_API_KEY": "test-key-not-real",
}


def fake_vectors(texts, key):
    """Stands in for Param 2 in tests only."""
    return [[1.0, float("water" in t)] for t in texts]


@pytest.fixture
def anon(tmp_path, monkeypatch):
    """A visitor who has not logged in."""
    for k, v in {"DB_PATH": str(tmp_path / "t.sqlite3"), **SETTINGS}.items():
        monkeypatch.setenv(k, v)
    monkeypatch.delenv("PARAM_DAILY_CAP", raising=False)
    monkeypatch.setattr(embed, "request_vectors", fake_vectors)
    monkeypatch.setattr(embed.time, "sleep", lambda _: None)
    auth._failures.clear()
    with TestClient(app, follow_redirects=False) as c:
        yield c


def log_in(client, password=PASSWORD, username="officer", next="/console"):
    """The admin login: username and password."""
    return client.post(
        "/console/login", data={"username": username, "password": password, "next": next}
    )


# Officer login


@pytest.mark.parametrize(
    "path", ["/console/search", "/console/map", "/console/cards/1", "/console/departments", "/console/departments?moved=1"]
)
def test_officer_pages_send_visitors_to_login(anon, path):
    r = anon.get(path)
    assert r.status_code == 303 and r.headers["location"].startswith("/console/login?next=")


@pytest.mark.parametrize(
    "path",
    [
        "/console/cards/1/join",
        "/console/cards/1/department",
        "/console/cards/1/fixed",
        "/console/reports/1/split",
        "/console/departments",
        "/console/flags/1/handled",
    ],
)
def test_officer_actions_refused_without_login(anon, path):
    assert (
        anon.post(
            path,
            data={
                "other": 2,
                "department": 1,
                "fixed": "true",
                "name": "X",
                "text": "y" * 30,
            },
        ).status_code
        == 401
    )


@pytest.mark.parametrize(
    "path", ["/", "/app/login", "/app/track", "/app/privacy", "/results", "/ledger", "/console/login", "/healthz"]
)
def test_public_pages_stay_open(anon, path):
    assert anon.get(path).status_code == 200


@pytest.mark.parametrize("path", ["/app/report", "/app/mine"])
def test_citizen_pages_need_a_citizen_login(anon, path):
    r = anon.get(path)
    assert r.status_code == 303 and r.headers["location"].startswith("/app/login?next=")


def test_admin_login_opens_the_console(anon):
    r = log_in(anon, next="/console/map")
    assert r.status_code == 303 and r.headers["location"] == "/console/map"
    cookie = r.headers["set-cookie"].lower()
    assert auth.OFFICER_COOKIE in cookie and "httponly" in cookie and "samesite=lax" in cookie and "max-age=43200" in cookie
    assert PASSWORD not in cookie
    assert anon.get("/console/map").status_code == 200
    with db.connect() as con:
        assert con.execute("SELECT kind, officer FROM security_events").fetchall()[-1][0] == "admin login"


def test_logout_ends_the_officer_session(anon):
    sign_in_officer(anon)
    cookie = anon.cookies.get(auth.OFFICER_COOKIE)
    assert anon.get("/console/map").status_code == 200
    assert "Log out" in anon.get("/console").text
    anon.post("/console/logout")
    assert anon.get("/console/map").status_code == 303
    assert auth.officer_from_cookie(cookie) is None  # the old cookie is dead on the server too


def test_wrong_password_or_name_is_refused(anon):
    for name, password in [
        ("officer", "wrong-password-xx"),
        ("someone", PASSWORD),
        ("officer", ""),
    ]:
        r = log_in(anon, password=password, username=name)
        assert r.status_code in (401, 422) and auth.COOKIE not in r.headers.get(
            "set-cookie", ""
        )
    assert anon.get("/console/map").status_code == 303


def test_login_is_locked_when_not_set_up(anon, monkeypatch):
    monkeypatch.setenv("OFFICER_PASSWORD", "short")
    r = log_in(anon, password="short")
    assert r.status_code == 503 and "OFFICER_PASSWORD" in r.text
    assert anon.get("/console/login").status_code == 503
    monkeypatch.setenv("OFFICER_PASSWORD", PASSWORD)
    monkeypatch.delenv("SESSION_SECRET")
    assert anon.get("/console/login").status_code == 503


def test_forged_old_or_stale_cookies_do_not_work(anon, monkeypatch):
    good = auth.start_session("officer", "officer", auth.OFFICER_LIFETIME)
    token, sig = good.split(".")

    def opens(value):
        return anon.get("/console/map", headers={"cookie": f"{auth.OFFICER_COOKIE}={value}"}).status_code == 200

    stale = auth.start_session("officer", "officer", -10)  # already expired
    citizen = auth.start_session("citizen", "officer", 3600)  # a citizen session is not an officer one
    for bad in [f"{token}.{sig[:-2]}AA", f"{token[:-2]}AA.{sig}", "officer", "a.b", "", stale, citizen]:
        assert not opens(bad)
    assert opens(good)
    # Changing the password logs everyone out.
    monkeypatch.setenv("OFFICER_PASSWORD", "a-brand-new-password")
    assert not opens(good)


def test_too_many_wrong_passwords_wait(anon):
    for _ in range(auth.FAIL_LIMIT):
        assert log_in(anon, password="wrong-password-xx").status_code == 401
    assert log_in(anon).status_code == 429


@pytest.mark.parametrize(
    "target", ["https://evil.example", "//evil.example", "/\\evil.example", "evil"]
)
def test_login_never_sends_officers_to_another_site(anon, target):
    assert log_in(anon, next=target).headers["location"] == "/console"


def test_login_from_another_site_is_refused(anon):
    r = anon.post(
        "/console/login",
        data={"username": "officer", "password": PASSWORD},
        headers={"origin": "https://evil.example"},
    )
    assert r.status_code == 403


# Daily cap on Param 2 calls


def test_daily_cap_stops_calls_with_a_clear_message(anon, monkeypatch):
    monkeypatch.setenv("PARAM_DAILY_CAP", "2")
    core.add_complaint("no water one", "Domlur")
    core.add_complaint("no water two", "Domlur")
    sent = []
    monkeypatch.setattr(
        embed, "request_vectors", lambda t, *a: sent.extend(t) or fake_vectors(t, *a)
    )
    sign_in_citizen(anon)
    r = anon.post("/app/report", data={"text": "no water three", "area": "Domlur"})
    assert (
        r.status_code == 503
        and "limit of 2 Param 2 calls" in r.text
        and "no water three" in r.text
    )
    assert sent == []  # the model was not called
    assert len(core.cards()[0]["reports"]) == 2  # nothing saved
    with db.connect() as con:
        assert con.execute("SELECT COUNT(*) FROM model_calls").fetchone()[0] == 2


def test_cached_text_needs_no_call_under_the_cap(anon, monkeypatch):
    monkeypatch.setenv("PARAM_DAILY_CAP", "1")
    first = core.add_complaint("no water", "Domlur")
    assert (
        core.add_complaint("no water", "Domlur") == first
    )  # same text, cached, no call


def test_retries_count_against_the_cap(anon, monkeypatch):
    import httpx

    def busy(*_):
        request = httpx.Request("POST", embed.URL)
        raise httpx.HTTPStatusError(
            "busy", request=request, response=httpx.Response(429, request=request)
        )

    monkeypatch.setenv("PARAM_DAILY_CAP", "2")
    monkeypatch.setattr(embed, "request_vectors", busy)
    with pytest.raises(embed.DailyCapReached):
        core.add_complaint("no water", "Domlur")
    with db.connect() as con:
        assert [r[0] for r in con.execute("SELECT result FROM model_calls")] == [
            "HTTP 429",
            "HTTP 429",
        ]


def test_department_form_shows_the_cap(anon, monkeypatch):
    monkeypatch.setenv("PARAM_DAILY_CAP", "0")
    sign_in_officer(anon)
    r = anon.post(
        "/console/departments",
        data={"name": "Water", "text": "Handles water supply and pipe leaks."},
    )
    assert r.status_code == 503 and "limit of 0" in r.text


def test_calls_from_yesterday_do_not_count(anon, monkeypatch):
    monkeypatch.setenv("PARAM_DAILY_CAP", "1")
    with db.connect(write=True) as con:
        con.execute(
            "INSERT INTO model_calls(created, purpose, texts, ms, result) VALUES(?, 'complaint', 1, 5, 'ok')", (db.ago(days=2),)
        )
    core.add_complaint("no water", "Domlur")
    with pytest.raises(embed.DailyCapReached):
        core.add_complaint("pipe burst", "Domlur")


@pytest.mark.parametrize(
    "value, cap",
    [("", embed.DEFAULT_DAILY_CAP), ("50", 50), ("off", None), ("OFF", None)],
)
def test_cap_setting(monkeypatch, value, cap):
    monkeypatch.setenv("PARAM_DAILY_CAP", value)
    assert embed.daily_cap() == cap


def test_bad_cap_setting_makes_no_call(anon, monkeypatch):
    monkeypatch.setenv("PARAM_DAILY_CAP", "lots")
    with pytest.raises(embed.ModelUnavailable):
        core.add_complaint("no water", "Domlur")
    with db.connect() as con:
        assert con.execute("SELECT COUNT(*) FROM model_calls").fetchone()[0] == 0


def test_ledger_shows_todays_count(anon, monkeypatch):
    monkeypatch.setenv("PARAM_DAILY_CAP", "5")
    core.add_complaint("no water", "Domlur")
    assert "of a daily limit of 5" in anon.get("/ledger").text
