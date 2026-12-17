"""The social media demo (/demo/): the guardrail rules, the pipeline trace, and filing accepted posts as real complaints."""
from pathlib import Path

import pytest

from onecard import core, db, demo, embed, guardrail
from onecard.app import app
from tests.helpers import Client, sign_in_officer

SETTINGS = {"OFFICER_USERNAME": "officer", "OFFICER_PASSWORD": "a-long-test-password", "SESSION_SECRET": "q" * 40,
            "PARAM_API_KEY": "test-key-not-real"}
SAMPLE = {s["id"]: s["text"] for s in demo.SAMPLES}


def fake_vectors(texts, key):
    """Stands in for Param 2 in tests only."""
    return [[1.0, float("water" in t or "thanni" in t)] for t in texts]


@pytest.fixture
def client(tmp_path, monkeypatch):
    for k, v in {"DB_PATH": str(tmp_path / "t.sqlite3"), **SETTINGS}.items():
        monkeypatch.setenv(k, v)
    monkeypatch.delenv("PARAM_DAILY_CAP", raising=False)
    monkeypatch.setattr(embed, "request_vectors", fake_vectors)
    monkeypatch.setattr(embed.time, "sleep", lambda _: None)
    with Client(app, follow_redirects=False) as c:
        yield c


def calls():
    with db.connect() as con:
        return con.execute("SELECT COUNT(*) FROM model_calls").fetchone()[0]


def complaints():
    with db.connect() as con:
        return con.execute("SELECT source, source_ref, text FROM complaints").fetchall()


def post(client, text, handle="asha_blr", **kwargs):
    return client.post("/demo/post", json={"handle": handle, "text": text}, **kwargs)


# T1 to T3: the rules alone

@pytest.mark.parametrize("sample", [s for s in demo.SAMPLES])
def test_each_sample_takes_its_lane(sample):
    assert guardrail.check(sample["text"]).verdict == sample["lane"]


def test_blocked_samples_fail_the_right_check():
    spam = guardrail.check(SAMPLE["spam"]).first_failed()
    untagged = guardrail.check(SAMPLE["untagged"]).first_failed()
    assert spam.id == "spam" and "you won" in spam.detail
    assert untagged.id == "tagged"


@pytest.mark.parametrize("text, found", [("FIR 245/2026 filed", True), ("F.I.R. No. 12/26", True), ("fir no: 7/2025", True),
                                         ("the FIRE station", False), ("FIR filed", False)])
def test_fir_pattern(text, found):
    assert bool(guardrail.FIR_RE.search(text)) is found


@pytest.mark.parametrize("text, found", [("complaint no. CSR-1182", True), ("Complaint ref BBMP-77812", True),
                                         ("complaint kuduthom", False), ("reference please", False)])
def test_reference_pattern_needs_a_number(text, found):
    assert bool(guardrail.REF_RE.search(text)) is found


def test_dates():
    assert guardrail.DATE_RE.search("filed on 12/12/2026") and guardrail.DATE_RE.search("on 3 Dec")
    assert not guardrail.DATE_RE.search("call 1182")


def test_area_longest_name_wins_and_needs_whole_words():
    assert guardrail.find_area("water cut in jayanagar east today") == "Jayanagar East"
    assert guardrail.find_area("JAYANAGAR has no water") == "Jayanagar"
    assert guardrail.find_area("Jayanagarx is not a ward") is None


def test_a_city_counts_as_the_area_when_no_ward_is_named():
    assert guardrail.find_area("No water in Chennai since yesterday") == "Chennai"
    assert guardrail.find_area("Chennaila 3 naala thanni varala") == "Chennai"
    assert guardrail.find_area("மதுரையில் தண்ணீர் இல்லை") == "Madurai"
    assert guardrail.find_area("water cut in Jayanagar, Bangalore") == "Jayanagar"  # the ward wins
    assert guardrail.find_area("aloo puri stall") is None and guardrail.find_area("wo gaya tha") is None
    area = guardrail.check("@civichelp Velachery Chennai no water since 3 days").checks[4]
    assert area.passed and area.detail == "City: Chennai"


def test_a_civic_post_needs_no_police_report():
    result = guardrail.check("@civichelp Garbage not collected in Chennai since 5 days, please clear it")
    assert result.verdict == "accepted" and result.area == "Chennai"


