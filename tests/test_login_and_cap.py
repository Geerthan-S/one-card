import pytest
from fastapi.testclient import TestClient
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


def log_in(client, password=PASSWORD, username="officer", next="/"):
    return client.post(
        "/login", data={"username": username, "password": password, "next": next}
    )


# Officer login


@pytest.mark.parametrize(
    "path", ["/search", "/map", "/cards/1", "/departments", "/departments?moved=1"]
)
def test_officer_pages_send_visitors_to_login(anon, path):
    r = anon.get(path)
    assert r.status_code == 303 and r.headers["location"].startswith("/login?next=")


@pytest.mark.parametrize(
    "path",
    [
        "/cards/1/join",
        "/cards/1/department",
        "/cards/1/fixed",
        "/reports/1/split",
        "/departments",
        "/flags/1/handled",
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
    "path", ["/report", "/track", "/results", "/ledger", "/login", "/healthz"]
)
def test_citizen_pages_stay_open(anon, path):
    assert anon.get(path).status_code == 200


def test_citizen_can_report_without_login(anon):
    r = anon.post("/report", data={"text": "no water here", "area": "Domlur"})
    assert r.status_code == 303 and r.headers["location"].startswith("/sent/")
    assert anon.get(r.headers["location"]).status_code == 200


def test_login_opens_officer_pages_and_logout_closes_them(anon):
    r = log_in(anon, next="/map")
    assert r.status_code == 303 and r.headers["location"] == "/map"
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie and PASSWORD not in cookie
    assert anon.get("/map").status_code == 200
    assert "Log out" in anon.get("/").text
    anon.post("/logout")
    assert anon.get("/map").status_code == 303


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
    assert anon.get("/map").status_code == 303


def test_login_is_locked_when_not_set_up(anon, monkeypatch):
    monkeypatch.setenv("OFFICER_PASSWORD", "short")
    assert log_in(anon, password="short").status_code == 503
    assert "not set up" in anon.get("/login").text
    monkeypatch.setenv("OFFICER_PASSWORD", PASSWORD)
    monkeypatch.delenv("SESSION_SECRET")
    assert log_in(anon).status_code == 503


def test_forged_old_or_stale_cookies_do_not_work(anon, monkeypatch):
    good = auth.make_cookie()
    name, expires, sig = good.split(".")

    def opens(value):
        return (
            anon.get("/map", headers={"cookie": f"{auth.COOKIE}={value}"}).status_code
            == 200
        )

    for bad in [
        f"{name}.{int(expires) + 999}.{sig}",
        f"{name}.{expires}.{sig[:-2]}AA",
        "officer",
        "a.b.c",
        "",
    ]:
        assert not opens(bad)
    assert auth.officer_from_cookie(auth.make_cookie(now=1)) is None  # expired long ago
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
    assert log_in(anon, next=target).headers["location"] == "/"


def test_login_from_another_site_is_refused(anon):
    r = anon.post(
        "/login",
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
    r = anon.post("/report", data={"text": "no water three", "area": "Domlur"})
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
    log_in(anon)
    r = anon.post(
        "/departments",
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
