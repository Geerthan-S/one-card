import os

import httpx
import numpy as np
import pytest
from fastapi.testclient import TestClient

from onecard import core, db, embed, guard
from onecard.app import app

KEY = "test-key-not-real"
WORDS = [("water", "pipe", "தண்ணி", "पानी"), ("wire", "shock", "மின்"), ("garbage", "कचरा")]


def fake_vectors(texts, key):
    """Stands in for Param 2 in tests only: one axis per topic."""
    return [[float(any(w in t.lower() for w in group)) for group in WORDS] + [0.05] for t in texts]


@pytest.fixture
def client(tmp_path, monkeypatch):
    for k, v in {"DB_PATH": str(tmp_path / "t.sqlite3"), "PARAM_API_KEY": KEY}.items():
        monkeypatch.setenv(k, v)
    monkeypatch.delenv("OFFICER_PASSWORD", raising=False)
    monkeypatch.setattr(core, "COMMON", np.float32(0))  # the fake vectors share nothing
    if os.environ.get("TEST_DATABASE_URL"):  # run the same tests on Postgres; wipes that database
        monkeypatch.setenv("DATABASE_URL", os.environ["TEST_DATABASE_URL"])
        monkeypatch.setattr(guard, "hosted", lambda: False)
        with db.connect() as con:
            con.execute("DROP TABLE IF EXISTS attempts, model_calls, vector_cache, complaints, cards, departments")
    monkeypatch.setattr(embed, "request_vectors", fake_vectors)
    monkeypatch.setattr(embed.time, "sleep", lambda _: None)
    with TestClient(app) as c:
        yield c


def test_languages_share_a_card_but_areas_and_topics_do_not(client):
    tamil = core.add_complaint("தண்ணி வரல", "Velachery")
    assert core.add_complaint("पानी नहीं आ रहा", "Velachery") == tamil
    assert core.add_complaint("No water since Monday", "Velachery") == tamil
    assert core.add_complaint("No water since Monday", "Adyar") != tamil
    assert core.add_complaint("Live wire on the road", "Velachery") != tamil
    top = core.cards()[0]
    assert dict(top["scripts"]) == {"Tamil": 1, "Devanagari": 1, "Latin": 1}


def test_new_department_takes_only_waiting_cards_that_fit(client):
    core.add_department("Water", "Handles water supply and pipe leaks.")
    water, wire = core.add_complaint("pipe burst", "Guindy"), core.add_complaint("hanging wire", "Guindy")
    garbage = core.add_complaint("garbage not collected", "Guindy")
    assert core.add_department("Power", "Handles every loose wire and shock risk.") == 1
    assert {c["id"]: c["department"] for c in core.cards()} == {water: "Water", wire: "Power", garbage: None}


def test_private_details_never_reach_the_model_or_the_database(client, monkeypatch):
    sent = []
    monkeypatch.setattr(embed, "request_vectors", lambda t, *a: sent.extend(t) or fake_vectors(t, *a))
    core.add_complaint("water leak, call +91 98765 43210 or ९८७६५४३२१० or a.b@mail.in @ravi, since 2019", "Guindy")
    assert sent == ["water leak, call [number] or [number] or [email] [handle], since 2019"]
    assert core.cards()[0]["reports"][0]["text"] == sent[0]


def test_repeated_text_costs_no_second_call(client):
    core.add_complaint("no water", "Guindy")
    core.add_complaint("no water", "Adyar")
    with db.connect() as con:
        assert con.execute("SELECT COUNT(*) FROM model_calls").fetchone()[0] == 1


def test_model_failure_keeps_the_text_saves_nothing_and_hides_the_key(client, monkeypatch):
    def fail(*_):
        request = httpx.Request("POST", embed.URL)
        raise httpx.HTTPStatusError(KEY, request=request, response=httpx.Response(429, text=KEY, request=request))
    monkeypatch.setattr(embed, "request_vectors", fail)
    r = client.post("/report", data={"text": "no water here", "area": "Domlur"})
    assert r.status_code == 503 and "no water here" in r.text and "HTTP 429" in r.text and KEY not in r.text
    assert core.cards() == []
    with db.connect() as con:
        assert [r["result"] for r in con.execute("SELECT result FROM model_calls")] == ["HTTP 429"] * 3