@pytest.mark.parametrize("text, asks, not_asked", [
    ("@civichelp the road near my house is very bad, please do something", ["your area", "complaint number"], []),
    ("@civichelp Chennai la road romba mosama irukku, please do something", ["complaint number"], ["your area"]),
    ("@civichelp road very bad since 3 days near my house, please fix", ["your area"], ["complaint number"]),
])
def test_held_reply_asks_only_for_what_is_missing(text, asks, not_asked):
    result = guardrail.check(text)
    reply = demo.held_reply(result)
    assert result.verdict == "held" and "FIR" not in reply
    assert all(a in reply for a in asks) and not any(a in reply for a in not_asked)


def test_no_sample_asks_for_an_fir():
    assert not any("FIR" in s["text"] or "police" in s["text"].lower() for s in demo.SAMPLES if s["lane"] == "accepted")
    assert guardrail.check(SAMPLE["tamil"]).checks[5].label == "Complaint or police reference"


def test_tag_must_be_the_whole_handle():
    assert not guardrail.check("@civichelpdesk Jayanagar no water since 2 days, FIR 1/2026").checks[0].passed
    assert guardrail.check("@CivicHelp Jayanagar no water since 2 days, FIR 1/2026").verdict == "accepted"


def test_too_short_is_blocked():
    assert guardrail.check("@civichelp help").first_failed().id == "length"


# T4: the page

def test_page_is_public_and_makes_no_model_call(client, monkeypatch):
    monkeypatch.setattr(embed, "request_vectors", lambda *a: pytest.fail("the demo page must not call Param 2"))
    for path in ("/demo/", "/demo"):
        r = client.get(path)
        assert r.status_code == 200, path
        assert "(simulated): this page is not connected to the real X or Threads" in r.text and "/static/demo.js" in r.text
    assert client.get("/demo/feed").json() == {"feed": []}


def test_empty_feed_shows_one_example_per_outcome(client):
    page = client.get("/demo/").text
    assert page.count('class="post example') == 3 and "lane-accepted" in page and "lane-held" in page and "lane-blocked" in page


# T5 to T7: posting

def test_blocked_post_is_not_filed_and_makes_no_call(client):
    r = post(client, SAMPLE["spam"])
    data = r.json()
    assert r.status_code == 200 and data["verdict"] == "blocked" and data["lane"] == "blocked"
    assert [s["id"] for s in data["steps"]] == ["received", "tagged", "masked", "guard", "embed", "reply"]
    assert data["steps"][4]["status"] == "skipped" and "spam" in data["reply"]["text"]
    assert calls() == 0 and complaints() == []
    assert client.get("/demo/feed").json()["feed"][0]["verdict"] == "blocked"


def test_untagged_post_gets_no_reply(client):
    data = post(client, SAMPLE["untagged"]).json()
    assert data["verdict"] == "blocked" and data["reply"] is None and "does not tag" in data["not_picked_up"]
    assert data["steps"][1]["status"] == "failed" and calls() == 0


def test_held_post_asks_for_more_and_is_not_filed(client):
    data = post(client, SAMPLE["vague"]).json()
    assert data["verdict"] == "held" and "your area" in data["reply"]["text"] and "complaint number" in data["reply"]["text"]
    assert "FIR" not in data["reply"]["text"]
    assert calls() == 0 and complaints() == []


def test_accepted_post_becomes_a_real_complaint(client):
    data = post(client, SAMPLE["tamil"]).json()
    assert data["verdict"] == "accepted"
    assert [s["id"] for s in data["steps"]] == ["received", "tagged", "masked", "guard", "embed", "group", "route", "urgency", "saved", "reply"]
    rows = complaints()
    assert len(rows) == 1 and rows[0]["source"] == "x_demo" and rows[0]["source_ref"] == f"demo-{data['post']['id']}"
    assert "@civichelp" not in rows[0]["text"]
    saved = next(s for s in data["steps"] if s["id"] == "saved")
    assert saved["detail"] == data["number"] and data["number"] in data["reply"]["text"]
    assert data["links"]["track"] == f"/app/c/{data['number']}"
    with db.connect() as con:
        number = con.execute("SELECT number FROM demo_posts").fetchone()[0]
    assert number == data["number"]
    assert calls() >= 1  # the report (and the urgency examples ride along the first time)


def test_same_text_again_comes_from_the_cache(client):
    post(client, SAMPLE["english"], handle="one")
    before = calls()
    data = post(client, SAMPLE["english"], handle="two").json()
    assert data["verdict"] == "accepted" and calls() == before
    assert "0 calls" in next(s for s in data["steps"] if s["id"] == "embed")["detail"]


