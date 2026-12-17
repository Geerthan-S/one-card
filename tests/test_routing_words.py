"""The word rule for clear cases, and the script that re-applies the rules to stored reports."""
import numpy as np

from onecard import core
from scripts import refile
from tests.test_hardening import client, log_in  # noqa: F401  (client is a fixture)

DEPTS = [{"id": 1, "name": "Garbage"}, {"id": 2, "name": "Roads"}]


def test_a_named_problem_is_routed_only_when_one_department_is_named_and_close():
    vectors = np.array([[1.0, 0.0], [0.0, 1.0]])
    near, far = np.array([0.6, 0.57]), np.array([0.6, 0.2])
    assert core.best_department(near, DEPTS, vectors, ["Huge potholes"]) == 2
    assert core.best_department(far, DEPTS, vectors, ["Huge potholes"]) is None
    assert core.best_department(near, DEPTS, vectors, ["potholes full of garbage"]) is None
    assert core.best_department(near, DEPTS, vectors, ["something else"]) is None


def test_refile_is_a_dry_run_unless_asked(client, capsys):  # noqa: F811
    card, _ = core.file_complaint("zzz qqq nothing fits this", "Domlur")
    core.add_department("Parks", "Looks after public parks and their benches.")
    before = core.cards("cards.id=?", (card,))[0]["department"]
    refile.main(False)
    assert "Nothing was changed" in capsys.readouterr().out
    assert core.cards("cards.id=?", (card,))[0]["department"] == before
    refile.main(True)
    assert "Changed." in capsys.readouterr().out


def test_a_weak_likeness_to_the_emergency_examples_is_not_flagged():
    from onecard import urgency
    best = {"routine": 0.5, "urgent": 0.6, "emergency": 0.68}
    assert urgency.pick(best, urgency.URGENT_LIMIT, urgency.EMERGENCY_LIMIT) != "emergency"
