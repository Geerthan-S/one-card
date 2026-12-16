"""Track my complaint through the real routes. Needs fastapi, so it runs on the Mac (uv run pytest)."""
import pytest

pytest.importorskip("fastapi")

from fastapi.testclient import TestClient  # noqa: E402

from onecard import auth, core, embed  # noqa: E402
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