def test_model_offline_files_nothing_and_says_so(client, monkeypatch):
    def down(*a):
        raise embed.ModelUnavailable("Param 2 did not answer (test).")
    monkeypatch.setattr(core, "embed", down)
    data = post(client, SAMPLE["hindi"]).json()
    assert data["verdict"] == "accepted_offline" and data["number"] is None
    assert "offline" in data["reply"]["text"] and complaints() == []


# T8 to T10: safety

def test_same_post_twice_is_a_repeat(client):
    post(client, SAMPLE["vague"])
    data = post(client, SAMPLE["vague"]).json()
    assert data["verdict"] == "blocked" and "same post from the same account" in data["reply"]["text"]
    assert next(c for c in data["steps"][3]["checks"] if c["id"] == "repeat")["passed"] is False


def test_csrf_and_rate_limit(client, monkeypatch):
    assert post(client, SAMPLE["spam"], csrf=False).status_code == 403
    monkeypatch.setattr(demo, "RATE_LIMIT", 2)
    assert post(client, "@civichelp one two three four", handle="a").status_code == 200
    assert post(client, "@civichelp five six seven eight", handle="b").status_code == 200
    assert post(client, "@civichelp nine ten eleven twelve", handle="c").status_code == 429


def test_bad_input(client):
    assert post(client, "").status_code == 422
    assert post(client, "x" * (guardrail.MAX_POST + 1)).status_code == 422
    assert post(client, SAMPLE["spam"], handle="<script>").json()["post"]["handle"] == "citizen"


def test_phone_numbers_are_masked_in_the_feed(client):
    post(client, "@civichelp Jayanagar no water since 2 days, call 9876543210, FIR 3/2026")
    with db.connect() as con:
        stored = con.execute("SELECT text FROM demo_posts").fetchone()[0]
        filed = con.execute("SELECT text FROM complaints").fetchone()[0]
    assert "9876543210" not in stored and "9876543210" not in filed and stored.startswith("@civichelp")


# T11, T12

def test_admin_card_says_it_came_from_the_demo(client):
    data = post(client, SAMPLE["tamil"]).json()
    sign_in_officer(client)
    page = client.get(data["links"]["card"]).text
    assert "From the X &amp; Threads integration demo (simulated, not connected to X or Threads)" in page


def test_no_other_model_or_ai_library():
    banned = ("openai", "anthropic", "google.generativeai", "transformers", "pytesseract", "easyocr", "sentence_transformers")
    for path in Path("onecard").rglob("*.py"):
        source = path.read_text(encoding="utf-8")
        for name in banned:
            assert f"import {name}" not in source and f"from {name}" not in source, (path, name)


def test_precache_texts_match_what_filing_reads():
    texts = demo.precache_texts()
    assert len(texts) == 3 and all("@civichelp" not in t for t in texts)


# The two future-scope pages: public, static, no model call

@pytest.mark.parametrize("path, words", [
    ("/demo/architecture", ["Future implementation, not built yet", "GET /2/users/{id}/mentions", "threads_manage_mentions",
                            "core.file_complaint", "guardrail.check", "core.already_taken_in", "Privacy and moderation"]),
    ("/channels/government-portals", ["CPGRAMS", "RailMadad", "no partnership, agreement or API access", "Namma Chennai",
                                      "could connect to these the same way", "core.best_department", "Status sync back"]),
])
def test_future_scope_pages_are_public_and_make_no_call(client, path, words):
    r = client.get(path)
    assert r.status_code == 200
    page = r.text
    assert all(w in page for w in words), [w for w in words if w not in page]
    assert "<script src" not in page.split("</nav>")[1] and "<form" not in page.split("</nav>")[1]
    assert calls() == 0


def test_demo_links_to_the_architecture_page_in_a_new_tab(client):
    page = client.get("/demo/").text
    assert 'href="/demo/architecture" target="_blank" rel="noopener"' in page
    assert "Future implementation: click here to view the exact technical implementation" in page
    assert "Posts that pass the checks become real complaints in One Card." in page


def test_menu_names_the_channels(client):
    page = client.get("/channels/government-portals").text
    assert "Integration in X &amp; Threads (simulated)" in page
    assert '<a href="/channels/government-portals" aria-current="page">' in page


def test_login_page_says_why_it_asks_and_where_the_sample_data_comes_from(client):
    page = client.get("/app/login").text
    assert "Why we ask: your name and number are saved with each complaint you report" in page
    assert "I Change My City log, 2019 to 2022" in page and "OpenCity" in page and "CC BY-SA 2.0" in page
