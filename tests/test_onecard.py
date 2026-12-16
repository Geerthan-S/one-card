import httpx
import pytest
from fastapi.testclient import TestClient

from onecard import core, db, embed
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
    r = client.post("/report", data={"text": "no water here", "area": "Guindy"})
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
    r = client.post("/report", data={"text": "<script>water</script>", "area": "Guindy"})
    assert r.status_code == 200 and "<script>water" not in r.text
    assert client.post("/report", data={"text": "no water", "area": "Nowhere"}).status_code == 422
    water = {"name": "Water", "text": "Handles water supply and pipe leaks."}
    assert "1 waiting card moved" in client.post("/departments", data=water).text
    assert client.post("/departments", data=water).status_code == 422
    for path in ("/", "/report", "/departments", "/ledger"):
        assert client.get(path).status_code == 200
    assert client.get("/cards/999").status_code == 404
    monkeypatch.delenv("PARAM_API_KEY")
    assert client.post("/report", data={"text": "no water", "area": "Guindy"}).status_code == 503
