"""The citizens' front page, the footer, and what the decision panel says about a card with no department."""
from tests.test_hardening import client, log_in  # noqa: F401  (client is a fixture)

FOOTER = "Not an official Government of India service"


def test_citizens_get_a_front_page_and_officers_the_command_centre(client):  # noqa: F811
    front = client.get("/")
    assert front.status_code == 200 and 'href="/report"' in front.text and 'href="/track"' in front.text
    assert "<h1>Command centre" not in front.text and FOOTER in front.text
    log_in(client)
    assert "<h1>Command centre" in client.get("/").text
    assert FOOTER in client.get("/report").text


def test_a_card_without_a_department_is_not_said_to_have_one(client):  # noqa: F811
    from onecard import core
    core.add_department("Parks", "Looks after public parks and their benches.")
    for _ in range(2):
        card, _number = core.file_complaint("zzz qqq nothing fits this", "Domlur")
    log_in(client)
    html = client.get(f"/cards/{card}").text
    assert "already had its department" not in html
    if "Missing / other" in html:
        assert "still waiting for an officer to choose" in html
