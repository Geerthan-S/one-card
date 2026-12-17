import json
from pathlib import Path

from tests.helpers import sign_in_officer
from tests.test_v2_app import anon  # noqa: F401


def test_evaluation_is_public_linked_for_admins_and_matches_the_results_files(anon):  # noqa: F811
    page = anon.get("/evaluation")
    assert page.status_code == 200
    routing, urgency = (json.loads(Path(f).read_text()) for f in ("results.json", "results_urgency.json"))
    for score in (routing["routing_current"]["accuracy_no_limit"], routing["word_matching_accuracy"], urgency["test"]["app"]["accuracy"]):
        assert f"{round(score * 100)}%" in page.text
    assert "Where it is weak" in page.text and "Generated test complaints" in page.text
    sign_in_officer(anon)
    assert 'href="/evaluation"' in anon.get("/console").text
