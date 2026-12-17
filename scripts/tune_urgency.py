"""Tunes the urgency similarity limits on half of the labelled generated reports and scores the other half once.

The reports are generated, not from real people. A limit means: the closest level counts only if its similarity reaches
it, otherwise the next level down is used. No limits (0, 0) is the plain closest-example rule. Vectors come from the cache, so
PARAM_DAILY_CAP=0 is safe and proves no call is made.

    PARAM_DAILY_CAP=0 PYTHONPATH=. uv run --env-file .env python scripts/tune_urgency.py
"""
import csv
import json
import os
import random
from pathlib import Path

from onecard import core, db, embed, urgency

DATA = Path(os.environ.get("URGENCY_TESTSET", "../bharatgen-grievance-router/data/testset/testset.csv"))
OUT = Path("results_urgency.json")
SEED = 17
L = urgency.LEVELS


def rate(row, urgent_limit, emergency_limit):
    """row: (danger word found, {level: closest similarity})."""
    word, best = row
    return "emergency" if word else urgency.pick(best, urgent_limit, emergency_limit)


def split(labels):
    """Indexes of the dev and test halves, each level shared equally, the same every run."""
    rng, dev, test = random.Random(SEED), [], []
    for level in L:
        ids = [i for i, label in enumerate(labels) if label == level]
        rng.shuffle(ids)
        dev += ids[: len(ids) // 2]
        test += ids[len(ids) // 2:]
    return dev, test


def score(rows, labels, ids, limits):
    got = {i: rate(rows[i], *limits) for i in ids}
    right = [i for i in ids if got[i] == labels[i]]
    return {"right": len(right), "of": len(ids), "accuracy": round(len(right) / len(ids), 3),
            "by_true_level": {level: f"{sum(labels[i] == level for i in right)} of {sum(labels[i] == level for i in ids)}"
                              for level in L}}


def main():
    db.init()
    data = [r for r in csv.DictReader(DATA.open(encoding="utf-8")) if r["urgency"]]
    texts = [core.model_text(r["text"]) for r in data]
    examples = core.urgency_examples()
    vectors = [v for i in range(0, len(texts), 32) for v in embed.embed(texts[i:i + 32], "evaluation")]
    rows = [(urgency.danger_word(r["text"], t), urgency.closest(v, examples)) for r, t, v in zip(data, texts, vectors)]
    labels = [r["urgency"] for r in data]
    dev, test = split(labels)
    assert not set(dev) & set(test) and len(dev) + len(test) == len(labels)

    grid = [0.0] + [n / 100 for n in range(30, 91)]
    # Most dev reports right; a tie goes to the lower limits, the ones closest to the current rule.
    tuned = max(((u, e) for u in grid for e in grid),
                key=lambda lim: (score(rows, labels, dev, lim)["right"], -lim[0], -lim[1]))
    current = (0.0, 0.0)
    app = (urgency.URGENT_LIMIT, urgency.EMERGENCY_LIMIT)  # what the app runs now; emergency was raised by hand after tuning
    out = json.loads(OUT.read_text()) if OUT.exists() else {}
    out = {
        "data": "Generated test complaints, written from the perspective of how real citizen complaints read. "
                "Not from real people; generated because no labelled real urgency data was available. "
                "Source: ../bharatgen-grievance-router/data/testset/testset.csv, rows with an urgency label.",
        "split": f"seed {SEED}, stratified by level: {len(dev)} dev, {len(test)} test. Limits tuned on dev only.",
        "tuned_limits": {"urgent": tuned[0], "emergency": tuned[1]},
        "app_limits": {"urgent": app[0], "emergency": app[1],
                       "note": "The app runs these. Emergency was raised from the tuned limit after tuning, "
                               "because everyday reports (smoking, night construction) matched the emergency examples."},
        "dev": {"current": score(rows, labels, dev, current), "tuned": score(rows, labels, dev, tuned),
                "app": score(rows, labels, dev, app)},
        "test": {"current": score(rows, labels, test, current), "tuned": score(rows, labels, test, tuned),
                 "app": score(rows, labels, test, app)},
        "test_always_routine_baseline": round(sum(labels[i] == "routine" for i in test) / len(test), 3),
        "all_280_no_limits": score(rows, labels, range(len(labels)), current),
        "tried_and_dropped": "17 Dec 2026: 10 more example sentences and a rule comparing the levels with each other, picked from 864 settings on 39 of "
                             "the 78 separate problems. On those it went from 60% to 80%; on the 39 unseen problems it got 76%, against 77% for the rule "
                             "the app already had, and it called nearly half of the live reports urgent. So it was not used. Only danger words were added.",
        "demo_database_unlabelled": out.get("demo_database_unlabelled"),
    }
    OUT.write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