def test_request_follows_the_official_format(monkeypatch):
    def post(url, **kw):
        assert url == "https://api-3cf4b59f.bharatgen.com/v1/embeddings"
        assert kw["json"] == {"model": "param2-embedding", "input": ["a", "b"]}
        assert kw["headers"] == {"Authorization": f"Bearer {KEY}"}
        return httpx.Response(200, request=httpx.Request("POST", url),
                              json={"data": [{"index": 1, "embedding": [2]}, {"index": 0, "embedding": [1]}]})
    monkeypatch.setattr(httpx, "post", post)
    assert embed.request_vectors(["a", "b"], KEY) == [[1], [2]]


@pytest.mark.parametrize("bad", [[], [[0, 0]], [[float("nan"), 1]], [[1, 2], [3, 4]]])
def test_bad_vectors_are_refused(client, monkeypatch, bad):
    monkeypatch.setattr(embed, "request_vectors", lambda *_: bad)
    with pytest.raises(embed.ModelUnavailable):
        core.add_complaint("no water", "Guindy")


def test_pages(client, monkeypatch):
    r = client.post("/report", data={"text": "<script>water</script>", "area": "Domlur"})
    assert r.status_code == 200 and "<script>water" not in r.text
    assert client.post("/report", data={"text": "no water", "area": "Nowhere"}).status_code == 422
    water = {"name": "Water", "text": "Handles water supply and pipe leaks."}
    assert "1 waiting card moved" in client.post("/departments", data=water).text
    assert client.post("/departments", data=water).status_code == 422
    for path in ("/", "/report", "/departments", "/ledger"):
        assert client.get(path).status_code == 200
    assert client.get("/cards/999").status_code == 404
    monkeypatch.delenv("PARAM_API_KEY")
    assert client.post("/report", data={"text": "no water", "area": "Domlur"}).status_code == 503


def test_typed_tamil_is_read_in_tamil_script(client, monkeypatch):
    sent = []
    monkeypatch.setattr(embed, "request_vectors", lambda t, *a: sent.extend(t) or fake_vectors(t, *a))
    core.add_complaint("Moonu naala thanni varala", "Domlur")
    assert sent == ["மூணு நாளா தண்ணி வரல"]
    assert core.cards()[0]["reports"][0]["text"] == "Moonu naala thanni varala"
    assert not core.looks_tamil("There is no water in our street for three days")
    assert not core.looks_tamil("Hamari gali mein teen din se paani nahi aa raha")


def test_split_and_fixed(client):
    first = core.add_complaint("no water", "Domlur")
    core.add_complaint("pipe burst", "Domlur")
    report = core.cards()[0]["reports"][1]["report"]
    assert client.post(f"/reports/{report}/split").status_code == 200
    assert [len(c["reports"]) for c in core.cards()] == [1, 1]
    assert client.post(f"/reports/{report}/split").status_code == 404
    client.post(f"/cards/{first}/fixed", data={"fixed": "true"})
    assert core.add_complaint("no water again", "Domlur") != first
    assert first not in {c["id"] for c in core.cards("closed IS NULL")}
    client.post(f"/cards/{first}/fixed", data={"fixed": "false"})
    assert first in {c["id"] for c in core.cards("closed IS NULL")}


def test_alert_needs_many_new_reports_in_two_scripts(client):
    for i, area in enumerate(["Domlur", "Hebbal", "Domlur", "Hebbal"]):
        core.add_complaint(f"no water {i}", area)
    core.add_complaint("no water 5", "Domlur")
    assert core.alerts() == []  # one script only
    core.add_complaint("पानी नहीं", "Hebbal")
    (alert,) = core.alerts()
    assert alert["reports"] == 6 and dict(alert["areas"]) == {"Domlur": 3, "Hebbal": 3}
    assert "Early warning" in client.get("/").text
    with db.connect(write=True) as con:  # the same number every day is not a rise
        for day in range(2, 8):
            for _ in range(6):
                con.execute("""INSERT INTO complaints(card_id, text, script, vector, created)
                    SELECT card_id, text, script, vector, ? FROM complaints WHERE id=1""", (db.ago(days=day),))
    assert core.alerts() == []


