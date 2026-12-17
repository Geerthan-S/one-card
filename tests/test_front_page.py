"""The citizens' front page, the footer, and what the decision panel says about a card with no department."""
from tests.helpers import sign_in_citizen, sign_in_officer
from tests.test_hardening import client  # noqa: F401  (client is a fixture)

FOOTER = "Not an official Government of India service"


def test_landing_has_two_doors_and_officers_get_the_command_centre(client):  # noqa: F811
    front = client.get("/")
    assert front.status_code == 200 and 'href="/app/report"' in front.text and 'href="/console"' in front.text
    assert "<h1>Command centre" not in front.text and FOOTER in front.text
    sign_in_officer(client)
    assert "<h1>Command centre" in client.get("/console").text
    sign_in_citizen(client)
    assert FOOTER in client.get("/app/report").text


def test_a_card_without_a_department_is_not_said_to_have_one(client):  # noqa: F811
    from onecard import core
    core.add_department("Parks", "Looks after public parks and their benches.")
    for _ in range(2):
        card, _number = core.file_complaint("zzz qqq nothing fits this", "Domlur")
    sign_in_officer(client)
    html = client.get(f"/console/cards/{card}").text
    assert "already had its department" not in html
    if "Missing / other" in html:
        assert "still waiting for an admin to choose" in html


def test_times_are_shown_in_india_time(client):  # noqa: F811
    from onecard.core import ist
    assert ist("2026-12-17 20:00:00") == "2026-12-18 01:30 IST"
    assert "UTC" not in client.get("/ledger").text


def test_a_broken_archive_does_not_break_the_ask_page(client, monkeypatch):  # noqa: F811
    from onecard import core
    monkeypatch.setattr(core, "archive_size", lambda: 1 / 0)
    sign_in_officer(client)
    r = client.get("/console/search")
    assert r.status_code == 200 and "Past complaints" not in r.text
