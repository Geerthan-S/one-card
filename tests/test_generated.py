from collections import Counter
import numpy as np
from onecard import core
from scripts import evaluate_generated as gen
from scripts.evaluate import DEPARTMENTS


def test_generated_set_is_labelled_and_well_formed():
    first = gen.FILE.read_text(encoding="utf-8").splitlines()[0]
    assert first == "# " + gen.LABEL
    rows = gen.load()
    assert len(rows) == 50 and {r["source"] for r in rows} == {"generated"}
    assert {r["area"] for r in rows} <= set(core.AREAS)
    assert {r["department"] for r in rows} == set(DEPARTMENTS)
    # India's ten most spoken languages only, weighted to Hindi and Marathi
    assert {r["language"] for r in rows} == {
        "hi", "hi-Latn", "mr", "bn", "te", "ta", "ta-Latn", "gu", "ur", "kn", "or", "ml",
    }
    counts = Counter(r["language"].split("-")[0] for r in rows)
    assert counts.most_common(2) == [("hi", 9), ("mr", 7)]
    groups = {}
    for r in rows:
        groups.setdefault(r["group"], []).append(r)
    several = [g for g in groups.values() if len(g) > 1]
    assert len(several) >= 10 and all(2 <= len(g) <= 4 for g in several)
    for g in several:  # one problem, one area, one department, more than one language
        assert (
            len({r["area"] for r in g})
            == len({r["department"] for r in g})
            == 1
            < len({r["language"] for r in g})
        )


def test_scoring_without_the_model():
    """A stand-in for Param 2 in this test only: one direction per problem, so the scores must be perfect."""
    rows = gen.load()
    names = sorted({r["group"] for r in rows})
    vectors = np.eye(len(names), dtype=np.float32)[
        [names.index(r["group"]) for r in rows]
    ]
    result = gen.grouping(rows, vectors, orders=2)
    assert result["precision"] == 1.0 and result["recall"] == 1.0
    depts = list(DEPARTMENTS)
    dept_vectors = np.eye(len(depts), dtype=np.float32)
    by_dept = dept_vectors[[depts.index(r["department"]) for r in rows]]
    assert gen.routing(rows, by_dept, dept_vectors)["accuracy_no_limit"] == 1.0
