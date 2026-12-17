import os
import subprocess
import sys


import httpx
import numpy as np
import pytest
from tests.helpers import Client as TestClient, sign_in_citizen, sign_in_officer

from onecard import auth, core, db, embed, urgency
from onecard.app import app

KEY = "test-key-not-real"
OFFICER = {"OFFICER_USERNAME": "officer", "OFFICER_PASSWORD": "test-password-long", "SESSION_SECRET": "s" * 40}
WORDS = [("water", "pipe", "தண்ணி", "पानी"), ("wire", "shock", "மின்"), ("garbage", "कचरा")]


def fake_vectors(texts, key):
    """Stands in for Param 2 in tests only: one axis per topic."""
    return [[float(any(w in t.lower() for w in group)) for group in WORDS] + [0.05] for t in texts]


@pytest.fixture
def client(tmp_path, monkeypatch):
    for k, v in {"DB_PATH": str(tmp_path / "t.sqlite3"), "PARAM_API_KEY": KEY, **OFFICER}.items():
        monkeypatch.setenv(k, v)
    monkeypatch.delenv("PARAM_DAILY_CAP", raising=False)
    monkeypatch.setattr(embed, "request_vectors", fake_vectors)
    monkeypatch.setattr(embed.time, "sleep", lambda _: None)
    auth._failures.clear()
    with TestClient(app) as c:
        sign_in_officer(c)
        sign_in_citizen(c)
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
    # the first report's call also carries the fixed urgency example sentences, and nothing else
    assert sent == [*urgency.EXAMPLE_TEXTS, "water leak, call [number] or [number] or [email] [handle], since 2019"]
    assert core.cards()[0]["reports"][0]["text"] == sent[-1]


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
    r = client.post("/app/report", data={"text": "no water here", "area": "Domlur"})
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
    r = client.post("/app/report", data={"text": "<script>water</script>", "area": "Domlur"})
    assert r.status_code == 200 and "<script>water" not in r.text
    assert client.post("/app/report", data={"text": "no water", "area": "Nowhere"}).status_code == 422
    water = {"name": "Water", "text": "Handles water supply and pipe leaks."}
    assert "1 waiting card moved" in client.post("/console/departments", data=water).text
    assert client.post("/console/departments", data=water).status_code == 422
    for path in ("/", "/report", "/console/departments", "/ledger"):
        assert client.get(path).status_code == 200
    assert client.get("/console/cards/999").status_code == 404
    monkeypatch.delenv("PARAM_API_KEY")
    assert client.post("/app/report", data={"text": "no water", "area": "Domlur"}).status_code == 503


def test_typed_tamil_is_read_in_tamil_script(client, monkeypatch):
    sent = []
    monkeypatch.setattr(embed, "request_vectors", lambda t, *a: sent.extend(t) or fake_vectors(t, *a))
    core.add_complaint("Moonu naala thanni varala", "Domlur")
    assert sent == [*urgency.EXAMPLE_TEXTS, "மூணு நாளா தண்ணி வரல"]  # first report: the urgency examples ride along
    assert core.cards()[0]["reports"][0]["text"] == "Moonu naala thanni varala"
    assert not core.looks_tamil("There is no water in our street for three days")
    assert not core.looks_tamil("Hamari gali mein teen din se paani nahi aa raha")


def test_split_and_fixed(client):
    first = core.add_complaint("no water", "Domlur")
    core.add_complaint("pipe burst", "Domlur")
    report = core.cards()[0]["reports"][1]["report"]
    assert client.post(f"/console/reports/{report}/split").status_code == 200
    assert [len(c["reports"]) for c in core.cards()] == [1, 1]
    assert client.post(f"/console/reports/{report}/split").status_code == 404
    client.post(f"/console/cards/{first}/fixed", data={"fixed": "true"})
    assert core.add_complaint("no water again", "Domlur") != first
    assert first not in {c["id"] for c in core.cards("closed IS NULL")}
    client.post(f"/console/cards/{first}/fixed", data={"fixed": "false"})
    assert first in {c["id"] for c in core.cards("closed IS NULL")}


def test_alert_needs_many_new_reports_in_two_scripts(client):
    for i, area in enumerate(["Domlur", "Hebbal", "Domlur", "Hebbal"]):
        core.add_complaint(f"no water {i}", area)
    core.add_complaint("no water 5", "Domlur")
    assert core.alerts() == []  # one script only
    core.add_complaint("पानी नहीं", "Hebbal")
    (alert,) = core.alerts()
    assert alert["reports"] == 6 and dict(alert["areas"]) == {"Domlur": 3, "Hebbal": 3}
    assert "Early warning" in client.get("/console").text
    with db.connect(write=True) as con:  # the same number every day is not a rise
        for day in range(2, 8):
            for _ in range(6):
                con.execute("""INSERT INTO complaints(card_id, text, script, vector, created)
                    SELECT card_id, text, script, vector, ? FROM complaints WHERE id=1""", (db.ago(days=day),))
    assert core.alerts() == []


def test_citizen_does_not_see_other_reports(client):
    core.add_complaint("no water, my neighbour is ill", "Domlur")
    r = client.post("/app/report", data={"text": "pipe is broken", "area": "Domlur"})
    assert "1 other person" in r.text and "neighbour" not in r.text