def test_citizen_does_not_see_other_reports(client):
    core.add_complaint("no water, my neighbour is ill", "Domlur")
    r = client.post("/report", data={"text": "pipe is broken", "area": "Domlur"})
    assert "1 other report" in r.text and "neighbour" not in r.text


def test_other_sites_cannot_post(client):
    data = {"text": "no water here", "area": "Domlur"}
    assert client.post("/report", data=data, headers={"origin": "https://evil.example"}).status_code == 403
    assert client.post("/report", data=data, headers={"origin": "http://testserver"}).status_code == 200


def test_map_and_results(client):
    core.add_complaint("</script><b>water", "Domlur")
    assert '"name": "Domlur"' in client.get("/map").text
    assert client.get("/results").status_code == 200
    assert "Domlur" in client.get("/?department=waiting").text


def test_big_vague_card_does_not_attract_more():
    """Vectors in all directions have a centre that looks close to everything."""
    vague = [np.eye(4, dtype=np.float32)[i] for i in range(4)]
    _, score = core.closest({1: vague}, embed.unit(np.ones(4, np.float32)))
    assert score == pytest.approx(0.5)


def test_officer_joins_cards_and_picks_the_department(client, monkeypatch):
    close = {"no water": [1, 0], "dry taps": [.35, .937]}  # alike, but under the limit
    monkeypatch.setattr(embed, "request_vectors", lambda texts, key: [close.get(t, [0, -1]) for t in texts])
    a, b = core.add_complaint("no water", "Domlur"), core.add_complaint("dry taps", "Domlur")
    far = core.add_complaint("no water", "Hebbal")
    assert a != b and "dry taps" in client.get(f"/cards/{a}").text
    assert client.post(f"/cards/{a}/join", data={"other": far}).status_code == 409  # another area
    assert client.post(f"/cards/{a}/join", data={"other": a}).status_code == 409
    assert client.post(f"/cards/{a}/join", data={"other": b}).status_code == 200
    assert len(core.cards("cards.id=?", (a,))[0]["reports"]) == 2 and core.cards("cards.id=?", (b,)) == []
    core.add_department("Water", "Restores the water supply of homes.")
    assert client.post(f"/cards/{a}/department", data={"department": 1}).status_code == 200
    assert core.cards("cards.id=?", (a,))[0]["department"] == "Water"
    assert client.post(f"/cards/{a}/department", data={"department": 99}).status_code == 404


def test_officer_pages_need_the_password(client, monkeypatch):
    card = core.add_complaint("no water at my house", "Domlur")
    monkeypatch.setattr(guard, "hosted", lambda: True)
    for path in ("/", "/map", "/departments", f"/cards/{card}"):  # no password set online: locked, not open
        assert "my house" not in client.get(path).text
    monkeypatch.setenv("OFFICER_PASSWORD", "a long test password")
    assert client.get("/map", follow_redirects=False).headers["location"] == "/login"
    assert client.post(f"/cards/{card}/fixed", data={"fixed": "true"}).status_code == 403
    assert client.get("/report").status_code == client.get("/results").status_code == client.get("/ledger").status_code == 200
    assert client.post("/login", data={"password": "wrong"}).status_code == 403
    until = "99999999999"
    for forged in ("", "x", f"{until}.", f"{until}.{'0' * 64}", f"1.{guard.sign('1')}"):
        assert not guard.is_officer(forged)
    assert guard.is_officer(guard.new_cookie())
    r = client.post("/login", data={"password": "a long test password"}, follow_redirects=False)
    assert all(x in r.headers["set-cookie"].lower() for x in ("httponly", "secure", "samesite=lax"))
    client.cookies.set(guard.COOKIE, guard.new_cookie())
    assert "my house" in client.get("/").text
    assert [client.post("/login", data={"password": "wrong"}).status_code for _ in range(9)][-1] == 429


def test_one_sender_cannot_flood(client):
    codes = [client.post("/report", data={"text": f"no water {i}", "area": "Domlur"}).status_code for i in range(31)]
    assert codes == [200] * 30 + [429]
    with db.connect() as con:
        assert "testclient" not in con.execute("SELECT sender FROM attempts").fetchone()[0]
