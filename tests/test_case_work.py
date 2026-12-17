"""Officer tools: assign, note, reply, and the history of who did what."""
from onecard import core
from tests.test_hardening import client, log_in  # noqa: F401  (client is a fixture)


def add(client, card, kind, text):
    return client.post(f"/cards/{card}/event", data={"kind": kind, "text": text}, follow_redirects=False)


def test_assign_note_and_reply(client):  # noqa: F811
    card, number = core.file_complaint("streetlight broken near the temple", "Domlur")
    assert add(client, card, "note", "no login").status_code == 401
    log_in(client)
    for kind, text in [("assign", "Ward engineer"), ("note", "secret note"), ("reply", "A team visits on Friday")]:
        assert add(client, card, kind, text).status_code == 303
    client.post(f"/cards/{card}/fixed", data={"fixed": "true"})
    page = client.get(f"/cards/{card}").text
    assert "<strong dir=\"auto\">Ward engineer</strong>" in page and "secret note" in page and "marked fixed" in page and "officer" in page
    client.post("/logout")
    tracked = client.get(f"/track?number={number}").text
    assert "A team visits on Friday" in tracked and "secret note" not in tracked and "Ward engineer" not in tracked
    log_in(client)
    assert add(client, card, "other", "x").status_code == 422
    assert add(client, 999999, "note", "x").status_code == 404


def test_history_follows_a_joined_card(client):  # noqa: F811
    one, _ = core.file_complaint("streetlight broken near the temple", "Domlur")
    same, number = core.file_complaint("streetlight broken near the temple", "Domlur")
    assert same == one
    two = core.split_report(2)
    core.add_event(two, "officer", "note", "seen on site")
    core.add_event(two, "officer", "reply", "we are on it")
    assert core.join_cards(one, two)
    history, _ = core.case_history(one)
    assert {e["text"] for e in history} == {"seen on site", "we are on it"}
    assert core.track(number)["replies"][0]["text"] == "we are on it"
