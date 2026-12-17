"""Page fixes from the jury review, and the routing score using the rule the app runs."""
import numpy as np

from tests.test_hardening import client  # noqa: F401  (client is a fixture)


def test_model_calls_link_goes_to_the_ledger_without_login(client):  # noqa: F811
    r = client.get("/model-calls", follow_redirects=False)
    assert r.status_code == 301 and r.headers["location"] == "/ledger"


def test_track_shows_the_number_format_as_an_example(client):  # noqa: F811
    html = client.get("/track").text
    assert "Example of the format (not a real number): OC-ABCD-2345" in html


def test_routing_score_picks_like_the_app(monkeypatch):
    """Closest department at the limit; below it, the keyword step; otherwise the complaint waits."""
    from scripts import evaluate
    monkeypatch.setattr(evaluate.core, "model_text", lambda t: t)
    depts = np.eye(5, dtype=np.float32)  # Garbage, Roads, Streetlights, Stray dogs, Mosquitoes
    close_to_roads = np.array([0.0, 0.7, 0.0, 0.0, 0.0], np.float32)
    below_limit_roads = np.array([0.0, 0.58, 0.0, 0.0, 0.0], np.float32)
    texts = ["the road is broken", "big pothole near school", "nothing named here"]
    picks = evaluate.app_rule(texts, [close_to_roads, below_limit_roads, below_limit_roads], depts, 0.62)
    assert picks.tolist() == [1, 1, -1]


def test_scripts_are_shown_in_plain_words():
    from onecard.core import script_label
    assert script_label("Latin") == "English letters"
    assert script_label("Devanagari") == "Devanagari script" and script_label("Tamil") == "Tamil script"