def test_other_sites_cannot_post(client):
    data = {"text": "no water here", "area": "Domlur"}
    assert client.post("/app/report", data=data, headers={"origin": "https://evil.example"}).status_code == 403
    assert client.post("/app/report", data=data, headers={"origin": "http://testserver"}).status_code == 200


def test_map_and_results(client):
    core.add_complaint("</script><b>water", "Domlur")
    assert '"name": "Domlur"' in client.get("/console/map").text
    assert client.get("/results").status_code == 200
    missing = client.get("/console?department=waiting").text  # the filter value is unchanged; the label is the new name
    assert "Domlur" in missing and core.MISSING in missing and "Waiting for a department<" not in missing


def test_big_vague_card_does_not_attract_more():
    """Vectors in all directions have a centre that looks close to everything."""
    vague = [np.eye(4, dtype=np.float32)[i] for i in range(4)]
    _, score = core.closest({1: vague}, embed.unit(np.ones(4, np.float32)))
    assert score == pytest.approx(0.5)


def test_officer_joins_cards_and_picks_the_department(client, monkeypatch):
    alike = (core.MAYBE_SAME + core.SAME_INCIDENT) / 2  # a possible match under the rule in use, but under its joining limit
    close = {"no water": [1, 0], "dry taps": [alike, (1 - alike**2) ** 0.5]}
    monkeypatch.setattr(embed, "request_vectors", lambda texts, key: [close.get(t, [0, -1]) for t in texts])
    a, b = core.add_complaint("no water", "Domlur"), core.add_complaint("dry taps", "Domlur")
    far = core.add_complaint("no water", "Hebbal")
    assert a != b and "dry taps" in client.get(f"/console/cards/{a}").text
    assert client.post(f"/console/cards/{a}/join", data={"other": far}).status_code == 409  # another area
    assert client.post(f"/console/cards/{a}/join", data={"other": a}).status_code == 409
    assert client.post(f"/console/cards/{a}/join", data={"other": b}).status_code == 200
    assert len(core.cards("cards.id=?", (a,))[0]["reports"]) == 2 and core.cards("cards.id=?", (b,)) == []
    core.add_department("Water", "Restores the water supply of homes.")
    assert client.post(f"/console/cards/{a}/department", data={"department": 1}).status_code == 200
    assert core.cards("cards.id=?", (a,))[0]["department"] == "Water"
    assert client.post(f"/console/cards/{a}/department", data={"department": 99}).status_code == 404


def test_average_complaint_is_taken_away_before_grouping(monkeypatch):
    """New rule: two reports that share only what every complaint shares must not look alike."""
    core.use_rule("new")
    monkeypatch.setattr(core, "COMMON", np.array([0.6, 0.8, 0], np.float32))
    a, b = embed.unit(np.array([[0.6, 0.8, 0.3], [0.6, 0.8, -0.3]], np.float32))
    assert a @ b > 0.8  # raw: almost the same
    assert core.specific(a) @ core.specific(b) < 0  # without the shared part: opposite


def test_old_rule_compares_raw_vectors(monkeypatch):
    core.use_rule("old")
    monkeypatch.setattr(core, "COMMON", np.array([0.6, 0.8, 0], np.float32))
    a, b = embed.unit(np.array([[0.6, 0.8, 0.3], [0.6, 0.8, -0.3]], np.float32))
    assert np.allclose(core.specific(np.stack([a, b])), np.stack([a, b]))


def test_rule_limits_and_unknown_name_falls_back_to_old():
    core.use_rule("new")
    assert (core.GROUPING_RULE, core.SAME_INCIDENT, core.MAYBE_SAME) == ("new", 0.42, 0.25)
    core.use_rule("whatever")
    assert (core.GROUPING_RULE, core.SAME_INCIDENT, core.MAYBE_SAME) == ("old", 0.80, 0.65)


@pytest.mark.parametrize("setting, expected", [(None, "old"), ("new", "new"), ("OLD", "old"), ("typo", "old")])
def test_grouping_rule_setting_is_read_at_start(setting, expected):
    env = {k: v for k, v in os.environ.items() if k != "GROUPING_RULE"}
    if setting is not None:
        env["GROUPING_RULE"] = setting
    out = subprocess.run([sys.executable, "-c", "from onecard import core; print(core.GROUPING_RULE)"],
                         env=env, capture_output=True, text=True, check=True).stdout.split()
    assert out[-1] == expected


@pytest.mark.parametrize("rule, joined", [("old", False), ("new", True)])
def test_somewhat_alike_reports_join_only_under_the_new_rule(client, rule, joined):
    """Raw similarity about 0.71: under the old limit (0.80), above the new one (0.42)."""
    core.use_rule(rule)
    first = core.add_complaint("no water", "Guindy")
    assert (core.add_complaint("water and a wire down", "Guindy") == first) is joined


def test_saved_average_complaint_is_a_real_vector():
    common = np.load(core.Path(core.__file__).parent / "common.npy")
    assert common.ndim == 1 and len(common) > 100 and np.isfinite(common).all()


def test_one_sender_cannot_flood(client):
    codes = [client.post("/app/report", data={"text": f"no water {i}", "area": "Domlur"}).status_code for i in range(31)]
    assert codes == [200] * 30 + [429]
    with db.connect() as con:
        assert "testclient" not in con.execute("SELECT sender FROM attempts").fetchone()[0]
